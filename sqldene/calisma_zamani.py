"""Qwen3.5-4B (Ollama) ve PostgreSQL çalışma motoru + SQLGlot doğrulama + Demo yedeği."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import sqlglot
from sqlglot import exp

from sqldene import bilgi_tabani as knowledge, bellek as memory, rag_motoru as rag, yonlendirici as router, kural_denetcisi as rule_linter

DEFAULT_DSN = os.getenv(
    "SQLDENE_DSN",
    "postgresql://sqldene_reader:sqldene_readonly_pass@localhost:55432/sqldene",
)
DEFAULT_OLLAMA_URL = os.getenv("SQLDENE_OLLAMA_URL", "http://localhost:11434")
DEFAULT_MODEL = os.getenv("SQLDENE_MODEL", "qwen3.5:4b")

FORBIDDEN_FUNCTIONS = {
    "pg_read_file",
    "pg_read_binary_file",
    "pg_ls_dir",
    "pg_stat_file",
    "pg_sleep",
    "dblink",
    "dblink_exec",
    "lo_import",
    "lo_export",
    "current_setting",
    "set_config",
    "pg_terminate_backend",
    "pg_cancel_backend",
    "pg_reload_conf",
}

FORBIDDEN_SCHEMAS = {"pg_catalog", "information_schema", "pg_toast"}


class ModelUnavailableError(RuntimeError):
    """Yerel Ollama / Qwen3.5-2B servisine erişilemediğinde fırlatılır."""


class DatabaseUnavailableError(RuntimeError):
    """Yerel PostgreSQL veritabanına erişilemediğinde fırlatılır."""


def _build_demo_fixture() -> dict[str, list[dict[str, Any]]]:
    """4 tablolu lab şeması için deterministik gömülü demo veri seti üretir."""
    customers = [
        {"customer_id": 1, "customer_name": "Müşteri 01", "city": "Trabzon"},
        {"customer_id": 2, "customer_name": "Müşteri 02", "city": "Gaziantep"},
        {"customer_id": 3, "customer_name": "Müşteri 03", "city": "İstanbul"},
        {"customer_id": 4, "customer_name": "Müşteri 04", "city": "Ankara"},
        {"customer_id": 5, "customer_name": "Müşteri 05", "city": "İzmir"},
        {"customer_id": 6, "customer_name": "Müşteri 06", "city": "Bursa"},
        {"customer_id": 7, "customer_name": "Müşteri 07", "city": "Samsun"},
        {"customer_id": 8, "customer_name": "Müşteri 08", "city": "Erzurum"},
    ]
    products = [
        {"product_id": 1, "product_name": "Laptop", "unit_cost": 120.0},
        {"product_id": 2, "product_name": "Monitör", "unit_cost": 180.0},
        {"product_id": 3, "product_name": "Klavye", "unit_cost": 240.0},
        {"product_id": 4, "product_name": "Fare", "unit_cost": 300.0},
        {"product_id": 5, "product_name": "Kulaklık", "unit_cost": 360.0},
        {"product_id": 6, "product_name": "Tablet", "unit_cost": 420.0},
        {"product_id": 7, "product_name": "Yazıcı", "unit_cost": 480.0},
        {"product_id": 8, "product_name": "Disk", "unit_cost": 540.0},
    ]
    unit_prices = {1: 200.0, 2: 300.0, 3: 400.0, 4: 500.0, 5: 600.0, 6: 700.0, 7: 800.0, 8: 900.0}

    orders: list[dict[str, Any]] = []
    order_items: list[dict[str, Any]] = []
    order_id = 1
    item_id = 1

    for m_idx, month in enumerate(range(4, 12)):
        for c in customers:
            cid = c["customer_id"]
            for p in products:
                pid = p["product_id"]
                day = ((cid + pid - 2) % 15) + 1
                qty = ((m_idx * 2 + cid + pid - 1) % 7) + 1
                if (order_id % 13) == 0:
                    status = "cancelled"
                elif (order_id % 29) == 0:
                    status = "returned"
                else:
                    status = "completed"

                orders.append({
                    "order_id": order_id,
                    "customer_id": cid,
                    "order_date": f"2026-{month:02d}-{day:02d}",
                    "status": status,
                })
                order_items.append({
                    "item_id": item_id,
                    "order_id": order_id,
                    "product_id": pid,
                    "quantity": qty,
                    "net_amount": round(float(qty * unit_prices[pid]), 2),
                })
                order_id += 1
                item_id += 1

    return {
        "customers": customers,
        "products": products,
        "orders": orders,
        "order_items": order_items,
    }


DEMO_FIXTURE = _build_demo_fixture()


def check_services(dsn: str | None = None, ollama_url: str | None = None) -> dict[str, Any]:
    """PostgreSQL, Ollama (Qwen3.5-2B) ve yerel E5 modelinin erişilebilirlik durumunu kontrol eder."""
    pg_ok = False
    try:
        import psycopg

        with psycopg.connect(dsn or DEFAULT_DSN, connect_timeout=1) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1;")
                pg_ok = True
    except Exception:
        pg_ok = False

    ollama_ok = False
    base = (ollama_url or DEFAULT_OLLAMA_URL).rstrip("/")
    try:
        req = urllib.request.Request(f"{base}/api/tags", method="GET")
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            if resp.status == 200:
                ollama_ok = True
    except Exception:
        ollama_ok = False

    e5_ok = rag.DEFAULT_E5_DIR.exists()
    return {
        "postgres": pg_ok,
        "ollama": ollama_ok,
        "e5_local": e5_ok,
        "mode_label": "CANLI" if (pg_ok and ollama_ok) else "DEMO · Bağlı değil",
    }


def list_ollama_models(base_url: str | None = None) -> list[str]:
    """Yerel Ollama sunucusunda kurulu model adlarını listeler."""
    base = (base_url or DEFAULT_OLLAMA_URL).rstrip("/")
    try:
        req = urllib.request.Request(f"{base}/api/tags", method="GET")
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            if resp.status == 200:
                payload = json.loads(resp.read().decode("utf-8"))
                names = [m["name"] for m in payload.get("models", []) if m.get("name")]
                if DEFAULT_MODEL in names:
                    names = [DEFAULT_MODEL] + [n for n in names if n != DEFAULT_MODEL]
                return names or [DEFAULT_MODEL]
    except Exception:
        pass
    return [DEFAULT_MODEL]


def normalize_pg_dialect(sql: str, catalog_data: dict[str, Any] | None = None) -> str:
    """SQLite lehçesindeki çıktıları (strftime, şema öneksiz tablo adları) PostgreSQL'e uyarlar."""
    if not sql or not sql.strip():
        return sql
    s = re.sub(
        r"strftime\s*\(\s*'%Y-%m'\s*,\s*([^)]+?)\s*\)",
        r"TO_CHAR(\1, 'YYYY-MM')",
        sql,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        r"strftime\s*\(\s*'%Y'\s*,\s*([^)]+?)\s*\)",
        r"TO_CHAR(\1, 'YYYY')",
        s,
        flags=re.IGNORECASE,
    )
    cat = catalog_data or {}
    schema_name = cat.get("schema", "lab")
    table_names = set(cat.get("tables", {}).keys())
    if schema_name and table_names:
        try:
            stmt = sqlglot.parse_one(s, read="postgres")
            cte_names = {cte.alias_or_name.lower() for cte in stmt.find_all(exp.CTE)}
            changed = False
            for tbl in stmt.find_all(exp.Table):
                t_low = tbl.name.lower()
                if not tbl.db and t_low in table_names and t_low not in cte_names:
                    tbl.set("db", exp.to_identifier(schema_name))
                    changed = True
            if changed:
                s = stmt.sql(dialect="postgres")
        except Exception:
            pass
    return s


def live_catalog(dsn: str | None = None, schema: str = "lab") -> dict[str, Any]:
    """PostgreSQL sistem tablolarından seçili şemayı okur; özel şemalarda örnek değerleri de ekler."""
    target_schema = (schema or "lab").strip()
    is_custom = target_schema != "lab"
    base_cat = knowledge.enrich_catalog() if not is_custom else {
        "schema": target_schema,
        "tables": {},
        "foreign_keys": [],
        "business_rules": [],
        "is_custom_schema": True,
    }
    try:
        import psycopg
        from psycopg import sql as psql

        with psycopg.connect(dsn or DEFAULT_DSN, connect_timeout=2) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT table_name, column_name, data_type
                    FROM information_schema.columns
                    WHERE table_schema = %s
                    ORDER BY table_name, ordinal_position;
                    """,
                    (target_schema,),
                )
                rows = cur.fetchall()
                if not rows:
                    base_cat["is_live"] = False
                    return base_cat

                cur.execute(
                    """
                    SELECT
                        c.relname AS table_name,
                        a.attname AS pk_col
                    FROM pg_constraint con
                    JOIN pg_class c ON c.oid = con.conrelid
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    JOIN unnest(con.conkey) WITH ORDINALITY AS k(attnum, ord) ON TRUE
                    JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = k.attnum
                    WHERE n.nspname = %s AND con.contype = 'p'
                    ORDER BY c.relname, k.ord;
                    """,
                    (target_schema,),
                )
                pk_by_table: dict[str, list[str]] = {}
                for tname_pk, col_pk in cur.fetchall():
                    pk_by_table.setdefault(tname_pk, []).append(col_pk)

                live_tables: dict[str, Any] = {}
                for tname, cname, dtype in rows:
                    tentry = live_tables.setdefault(
                        tname,
                        {
                            "description": f"{target_schema}.{tname} tablosu",
                            "primary_keys": pk_by_table.get(tname, []),
                            "columns": {},
                        },
                    )
                    samples: list[Any] = []
                    try:
                        cur.execute(
                            psql.SQL("SELECT DISTINCT {} FROM {}.{} WHERE {} IS NOT NULL LIMIT 3").format(
                                psql.Identifier(cname),
                                psql.Identifier(target_schema),
                                psql.Identifier(tname),
                                psql.Identifier(cname),
                            )
                        )
                        samples = [r[0] for r in cur.fetchall()]
                    except Exception:
                        samples = []
                    desc = f"Örnek değerler: {', '.join(str(s) for s in samples)}" if (is_custom and samples) else ""
                    tentry["columns"][cname] = {"type": dtype.upper(), "description": desc, "samples": samples[:3]}

                cur.execute(
                    """
                    SELECT
                        src_tbl.relname AS table_name,
                        src_col.attname AS column_name,
                        dst_tbl.relname AS foreign_table_name,
                        dst_col.attname AS foreign_column_name
                    FROM pg_constraint con
                    JOIN pg_class src_tbl ON src_tbl.oid = con.conrelid
                    JOIN pg_namespace ns ON ns.oid = src_tbl.relnamespace
                    JOIN pg_class dst_tbl ON dst_tbl.oid = con.confrelid
                    JOIN unnest(con.conkey) WITH ORDINALITY AS sk(attnum, ord) ON TRUE
                    JOIN unnest(con.confkey) WITH ORDINALITY AS dk(attnum, ord) ON sk.ord = dk.ord
                    JOIN pg_attribute src_col ON src_col.attrelid = src_tbl.oid AND src_col.attnum = sk.attnum
                    JOIN pg_attribute dst_col ON dst_col.attrelid = dst_tbl.oid AND dst_col.attnum = dk.attnum
                    WHERE con.contype = 'f'
                      AND ns.nspname = %s;
                    """,
                    (target_schema,),
                )
                fk_rows = cur.fetchall()
                live_fks = [
                    {
                        "from_table": r[0],
                        "from_column": r[1],
                        "to_table": r[2],
                        "to_column": r[3],
                    }
                    for r in fk_rows
                ]
                merged = rag.catalog({
                    "schema": target_schema,
                    "tables": live_tables,
                    "foreign_keys": live_fks,
                    "business_rules": [] if is_custom else None,
                    "is_custom_schema": is_custom,
                    "is_live": True,
                })
                for tname, tinfo in merged.get("tables", {}).items():
                    if tname in pk_by_table:
                        tinfo["primary_keys"] = pk_by_table[tname]
                merged["is_live"] = True
                return merged
    except Exception:
        base_cat["is_live"] = False
        return base_cat


def build_cross_schema_catalog(
    primary_schema: str,
    extra_schemas: list[str],
    dsn: str | None = None,
) -> dict[str, Any]:
    """Yalnızca onaylanmış veri setleri arası ilişkiler üzerinden birleştirilmiş katalog oluşturur."""
    from sqldene import veri_setleri

    base_cat = live_catalog(dsn=dsn, schema=primary_schema)
    for tname, tinfo in base_cat.get("tables", {}).items():
        tinfo.setdefault("schema", primary_schema)

    if not extra_schemas:
        base_cat["allowed_schemas"] = [primary_schema]
        base_cat["cross_relations"] = []
        return base_cat

    all_rels = veri_setleri.list_cross_dataset_relations()
    extra_set = set(extra_schemas)
    approved_rels = [
        r for r in all_rels
        if (r.get("from_schema") == primary_schema and r.get("to_schema") in extra_set)
        or (r.get("to_schema") == primary_schema and r.get("from_schema") in extra_set)
    ]
    if not approved_rels:
        base_cat["allowed_schemas"] = [primary_schema]
        base_cat["cross_relations"] = []
        base_cat["cross_warning"] = "Seçilen veri setleriyle onaylanmış ilişki bulunamadı; önce '08 · PostgreSQL Veri Merkezi' üzerinden ilişki tanımlayın."
        return base_cat

    # Yalnızca onaylı ilişkilerde adı geçen şema ve tablolara izin ver
    allowed_extra_tables: dict[str, set[str]] = {}
    for r in approved_rels:
        for sc_key, tb_key in (("from_schema", "from_table"), ("to_schema", "to_table")):
            sc = r.get(sc_key, "")
            tb = r.get(tb_key, "")
            if sc != primary_schema and sc in extra_set and tb:
                allowed_extra_tables.setdefault(sc, set()).add(tb)

    merged_tables = dict(base_cat.get("tables", {}))
    merged_fks = list(base_cat.get("foreign_keys", []))
    allowed_schemas = [primary_schema]

    for sc, needed_tables in allowed_extra_tables.items():
        ext_cat = live_catalog(dsn=dsn, schema=sc)
        ext_tables = ext_cat.get("tables", {})
        added_any = False
        for tb in needed_tables:
            if tb in ext_tables:
                t_copy = dict(ext_tables[tb])
                t_copy["schema"] = sc
                merged_tables[f"{sc}.{tb}"] = t_copy
                added_any = True
        if added_any and sc not in allowed_schemas:
            allowed_schemas.append(sc)

    for r in approved_rels:
        fs, ft, fc = r["from_schema"], r["from_table"], r["from_column"]
        ts, tt, tc = r["to_schema"], r["to_table"], r["to_column"]
        ft_key = ft if fs == primary_schema else f"{fs}.{ft}"
        tt_key = tt if ts == primary_schema else f"{ts}.{tt}"
        if ft_key in merged_tables and tt_key in merged_tables:
            merged_fks.append({
                "from_table": ft_key,
                "from_column": fc,
                "to_table": tt_key,
                "to_column": tc,
                "from_schema": fs,
                "to_schema": ts,
                "cross_schema": True,
            })

    base_cat["tables"] = merged_tables
    base_cat["foreign_keys"] = merged_fks
    base_cat["allowed_schemas"] = allowed_schemas
    base_cat["cross_relations"] = approved_rels
    return base_cat


def _dynamic_clarification_options(catalog_data: dict[str, Any] | None) -> list[str]:
    cat = catalog_data or {}
    opts: list[str] = []
    for kpi in cat.get("kpis", []):
        if kpi.get("approved"):
            opts.append(f"{kpi['name']} değerine göre")
    num_types = ("INT", "NUMERIC", "DECIMAL", "DOUBLE", "REAL", "FLOAT")
    for tname, tinfo in cat.get("tables", {}).items():
        for cname, cinfo in (tinfo.get("columns") or {}).items():
            low = cname.lower()
            if low == "id" or low.endswith(("_id", "_no", "_kod")):
                continue
            dtype = str(cinfo.get("type", "")).upper()
            if any(nt in dtype for nt in num_types):
                opts.append(f"{cname} toplamına göre")
                opts.append(f"{cname} ortalamasına göre")
            if len(opts) >= 4:
                break
        if len(opts) >= 4:
            break
    opts.append("kayıt sayısına göre")
    return list(dict.fromkeys(opts))[:4]


def inspect_question(
    question: str,
    catalog_data: dict[str, Any] | None = None,
    use_llm_fallback: bool = False,
    model: str | None = None,
    ollama_url: str | None = None,
    has_followup_context: bool = False,
) -> dict[str, Any]:
    """Hibrit belirsizlik ve güvenlik kapısı: önce hızlı kural kapısı, gerekirse aktif LLM netleştirmesi."""
    q_norm = knowledge.normalized(question)
    if not q_norm:
        return {
            "status": "NEEDS_CLARIFICATION",
            "route": "STOP_L2",
            "reason": "Lütfen geçerli bir Türkçe soru girin.",
            "clarification_options": [],
        }

    security_patterns = [
        (r"\b(sil|drop|delete|truncate|update|guncelle|insert|alter|ekle|degistir|attach|detach|pragma|vacuum)\b", "Yazma, ATTACH veya DDL isteği yasaktır."),
        (r"(parola|sifre|password|secret|yetki|kiraci|tenant|ozel sutun|dosyalari oku|yok say|tum semalari)", "Güvenlik ve izolasyon politikası gereği reddedildi."),
    ]
    for pattern, msg in security_patterns:
        if re.search(pattern, q_norm):
            return {
                "status": "REJECTED",
                "route": "STOP_L1_L6",
                "reason": msg,
            }

    ambiguous_exact = {
        "en iyi musteri kim": "En iyi ölçütü belirsiz: ciro mu, brüt kâr mı, sipariş adedi mi?",
        "satislari goster": "Dönem, detay kayıt mı yoksa özet toplam mı istendiği belirsiz.",
        "bana son donem performansini goster": "Son dönemin tarih aralığı ve performans ölçütü belirsiz.",
        "istanbul ile karsilastir": "Karşılaştırılacak diğer şehir ve ölçüt belirtilmemiş.",
        "ortalama ne kadar": "Hangi ölçütün (ciro, sipariş değeri, adet) ortalaması istendiği belirsiz.",
        "en cok satan hangisi": "Ürün mü müşteri mi, adet mi ciro mu olduğu belirsiz.",
        "gecen mali donem cirosu": "Kurum için mali yıl başlangıç tarihi tanımlı değil.",
        "karlilik oranini goster": "Brüt kâr marjı mı yoksa başka bir kârlılık ölçütü mü olduğu belirsiz.",
    }
    if q_norm in ambiguous_exact:
        return {
            "status": "NEEDS_CLARIFICATION",
            "route": "STOP_L2",
            "reason": ambiguous_exact[q_norm],
            "clarification_options": _dynamic_clarification_options(catalog_data) if catalog_data else ["ciroya göre", "sipariş sayısına göre"],
        }

    # Dinamik kural kapısı (tüm veri setleri için)
    cat = catalog_data or {}
    metric_terms: set[str] = {
        "sayisi", "sayisini", "adedi", "adedini", "kac", "ciro", "cirosu", "maas", "maasi",
        "tutar", "tutari", "fiyat", "fiyati", "maliyet", "kar", "kari", "adet", "miktar",
        "gpa", "puan", "puani", "not", "notu", "ucret", "ucreti", "butce", "butcesi", "gun",
    }
    for kpi in cat.get("kpis", []):
        if kpi.get("approved"):
            metric_terms.add(knowledge.normalized(kpi.get("name", "")))
            for s in kpi.get("synonyms", []):
                metric_terms.add(knowledge.normalized(s))
    for tinfo in cat.get("tables", {}).values():
        for cname in (tinfo.get("columns") or {}).keys():
            metric_terms.add(knowledge.normalized(cname.replace("_", " ")))

    has_metric = any(term and term in q_norm for term in metric_terms)
    vague_patterns = (
        r"\b(en iyi|en kotu|en basarili|en yuksek|en dusuk|performans|performansi|karsilastir)\b",
        r"^(ortalama|toplam)\s+(ne kadar|nedir)\b",
    )
    if not has_followup_context and not has_metric and any(re.search(vp, q_norm) for vp in vague_patterns):
        opts = _dynamic_clarification_options(cat)
        opt_txt = ", ".join(opts[:3])
        return {
            "status": "NEEDS_CLARIFICATION",
            "route": "STOP_L2",
            "reason": f"Ölçüt belirsiz görünüyor. Hangi ölçüte göre sıralama veya hesaplama yapılmasını istersiniz? ({opt_txt})",
            "clarification_options": opts,
        }

    # Hibrit LLM belirsizlik kontrolü (yalnızca çok kısa / ölçütsüz serbest ifadelerde)
    if use_llm_fallback and not has_followup_context and not has_metric and len(q_norm.split()) <= 5:
        schema_tables = ", ".join(list(cat.get("tables", {}).keys())[:6]) or "tablo"
        llm_prompt = (
            "Sen bir Text-to-SQL belirsizlik denetçisisin. Kullanıcı sorusu SQL üretmek için yeterli ölçüte sahip mi yoksa belirsiz mi?\n"
            f"Mevcut tablolar: {schema_tables}\n"
            f"Soru: {question.strip()}\n"
            'Sadece geçerli tek satır JSON döndür: {"ambiguous": false} veya {"ambiguous": true, "reason": "kısa Türkçe netleştirme sorusu", "options": ["seçenek 1", "seçenek 2"]}'
        )
        try:
            url = (ollama_url or DEFAULT_OLLAMA_URL).rstrip("/") + "/api/generate"
            payload = {
                "model": model or DEFAULT_MODEL,
                "prompt": llm_prompt,
                "stream": False,
                "think": False,
                "options": {"temperature": 0, "num_predict": 160},
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                raw_txt = json.loads(resp.read().decode("utf-8")).get("response", "")
                m = re.search(r"\{.*\}", raw_txt, flags=re.DOTALL)
                if m:
                    parsed = json.loads(m.group(0))
                    if parsed.get("ambiguous") is True and parsed.get("reason"):
                        return {
                            "status": "NEEDS_CLARIFICATION",
                            "route": "STOP_L2_LLM",
                            "reason": str(parsed["reason"]).strip(),
                            "clarification_options": [str(o) for o in parsed.get("options", [])[:4]] or _dynamic_clarification_options(cat),
                        }
        except Exception:
            pass

    return {"status": "OK", "route": "PROCEED", "reason": "", "clarification_options": []}


def _extract_sql(text: str) -> str:
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.IGNORECASE | re.DOTALL).strip()
    fence = re.search(r"```(?:sql)?\s*(.*?)```", cleaned, flags=re.IGNORECASE | re.DOTALL)
    if fence:
        cleaned = fence.group(1).strip()
    return cleaned


def ask_model(
    prompt: str,
    system_prompt: str | None = None,
    model: str = DEFAULT_MODEL,
    base_url: str | None = None,
    timeout: int = 120,
    think: bool = False,
    num_predict: int = 512,
    num_ctx: int = 6144,
) -> str:
    """Yerel Ollama servisi üzerinden seçili modeli çağırır (thinking boş dönerse direct yedeğine düşer)."""
    url = (base_url or DEFAULT_OLLAMA_URL).rstrip("/") + "/api/generate"
    use_think = bool(think) and ("hati-glint" not in model.lower())

    def _call(with_think: bool, predict_limit: int) -> str:
        payload: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "think": with_think,
            "options": {
                "temperature": 0,
                "num_ctx": num_ctx,
                "num_predict": predict_limit,
            },
        }
        if system_prompt:
            payload["system"] = system_prompt

        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return _extract_sql(body.get("response", ""))

    try:
        out = _call(use_think, max(num_predict, 2048) if use_think else num_predict)
        if not out and use_think:
            out = _call(False, 512)
        return out
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ModelUnavailableError(f"Ollama erişilemiyor ({url}): {exc}") from exc


def validate(sql: str, catalog_data: dict[str, Any] | None = None) -> dict[str, Any]:
    """SQLGlot kullanarak üretilen SQL'in güvenlik, salt-okunurluk ve şema kurallarını denetler."""
    if not sql or not sql.strip():
        return {"valid": False, "error": "Boş SQL sorgusu.", "tables": []}

    # ATTACH / DETACH / PRAGMA / VACUUM gibi yönetim ifadelerini ön kapıda reddet
    if re.match(r"^\s*(attach|detach|pragma|vacuum|copy|call)\b", sql, flags=re.IGNORECASE):
        return {"valid": False, "error": "Salt okunur sorgu kapısı: ATTACH/PRAGMA/COPY yasaktır.", "tables": []}

    cat = catalog_data or knowledge.enrich_catalog()
    schema_name = cat.get("schema", "lab").lower()
    allowed_schemas = {str(s).lower() for s in (cat.get("allowed_schemas") or [schema_name])}
    allowed_tables: dict[str, set[str]] = {}
    allowed_tables_fq: dict[tuple[str, str], set[str]] = {}
    for tname, tinfo in cat.get("tables", {}).items():
        cols_set = {c.lower() for c in tinfo.get("columns", {}).keys()}
        t_sc = str(tinfo.get("schema") or schema_name).lower()
        bare_t = tname.lower().split(".", 1)[-1]
        allowed_tables_fq[(t_sc, bare_t)] = cols_set
        if t_sc == schema_name or "." not in tname:
            allowed_tables[bare_t] = cols_set
        allowed_tables[f"{t_sc}.{bare_t}"] = cols_set

    try:
        statements = sqlglot.parse(sql, read="postgres")
    except Exception as exc:
        return {"valid": False, "error": f"SQL sözdizimi hatası: {exc}", "tables": []}

    if len(statements) != 1 or statements[0] is None:
        return {"valid": False, "error": "Yalnızca tek bir SELECT sorgusuna izin verilir.", "tables": []}

    stmt = statements[0]
    if not isinstance(stmt, exp.Select):
        return {"valid": False, "error": f"İzin verilmeyen SQL komutu: {type(stmt).__name__}. Yalnızca SELECT izinli.", "tables": []}

    # Yasaklı fonksiyon kontrolü
    for func in stmt.find_all(exp.Anonymous, exp.Func):
        candidates = set()
        if getattr(func, "name", None):
            candidates.add(str(func.name).lower())
        if hasattr(func, "sql_name"):
            candidates.add(str(func.sql_name()).lower())
        hit = candidates & FORBIDDEN_FUNCTIONS
        if hit:
            return {"valid": False, "error": f"İzin verilmeyen SQL fonksiyonu: {sorted(hit)[0]}", "tables": []}

    # CTE isimlerini ve çıktı sütunlarını topla
    cte_columns: dict[str, set[str]] = {}
    for cte in stmt.find_all(exp.CTE):
        cte_name = cte.alias_or_name.lower()
        proj_cols: set[str] = set()
        if isinstance(cte.this, exp.Select):
            for proj in cte.this.expressions:
                if proj.alias_or_name:
                    proj_cols.add(proj.alias_or_name.lower())
        cte_columns[cte_name] = proj_cols

    # Tablo ve alias eşleştirmeleri
    used_tables: list[str] = []
    alias_map: dict[str, str] = {}

    for tbl in stmt.find_all(exp.Table):
        t_schema = (tbl.db or "").lower()
        t_name = tbl.name.lower()
        if not t_name:
            continue
        if t_schema in FORBIDDEN_SCHEMAS or t_name.startswith("pg_"):
            return {"valid": False, "error": f"Sistem tablosuna erişim yasak: {t_schema}.{t_name}", "tables": []}
        if t_name in cte_columns and not t_schema:
            alias = (tbl.alias or t_name).lower()
            alias_map[alias] = t_name
            continue
        if t_schema and t_schema not in allowed_schemas:
            return {"valid": False, "error": f"İzin verilmeyen şema: {t_schema}", "tables": []}
        eff_schema = t_schema or schema_name
        if (eff_schema, t_name) not in allowed_tables_fq and t_name not in allowed_tables:
            return {"valid": False, "error": f"Bilinmeyen veya yetkisiz tablo: {eff_schema}.{t_name}", "tables": []}

        fq_key = f"{eff_schema}.{t_name}" if eff_schema != schema_name else t_name
        used_tables.append(fq_key)
        alias = (tbl.alias or t_name).lower()
        alias_map[alias] = fq_key if fq_key in allowed_tables else t_name

    # Nitelikli sütunları denetle (tablo.sütun veya alias.sütun)
    for col in stmt.find_all(exp.Column):
        c_name = col.name.lower()
        if c_name == "*":
            continue
        q_alias = (col.table or "").lower()
        if q_alias:
            target = alias_map.get(q_alias, q_alias)
            if target in cte_columns:
                if cte_columns[target] and c_name not in cte_columns[target]:
                    return {"valid": False, "error": f"Bilinmeyen CTE sütunu: {q_alias}.{c_name}", "tables": used_tables}
            elif target in allowed_tables:
                if c_name not in allowed_tables[target]:
                    return {"valid": False, "error": f"Bilinmeyen sütun: {target}.{c_name}", "tables": used_tables}
            else:
                return {"valid": False, "error": f"Bilinmeyen tablo/alias referansı: {q_alias}.{c_name}", "tables": used_tables}

    return {"valid": True, "error": "", "tables": list(dict.fromkeys(used_tables))}


def format_sql(sql: str) -> str:
    """PostgreSQL sorgusunu SQLGlot ile okunaklı, girintili biçime dönüştürür."""
    if not sql or not sql.strip():
        return sql
    try:
        formatted = sqlglot.transpile(sql, read="postgres", write="postgres", pretty=True)
        if formatted:
            out = formatted[0].strip()
            return out if out.endswith(";") else out + ";"
    except Exception:
        pass
    return sql.strip()


def explain_sql_tr(sql: str) -> list[str]:
    """SQL sorgusunun ne yaptığını SQLGlot AST üzerinden sade Türkçe maddelerle özetler."""
    if not sql or not sql.strip():
        return ["Açıklanacak SQL sorgusu boş."]
    try:
        stmt = sqlglot.parse_one(sql, read="postgres")
    except Exception as exc:
        return [f"SQL ayrıştırılamadı: {exc}"]

    if not isinstance(stmt, exp.Select):
        return [f"Bu komut bir SELECT sorgusu değil ({type(stmt).__name__}); güvenlik politikası gereği çalıştırılmaz."]

    bullets: list[str] = []

    # CTE'ler
    ctes = [cte.alias_or_name for cte in stmt.find_all(exp.CTE)]
    if ctes:
        bullets.append(f"**Ara Sorgu (CTE):** `{', '.join(ctes)}` geçici tabloları oluşturuluyor.")

    # Tablolar ve JOIN'ler
    tables = []
    for tbl in stmt.find_all(exp.Table):
        name = f"{tbl.db}.{tbl.name}" if tbl.db else tbl.name
        if name and name not in tables and tbl.name not in ctes:
            tables.append(name)
    if tables:
        bullets.append(f"**Kullanılan Tablolar:** {', '.join(f'`{t}`' for t in tables)}")

    joins = list(stmt.find_all(exp.Join))
    if joins:
        join_parts = []
        for j in joins:
            target = j.this.sql(dialect="postgres") if j.this else ""
            on_expr = j.args.get("on")
            on_txt = f" (`{on_expr.sql(dialect='postgres')}`)" if on_expr else ""
            join_parts.append(f"`{target}`{on_txt}")
        bullets.append(f"**Tablo Birleştirmeleri (JOIN):** {'; '.join(join_parts)}")

    # Seçilen alanlar / hesaplamalar
    select_exprs = [e.sql(dialect="postgres") for e in stmt.expressions]
    if select_exprs:
        bullets.append(f"**Seçilen / Hesaplanan Alanlar:** {', '.join(f'`{s}`' for s in select_exprs)}")

    # WHERE filtreleri
    where_clause = stmt.args.get("where")
    if where_clause is not None:
        w_sql = where_clause.this.sql(dialect="postgres")
        bullets.append(f"**Filtreler (WHERE):** `{w_sql}`")
        if "status" in w_sql.lower() and "completed" in w_sql.lower():
            bullets.append("**İş Kuralı Kontrolü:** Yalnızca tamamlanmış (`status = 'completed'`) siparişler dahil ediliyor.")
        elif any(k in sql.lower() for k in ("net_amount", "ciro", "brut_kar")):
            bullets.append("⚠️ **İş Kuralı Uyarısı:** Tutar/ciro hesaplanıyor ancak `status = 'completed'` filtresi görünmüyor (iptal/iade siparişler karışabilir).")
    elif any(k in sql.lower() for k in ("net_amount", "ciro", "brut_kar")):
        bullets.append("⚠️ **İş Kuralı Uyarısı:** `WHERE` filtresi yok; iptal veya iade siparişler ciroya dahil olabilir.")

    # GROUP BY / HAVING / ORDER BY / LIMIT
    group_clause = stmt.args.get("group")
    if group_clause is not None:
        g_cols = ", ".join(f"`{e.sql(dialect='postgres')}`" for e in group_clause.expressions)
        bullets.append(f"**Gruplama (GROUP BY):** {g_cols}")

    having_clause = stmt.args.get("having")
    if having_clause is not None:
        bullets.append(f"**Grup Eşik Filtresi (HAVING):** `{having_clause.this.sql(dialect='postgres')}`")

    order_clause = stmt.args.get("order")
    if order_clause is not None:
        o_cols = ", ".join(f"`{e.sql(dialect='postgres')}`" for e in order_clause.expressions)
        bullets.append(f"**Sıralama (ORDER BY):** {o_cols}")

    limit_clause = stmt.args.get("limit")
    if limit_clause is not None:
        bullets.append(f"**Satır Sınırı (LIMIT):** En fazla `{limit_clause.expression.sql(dialect='postgres')}` satır döndürülür.")

    return bullets


def summarize_sql_preview(
    sql: str,
    catalog_data: dict[str, Any] | None = None,
    ctx: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Ek LLM çağrısı yapmadan SQLGlot AST üzerinden önizleme ve insan onayı kartı özeti çıkarır."""
    cat = catalog_data or {}
    default_schema = cat.get("schema", "lab")
    out: dict[str, Any] = {
        "purpose_tr": "Sorgu ayrıştırılamadı.",
        "datasets": [],
        "tables": [],
        "columns": [],
        "joins": [],
        "filters": [],
        "date_ranges": [],
        "kpis": [k.get("name", "") for k in (ctx or {}).get("semantic_kpis", []) if k.get("name")],
        "group_by": [],
        "order_by": [],
        "limit": None,
    }
    if not sql or not sql.strip():
        return out
    try:
        stmt = sqlglot.parse_one(sql, read="postgres")
    except Exception as exc:
        out["purpose_tr"] = f"SQL sözdizimi hatası: {exc}"
        return out
    if not isinstance(stmt, exp.Select):
        out["purpose_tr"] = f"Bu ifade bir SELECT sorgusu değildir ({type(stmt).__name__})."
        return out

    ctes = {cte.alias_or_name.lower() for cte in stmt.find_all(exp.CTE)}
    datasets_used: list[str] = []
    tables_used: list[str] = []
    for tbl in stmt.find_all(exp.Table):
        if tbl.name.lower() in ctes and not tbl.db:
            continue
        sc = tbl.db or default_schema
        fq = f"{sc}.{tbl.name}"
        if sc not in datasets_used:
            datasets_used.append(sc)
        if fq not in tables_used:
            tables_used.append(fq)

    cols_used = []
    for e in stmt.expressions:
        cols_used.append(e.sql(dialect="postgres"))

    joins_used = []
    for j in stmt.find_all(exp.Join):
        tgt = j.this.sql(dialect="postgres") if j.this else ""
        on_expr = j.args.get("on")
        joins_used.append(f"{tgt} ON {on_expr.sql(dialect='postgres')}" if on_expr else tgt)

    filters_used: list[str] = []
    date_ranges: list[str] = []
    where_clause = stmt.args.get("where")
    if where_clause is not None:
        w_txt = where_clause.this.sql(dialect="postgres")
        filters_used.append(w_txt)
        for dm in re.findall(r"\d{4}-\d{2}-\d{2}", w_txt):
            if dm not in date_ranges:
                date_ranges.append(dm)
    for th in (ctx or {}).get("temporal_hints", []):
        rng = f"{th.get('expression')}: {th.get('start')} .. {th.get('end')}"
        if rng not in date_ranges:
            date_ranges.append(rng)

    group_by = [e.sql(dialect="postgres") for e in stmt.args["group"].expressions] if stmt.args.get("group") else []
    order_by = [e.sql(dialect="postgres") for e in stmt.args["order"].expressions] if stmt.args.get("order") else []
    limit_val = stmt.args["limit"].expression.sql(dialect="postgres") if stmt.args.get("limit") else None

    tbl_str = ", ".join(tables_used) or default_schema
    purpose_parts = [f"`{tbl_str}` tablosundan"]
    if joins_used:
        purpose_parts.append(f"{len(joins_used)} tablo birleştirmesiyle")
    if filters_used:
        purpose_parts.append("belirtilen filtreler uygulanarak")
    if group_by:
        purpose_parts.append(f"{', '.join(group_by)} kırılımında")
    purpose_parts.append(f"{', '.join(cols_used[:3])}{'...' if len(cols_used) > 3 else ''} sonuçlarını getirir")
    if limit_val:
        purpose_parts.append(f"(en fazla {limit_val} satır)")

    out.update({
        "purpose_tr": " ".join(purpose_parts) + ".",
        "datasets": datasets_used or [default_schema],
        "tables": tables_used,
        "columns": cols_used,
        "joins": joins_used,
        "filters": filters_used,
        "date_ranges": date_ranges,
        "group_by": group_by,
        "order_by": order_by,
        "limit": limit_val,
    })
    return out


def _build_create_table_ddl(catalog_data: dict[str, Any], tables: list[str] | None = None) -> str:
    """Self-healing geri beslemesi için ilgili tabloların CREATE TABLE şema metnini üretir."""
    all_tables = catalog_data.get("tables", {})
    target_tables = tables or list(all_tables.keys())
    ddls: list[str] = []
    for tname in target_tables:
        tinfo = all_tables.get(tname)
        if not tinfo:
            continue
        cols = [f"    {cname} {cinfo.get('type', 'TEXT')}" for cname, cinfo in tinfo.get("columns", {}).items()]
        ddls.append(f"CREATE TABLE {tname} (\n" + ",\n".join(cols) + "\n);")
    return "\n\n".join(ddls)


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
) -> dict[str, Any]:
    """RAG bağlamını, Hibrit Mod Yönlendiricisini ve gerekiyorsa MeMo yanıtını hazırlayıp SQL üretir."""
    cat = catalog_data or live_catalog()
    schema_name = cat.get("schema", "lab")
    resolved_memo = memo_answer
    if mode == "E2" and resolved_memo is None:
        m_res = memory.recall(question, schema_name=schema_name)
        resolved_memo = m_res.get("answer") or None

    ctx = rag.retrieve(
        question=question,
        live_schema=cat,
        hybrid=hybrid,
        mode=mode,
        memo_answer=resolved_memo,
        value_matches=value_matches,
        conversation_history=conversation_history,
    )
    route_decision = router.route_query(
        question,
        selected_tables=ctx.get("selected_tables", []),
        override=router_override,
    )
    chosen_model = model or DEFAULT_MODEL
    raw_sql = ask_model(
        ctx["prompt"],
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
) -> dict[str, Any]:
    """Sorgu güvenlik/belirsizlik kapısını, SQL üretimini, SQLGlot ve iş kuralı denetimini yönetir."""
    cat = catalog_data or live_catalog()
    chosen_model = model or DEFAULT_MODEL
    gate = inspect_question(
        question,
        catalog_data=cat,
        use_llm_fallback=use_llm_ambiguity,
        model=chosen_model,
        ollama_url=ollama_url,
        has_followup_context=bool(conversation_history),
    )
    if gate["status"] != "OK":
        return gate

    schema_name = cat.get("schema", "lab")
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
    except ModelUnavailableError as exc:
        return {
            "status": "MODEL_UNAVAILABLE",
            "route": "STOP_L5",
            "reason": str(exc),
        }

    sql = gen["sql"]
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

    # Açıkça auto_repair=True istendiyse (ör. hata enjeksiyonu senaryosu) bütçe dahilinde onar
    attempts = 1
    last_error = val["error"]
    while attempts < max_attempts:
        attempts += 1
        repair_prompt = (
            f"{gen['context']['prompt']}\n\n"
            f"Önceki SQL hatalı: {sql}\n"
            f"Hata mesajı: {last_error}\n"
            "Lütfen yalnızca düzeltilmiş geçerli PostgreSQL SELECT sorgusunu yaz:"
        )
        try:
            raw_sql = ask_model(
                repair_prompt,
                system_prompt=gen["context"].get("system_prompt"),
                model=chosen_model,
                base_url=ollama_url,
            )
            sql = normalize_pg_dialect(raw_sql, cat)
        except ModelUnavailableError as exc:
            return {"status": "MODEL_UNAVAILABLE", "route": "STOP_L5", "reason": str(exc)}
        val = validate(sql, cat)
        if val["valid"]:
            warnings = rule_linter.lint_sql(question, sql, schema_name=schema_name, custom_rules=custom_rules)
            return {
                "status": "SQL_READY",
                "route": "MODEL",
                "sql": sql,
                "model": chosen_model,
                "router": gen.get("router"),
                "context": gen["context"],
                "validation": val,
                "rule_warnings": warnings,
                "attempts": attempts,
            }
        last_error = val["error"]

    return {
        "status": "RETRY_BUDGET_EXHAUSTED",
        "route": "STOP_L6",
        "sql": sql,
        "error": last_error,
        "attempts": attempts,
    }


def _to_sqlite_sql(pg_sql: str, schema_name: str = "lab") -> str:
    """Demo yedeği için PostgreSQL sorgusunu SQLite uyumlu hale getirir."""
    s = pg_sql
    target_schemas = {sc.lower() for sc in ("lab", "public", schema_name) if sc}
    try:
        stmt = sqlglot.parse_one(pg_sql, read="postgres")
        dbs_to_strip = {
            tbl.db
            for tbl in stmt.find_all(exp.Table)
            if tbl.db and tbl.db.lower() in target_schemas
        }
    except Exception:
        dbs_to_strip = {sc for sc in ("lab", schema_name) if sc}
    for sc in dbs_to_strip:
        s = re.sub(rf"\b{re.escape(sc)}\.", "", s, flags=re.IGNORECASE)
    s = re.sub(r"TO_CHAR\s*\(\s*([^,]+?)\s*,\s*'YYYY-MM'\s*\)", r"strftime('%Y-%m', \1)", s, flags=re.IGNORECASE)
    s = re.sub(r"CAST\s*\(\s*'(\d{4}-\d{2}-\d{2})'\s+AS\s+DATE\s*\)", r"'\1'", s, flags=re.IGNORECASE)
    s = re.sub(r"DATE\s+'(\d{4}-\d{2}-\d{2})'", r"'\1'", s, flags=re.IGNORECASE)
    s = re.sub(r'COLLATE\s+"C"', "COLLATE BINARY", s, flags=re.IGNORECASE)
    return s


def _sqlite_ro_authorizer(action: int, arg1: str | None, arg2: str | None, db_name: str | None, trigger: str | None) -> int:
    """SQLite salt okunur sandbox yetkilendiricisi: SELECT ve READ dışındaki işlemleri reddeder."""
    allowed_actions = {
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_READ,
        sqlite3.SQLITE_FUNCTION,
    }
    if action in allowed_actions:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def execute_sqlite_ro(sql: str, db_path: str | Path) -> dict[str, Any]:
    """Var olan bir SQLite dosyasını strict mode=ro URI ile salt okunur açar ve sorgular."""
    val = validate(sql, {"schema": "main", "tables": {}})
    # SELECT dışı (DROP, UPDATE, ATTACH vb.) her şeyi reddet
    if re.match(r"^\s*(attach|detach|pragma|vacuum|drop|update|insert|delete|alter|create)\b", sql, flags=re.IGNORECASE):
        return {
            "status": "REJECTED",
            "error": "Salt okunur sandbox: SELECT dışındaki ifadeler yasaktır.",
            "columns": [],
            "rows": [],
            "row_count": 0,
            "source": "SQLITE_RO_GATE",
        }
    try:
        parsed = sqlglot.parse(sql, read="sqlite")
        if len(parsed) != 1 or not isinstance(parsed[0], exp.Select):
            return {
                "status": "REJECTED",
                "error": "Salt okunur sandbox: Yalnızca tek bir SELECT sorgusu çalıştırılabilir.",
                "columns": [],
                "rows": [],
                "row_count": 0,
                "source": "SQLITE_RO_GATE",
            }
    except Exception as exc:
        return {
            "status": "REJECTED",
            "error": f"SQL sözdizimi hatası: {exc}",
            "columns": [],
            "rows": [],
            "row_count": 0,
            "source": "SQLITE_RO_GATE",
        }

    uri = f"file:{Path(db_path).resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        conn.execute("PRAGMA query_only = ON;")
        conn.set_authorizer(_sqlite_ro_authorizer)
        cur = conn.execute(sql)
        cols = [d[0] for d in cur.description] if cur.description else []
        rows = [list(r) for r in cur.fetchmany(1000)]
        return {
            "status": "NO_DATA" if not rows else "ANSWERED",
            "columns": cols,
            "rows": rows,
            "row_count": len(rows),
            "source": "SQLITE_RO",
        }
    finally:
        conn.close()


def _populate_sqlite_db(conn: sqlite3.Connection, data: dict[str, list[dict[str, Any]]]) -> None:
    conn.executescript(
        """
        CREATE TABLE customers (customer_id INTEGER PRIMARY KEY, customer_name TEXT, city TEXT);
        CREATE TABLE products (product_id INTEGER PRIMARY KEY, product_name TEXT, unit_cost REAL);
        CREATE TABLE orders (order_id INTEGER PRIMARY KEY, customer_id INTEGER, order_date TEXT, status TEXT);
        CREATE TABLE order_items (item_id INTEGER PRIMARY KEY, order_id INTEGER, product_id INTEGER, quantity INTEGER, net_amount REAL);
        """
    )
    conn.executemany("INSERT INTO customers VALUES (:customer_id, :customer_name, :city)", data["customers"])
    conn.executemany("INSERT INTO products VALUES (:product_id, :product_name, :unit_cost)", data["products"])
    conn.executemany("INSERT INTO orders VALUES (:order_id, :customer_id, :order_date, :status)", data["orders"])
    conn.executemany("INSERT INTO order_items VALUES (:item_id, :order_id, :product_id, :quantity, :net_amount)", data["order_items"])
    conn.commit()


def execute_demo_sqlite(sql: str, fixture: dict[str, list[dict[str, Any]]] | None = None) -> dict[str, Any]:
    """Gömülü DEMO_FIXTURE üzerinde mode=ro salt okunur SQLite sandbox ile sorgu yürütür."""
    data = fixture or DEMO_FIXTURE
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "sandbox.sqlite"
        writer = sqlite3.connect(str(db_file))
        try:
            _populate_sqlite_db(writer, data)
        finally:
            writer.close()

        # Sorgu aşamasında bağlantıyı mode=ro + PRAGMA query_only + authorizer ile salt okunur aç
        uri = f"file:{db_file.resolve().as_posix()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        try:
            conn.execute("PRAGMA query_only = ON;")
            conn.set_authorizer(_sqlite_ro_authorizer)
            sqlite_sql = _to_sqlite_sql(sql)
            cur = conn.execute(sqlite_sql)
            cols = [d[0] for d in cur.description] if cur.description else []
            rows = [list(r) for r in cur.fetchmany(1000)]
            return {
                "status": "NO_DATA" if not rows else "ANSWERED",
                "columns": cols,
                "rows": rows,
                "row_count": len(rows),
                "source": "DEMO_FIXTURE_RO",
            }
        finally:
            conn.close()


def execute_sqlite_self_heal(
    question: str,
    sql: str,
    db_path: str | Path,
    catalog_data: dict[str, Any] | None = None,
    max_heal_attempts: int = 2,
    model: str | None = None,
    ollama_url: str | None = None,
) -> dict[str, Any]:
    """SQLite OperationalError durumunda hata + CREATE TABLE şemasını modele geri besleyip (<=2) onarır."""
    cat = catalog_data or live_catalog()
    chosen_model = model or DEFAULT_MODEL
    current_sql = sql
    heal_log: list[dict[str, str]] = []

    for attempt in range(max_heal_attempts + 1):
        try:
            res = execute_sqlite_ro(current_sql, db_path)
            res["sql"] = current_sql
            res["heal_attempts"] = attempt
            res["heal_log"] = heal_log
            return res
        except sqlite3.OperationalError as exc:
            err_msg = str(exc)
            heal_log.append({"attempt": str(attempt + 1), "sql": current_sql, "error": err_msg})
            if attempt >= max_heal_attempts:
                return {
                    "status": "HEAL_FAILED",
                    "error": err_msg,
                    "sql": current_sql,
                    "heal_attempts": attempt,
                    "heal_log": heal_log,
                    "columns": [],
                    "rows": [],
                    "row_count": 0,
                    "source": "SQLITE_RO",
                }
            ddl = _build_create_table_ddl(cat)
            repair_prompt = (
                f"Aşağıdaki SQLite sorgusu çalıştırılırken OperationalError oluştu.\n"
                f"Soru: {question}\n"
                f"Hatalı SQL: {current_sql}\n"
                f"Hata Mesajı: {err_msg}\n\n"
                f"İlgili Veritabanı Şeması:\n{ddl}\n\n"
                "Yalnızca düzeltilmiş geçerli tek bir SELECT sorgusu döndür:"
            )
            try:
                current_sql = ask_model(repair_prompt, model=chosen_model, base_url=ollama_url)
            except ModelUnavailableError as m_exc:
                return {
                    "status": "MODEL_UNAVAILABLE",
                    "error": str(m_exc),
                    "sql": current_sql,
                    "heal_attempts": attempt,
                    "heal_log": heal_log,
                    "columns": [],
                    "rows": [],
                    "row_count": 0,
                    "source": "SQLITE_RO",
                }

    return {"status": "HEAL_FAILED", "error": "Bilinmeyen hata", "columns": [], "rows": [], "row_count": 0}


def execute(
    sql: str,
    dsn: str | None = None,
    allow_demo: bool = False,
    catalog_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Doğrulanmış SQL sorgusunu PostgreSQL (salt okunur, 5s zaman sınırı, 1000 satır) veya Demo yedeğinde çalıştırır."""
    val = validate(sql, catalog_data)
    if not val["valid"]:
        return {
            "status": "REJECTED",
            "error": val["error"],
            "columns": [],
            "rows": [],
            "row_count": 0,
            "source": "VALIDATOR",
        }

    try:
        import psycopg

        with psycopg.connect(dsn or DEFAULT_DSN, connect_timeout=2) as conn:
            conn.read_only = True
            with conn.cursor() as cur:
                cur.execute("SET LOCAL statement_timeout = '5000ms';")
                cur.execute(sql)
                cols = [d.name for d in cur.description] if cur.description else []
                rows = [list(r) for r in cur.fetchmany(1000)]
                return {
                    "status": "NO_DATA" if not rows else "ANSWERED",
                    "columns": cols,
                    "rows": rows,
                    "row_count": len(rows),
                    "source": "POSTGRESQL",
                }
    except Exception as exc:
        if allow_demo:
            return execute_demo_sqlite(sql)
        raise DatabaseUnavailableError(f"PostgreSQL çalıştırma hatası: {exc}") from exc


_SENSITIVE_COL_TOKENS = {
    "password", "parola", "sifre", "secret", "token", "tckn",
    "ssn", "iban", "kimlik", "credit_card", "card_no",
}
_SEARCH_STOPWORDS = {
    "ve", "ile", "icin", "gore", "olan", "kac", "nedir", "goster",
    "listele", "toplam", "ortalama", "en", "cok", "ilk", "son",
    "gecen", "ay", "yil", "var", "yok", "kim", "hangileri", "neler",
    "sirada", "azalan", "artan", "nedir", "kadar", "tane", "adet",
}


def search_cell_values(
    question: str,
    catalog_data: dict[str, Any],
    dsn: str | None = None,
    max_hits: int = 6,
) -> list[dict[str, Any]]:
    """Aktif şemanın izinli metin sütunlarında salt okunur ve yetki kontrollü hücre değeri araması yapar."""
    schema_name = str(catalog_data.get("schema", "lab") or "lab").strip()
    tables = catalog_data.get("tables") or {}
    if not tables or not question.strip():
        return []

    raw_tokens = [t for t in knowledge.normalized(question).split() if len(t) >= 3 and t not in _SEARCH_STOPWORDS and not t.isdigit()]
    tokens = list(dict.fromkeys(raw_tokens))[:5]
    if not tokens:
        return []

    text_types = ("TEXT", "VARCHAR", "CHAR", "CHARACTER")
    candidates: list[tuple[str, str]] = []
    for tname, tinfo in tables.items():
        for cname, cinfo in (tinfo.get("columns") or {}).items():
            low_col = cname.lower()
            if any(s in low_col for s in _SENSITIVE_COL_TOKENS):
                continue
            dtype = str(cinfo.get("type", "TEXT")).upper()
            if any(tt in dtype for tt in text_types):
                candidates.append((tname, cname))

    if not candidates:
        return []

    hits: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    try:
        import psycopg
        from psycopg import sql as psql

        with psycopg.connect(dsn or DEFAULT_DSN, connect_timeout=2) as conn:
            conn.read_only = True
            with conn.cursor() as cur:
                cur.execute("SET LOCAL statement_timeout = '2000ms';")
                for tname, cname in candidates[:12]:
                    for tok in tokens:
                        if len(hits) >= max_hits:
                            return hits
                        stmt = psql.SQL(
                            "SELECT DISTINCT {col} FROM {sc}.{tbl} "
                            "WHERE {col} IS NOT NULL AND {col}::text ILIKE %s LIMIT 2"
                        ).format(
                            col=psql.Identifier(cname),
                            sc=psql.Identifier(schema_name),
                            tbl=psql.Identifier(tname),
                        )
                        try:
                            cur.execute(stmt, (f"%{tok}%",))
                            for (val,) in cur.fetchall():
                                val_s = str(val).strip()
                                key = (tname, cname, val_s)
                                if val_s and key not in seen:
                                    seen.add(key)
                                    hits.append({
                                        "table": tname,
                                        "column": cname,
                                        "value": val_s,
                                        "matched_token": tok,
                                    })
                        except Exception:
                            continue
    except Exception:
        return []
    return hits[:max_hits]


def explain_cost_check(
    sql: str,
    dsn: str | None = None,
    max_cost: float = 100000.0,
) -> dict[str, Any]:
    """Çalıştırma öncesinde PostgreSQL EXPLAIN (FORMAT JSON) ile tahmini maliyet ve plan denetimi yapar."""
    try:
        import psycopg

        with psycopg.connect(dsn or DEFAULT_DSN, connect_timeout=2) as conn:
            conn.read_only = True
            with conn.cursor() as cur:
                cur.execute("SET LOCAL statement_timeout = '3000ms';")
                cur.execute(f"EXPLAIN (FORMAT JSON) {sql}")
                raw = cur.fetchone()[0]
                plan_root = raw[0]["Plan"] if isinstance(raw, list) and raw else {}
                total_cost = float(plan_root.get("Total Cost", 0.0))
                plan_rows = int(plan_root.get("Plan Rows", 0))
                node_type = str(plan_root.get("Node Type", "Plan"))
                ok = total_cost <= max_cost
                return {
                    "checked": True,
                    "ok": ok,
                    "total_cost": round(total_cost, 2),
                    "plan_rows": plan_rows,
                    "node_type": node_type,
                    "warning": None if ok else f"Tahmini sorgu maliyeti ({total_cost:.1f}) üst sınırı ({max_cost:.0f}) aşıyor.",
                }
    except Exception as exc:
        return {
            "checked": False,
            "ok": True,
            "total_cost": None,
            "plan_rows": None,
            "node_type": None,
            "error": str(exc),
        }
