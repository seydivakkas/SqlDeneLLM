"""SQL üretim orkestrasyonu ve hata geri beslemeli onarım (self-repair) döngüsü."""

from __future__ import annotations

import re
from typing import Any

from core.errors import ContextValidationError, ModelUnavailableError
from engine.catalog import live_catalog
from engine.llm_client import (
    DEFAULT_MODEL,
    SECURITY_PATTERNS,
    ask_model,
    gate_signature,
    inspect_question,
    term_in_catalog,
)
from engine.validator import normalize_pg_dialect, validate
from sqldene import (
    bellek as memory,
    bilgi_tabani as knowledge,
    kural_denetcisi as rule_linter,
    rag_motoru as rag,
    yonlendirici as router,
)


def generate(
    question: str,
    mode: str = "E1",
    catalog_data: dict[str, Any] | None = None,
    hybrid: rag.Hybrid | None = None,
    memo_answer: str | None = None,
    ollama_url: str | None = None,
    model: str | None = None,
    router_override: str = "auto",
    value_matches: list[dict[str, Any]] | None = None,
    conversation_history: list[dict[str, Any]] | None = None,
    use_graph_rag: bool = True,
) -> dict[str, Any]:
    """RAG bağlamını, Hibrit Mod Yönlendiricisini ve gerekiyorsa MeMo yanıtını hazırlayıp SQL üretir."""
    cat = catalog_data or live_catalog()
    schema_name = str(cat.get("schema", "lab"))
    resolved_memo = memo_answer
    mode_up = str(mode or "E1").strip().upper()
    if mode_up == "E1_NO_GRAPH":
        rag_mode, eff_graph = "E1", False
    elif mode_up == "E1_GRAPH":
        rag_mode, eff_graph = "E1", True
    else:
        rag_mode, eff_graph = mode_up, use_graph_rag

    if rag_mode == "E2" and resolved_memo is None:
        m_res = memory.recall(question, schema_name=schema_name)
        resolved_memo = m_res.get("answer") or None

    ctx: dict[str, Any] = rag.retrieve(
        question=question,
        live_schema=cat,
        hybrid=hybrid,
        mode=rag_mode,
        memo_answer=resolved_memo,
        value_matches=value_matches,
        conversation_history=conversation_history,
        use_graph_rag=eff_graph,
    )
    ctx_val = ctx.get("validation") or {"valid": True}
    if not ctx_val.get("valid", True):
        issues = "; ".join(str(i) for i in (ctx_val.get("issues") or [])) or "CB11 bağlam doğrulaması başarısız."
        raise ContextValidationError(issues)
    route_decision: dict[str, Any] = router.route_query(
        question,
        selected_tables=ctx.get("selected_tables", []),
        override=router_override,
    )
    chosen_model = model or DEFAULT_MODEL
    raw_sql = ask_model(
        str(ctx["prompt"]),
        system_prompt=ctx.get("system_prompt"),
        model=chosen_model,
        base_url=ollama_url,
        think=bool(route_decision.get("think", False)),
        num_predict=int(route_decision.get("num_predict", 512)),
    )
    sql = normalize_pg_dialect(raw_sql, cat)
    return {
        "sql": sql,
        "context": ctx,
        "mode": mode,
        "model": chosen_model,
        "router": route_decision,
    }


def generate_checked(
    question: str,
    mode: str = "E1",
    catalog_data: dict[str, Any] | None = None,
    auto_repair: bool = False,
    max_attempts: int = 3,
    hybrid: rag.Hybrid | None = None,
    memo_answer: str | None = None,
    ollama_url: str | None = None,
    model: str | None = None,
    router_override: str = "auto",
    value_matches: list[dict[str, Any]] | None = None,
    conversation_history: list[dict[str, Any]] | None = None,
    use_llm_ambiguity: bool = False,
    gate_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Sorgu güvenlik/belirsizlik kapısını, SQL üretimini, SQLGlot ve iş kuralı denetimini yönetir."""
    cat = catalog_data or live_catalog()
    chosen_model = model or DEFAULT_MODEL
    expected_sig = gate_signature(question, cat)
    gate_valid = False
    if gate_result is not None and gate_result.get("status") == "OK":
        if "_gate_sig" in gate_result:
            gate_valid = gate_result["_gate_sig"] == expected_sig
        elif gate_result.get("route") in {"PROCEED", "OK"}:
            q_norm = str(knowledge.normalized(question))
            gate_valid = True
            for pat, _, ex in SECURITY_PATTERNS:
                m = re.search(pat, q_norm)
                if m and not (ex and term_in_catalog(m.group(0), cat)):
                    gate_valid = False
                    break

    if gate_valid and gate_result is not None:
        gate = gate_result
    else:
        gate = inspect_question(
            question,
            catalog_data=cat,
            use_llm_fallback=use_llm_ambiguity,
            model=chosen_model,
            ollama_url=ollama_url,
            has_followup_context=bool(conversation_history),
            konusma_turlari=conversation_history,
            hucre_eslesmeleri=value_matches,
        )
    if gate["status"] != "OK":
        return gate

    schema_name = str(cat.get("schema", "lab"))
    custom_rules = cat.get("business_rules", []) if schema_name != "lab" else None

    try:
        gen = generate(
            question=question,
            mode=mode,
            catalog_data=cat,
            hybrid=hybrid,
            memo_answer=memo_answer,
            ollama_url=ollama_url,
            model=chosen_model,
            router_override=router_override,
            value_matches=value_matches,
            conversation_history=conversation_history,
        )
    except ContextValidationError as exc:
        return {"status": "CONTEXT_INVALID", "route": "STOP_CB11", "reason": str(exc)}
    except ModelUnavailableError as exc:
        return {"status": "MODEL_UNAVAILABLE", "route": "STOP_L5", "reason": str(exc)}

    sql = str(gen["sql"])
    val = validate(sql, cat)
    warnings = rule_linter.lint_sql(question, sql, schema_name=schema_name, custom_rules=custom_rules)

    if val["valid"]:
        return {
            "status": "SQL_READY",
            "route": "MODEL",
            "sql": sql,
            "model": chosen_model,
            "router": gen.get("router"),
            "context": gen["context"],
            "validation": val,
            "rule_warnings": warnings,
            "attempts": 1,
        }

    if not auto_repair:
        return {
            "status": "VALIDATION_FAILED",
            "route": "STOP_L6",
            "sql": sql,
            "model": chosen_model,
            "router": gen.get("router"),
            "context": gen["context"],
            "validation": val,
            "rule_warnings": warnings,
            "error": val["error"],
            "attempts": 1,
        }

    repaired = repair_sql(
        question,
        bad_sql=sql,
        error=str(val["error"]),
        ctx=gen["context"],
        catalog_data=cat,
        model=chosen_model,
        ollama_url=ollama_url,
        max_attempts=max(0, max_attempts - 1),
    )
    repaired["attempts"] = 1 + int(repaired.get("attempts", 0))
    repaired.setdefault("router", gen.get("router"))
    return repaired


def repair_sql(
    question: str,
    bad_sql: str,
    error: str,
    ctx: dict[str, Any] | None = None,
    catalog_data: dict[str, Any] | None = None,
    model: str | None = None,
    ollama_url: str | None = None,
    max_attempts: int = 2,
    mode: str = "E1",
) -> dict[str, Any]:
    """Hatalı SQL'i, aldığı hata mesajıyla birlikte modele geri besleyerek (<= max_attempts) onarır."""
    err_low = str(error or "").lower()
    if any(
        tok in err_low
        for tok in (
            "salt okunur", "izin verilmeyen sql", "sistem tablosuna", "yetkisiz",
            "hassas sütun", "hassas sutun", "güvenlik", "guvenlik",
            "bağlantı hatası", "baglanti hatasi", "erişilemiyor", "erisilemiyor", "timeout",
        )
    ):
        is_db = any(t in err_low for t in ("bağlantı", "erişilemiyor", "timeout"))
        return {
            "status": "DATABASE_UNAVAILABLE" if is_db else "REJECTED",
            "route": "STOP_L6",
            "sql": bad_sql,
            "error": error,
            "attempts": 0,
        }

    cat = catalog_data or live_catalog()
    chosen_model = model or DEFAULT_MODEL
    context: dict[str, Any] = ctx or rag.retrieve(question, live_schema=cat, mode=mode)
    ctx_val = context.get("validation") or {"valid": True}
    if not ctx_val.get("valid", True):
        return {
            "status": "CONTEXT_INVALID",
            "route": "STOP_CB11",
            "sql": bad_sql,
            "error": "; ".join(str(i) for i in (ctx_val.get("issues") or [])) or "CB11 bağlam doğrulaması başarısız.",
            "attempts": 0,
        }
    schema_name = str(cat.get("schema", "lab"))
    custom_rules = cat.get("business_rules", []) if schema_name != "lab" else None

    sql = bad_sql
    last_error = error
    attempts = 0
    effective_attempts = min(max(0, int(max_attempts)), 2)
    while attempts < effective_attempts:
        attempts += 1
        repair_prompt = (
            f"{context['prompt']}\n\n"
            f"Önceki SQL hatalı: {sql}\n"
            f"Hata mesajı: {last_error}\n"
            "Lütfen yalnızca düzeltilmiş geçerli PostgreSQL SELECT sorgusunu yaz "
            "(tüm sütun takma adları küçük harf ASCII snake_case olsun):"
        )
        try:
            raw_sql = ask_model(
                repair_prompt,
                system_prompt=context.get("system_prompt"),
                model=chosen_model,
                base_url=ollama_url,
            )
        except ModelUnavailableError as exc:
            return {"status": "MODEL_UNAVAILABLE", "route": "STOP_L5", "reason": str(exc), "attempts": attempts}
        sql = normalize_pg_dialect(raw_sql, cat)
        val = validate(sql, cat)
        if val["valid"]:
            return {
                "status": "SQL_READY",
                "route": "MODEL",
                "sql": sql,
                "model": chosen_model,
                "context": context,
                "validation": val,
                "rule_warnings": rule_linter.lint_sql(question, sql, schema_name=schema_name, custom_rules=custom_rules),
                "attempts": attempts,
                "repaired_from": bad_sql,
            }
        last_error = str(val["error"])

    return {
        "status": "RETRY_BUDGET_EXHAUSTED",
        "route": "STOP_L6",
        "sql": sql,
        "error": last_error,
        "context": context,
        "attempts": attempts,
    }
