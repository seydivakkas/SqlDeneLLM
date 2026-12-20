"""Merkezi Sorgu Orkestrasyon Motoru (FAZ 01 — F01.01 & F01.03)."""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from pathlib import Path
from typing import Any

from sqldene import (
    calisma_zamani as runtime,
    durum_makinesi as dm,
    konusma_baglami as conv_ctx,
    kural_denetcisi as rule_linter,
    bellek as memory,
    rag_motoru as rag,
    sorgu_gecmisi as query_hist,
    yonlendirici as router,
)


def yeni_sorgu_id() -> str:
    """Her sorgu akışı için benzersiz bir `sorgu_id` üretir."""
    return f"SRG-{uuid.uuid4().hex[:12].upper()}"


def baglanti_kimligi_uret(dsn: str | None = None) -> str:
    """Parola/DSN sızdırmadan bağlantı için deterministik kısa karma kimliği üretir."""
    import os

    hedef = str(dsn or os.getenv("SQLDENE_READER_DSN", "") or "unset_pg")
    return "PG-" + hashlib.sha256(hedef.encode("utf-8", errors="ignore")).hexdigest()[:10]


def sema_parmak_izi_uret(catalog_data: dict[str, Any] | None) -> str:
    """Aktif şemanın tablo ve sütun yapısından kısa şema parmak izi üretir."""
    tables = (catalog_data or {}).get("tables") or {}
    ozet = {
        tname: sorted((tinfo.get("columns") or {}).keys())
        for tname, tinfo in sorted(tables.items())
    }
    raw = json.dumps(ozet, ensure_ascii=False, sort_keys=True)
    return "SCM-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:10]


ONAY_SURESI_SN = 600


def onay_parmak_izi(
    sql: str | runtime.ValidatedSQL,
    sorgu_id: str,
    baglanti_kimligi: str,
    sema_surumu: str,
) -> str:
    """Onaylanan SQL, sorgu kimliği, bağlantı ve şema sürümünü bağlayan parmak izi üretir."""
    raw_sql = sql.sql if isinstance(sql, runtime.ValidatedSQL) else str(sql or "")
    payload = "|".join([
        " ".join(raw_sql.split()),
        str(sorgu_id or ""),
        str(baglanti_kimligi or ""),
        str(sema_surumu or ""),
    ])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


_onay_parmak_izi_hesapla = onay_parmak_izi


def _sonuc_paketi(
    *,
    izleyici: dm.SorguDurumIzleyici,
    baslangic_ts: float,
    orijinal_soru: str,
    cozumlenmis_soru: str,
    veri_seti: str,
    baglanti_kimligi: str,
    sema_surumu: str,
    model: str,
    rag_modu: str,
    memo_durumu: str,
    uretilen_sql: str = "",
    duzenlenmis_sql: str = "",
    dogrulama_sonucu: dict[str, Any] | None = None,
    onay_durumu: str = "bekliyor",
    yurutme_sonucu: dict[str, Any] | None = None,
    baglam: dict[str, Any] | None = None,
    kural_uyarilari: list[dict[str, Any]] | None = None,
    kapidan_gelen: dict[str, Any] | None = None,
    hata: str = "",
    ekstra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    sure_ms = max(0, int((time.perf_counter() - baslangic_ts) * 1000))
    durum = izleyici.durum
    paket: dict[str, Any] = {
        "sorgu_id": izleyici.sorgu_id,
        "durum": durum.value,
        "eski_durum": dm.eski_duruma_cevir(durum),
        "durum_aciklamasi": dm.durum_aciklamasi(durum),
        "orijinal_soru": query_hist.mask_sensitive_text(orijinal_soru),
        "cozumlenmis_soru": query_hist.mask_sensitive_text(cozumlenmis_soru),
        "veri_seti": veri_seti,
        "baglanti_kimligi": baglanti_kimligi,
        "sema_surumu": sema_surumu,
        "model": model,
        "rag_modu": rag_modu,
        "memo_durumu": memo_durumu,
        "uretilen_sql": uretilen_sql,
        "duzenlenmis_sql": duzenlenmis_sql,
        "dogrulama_sonucu": dogrulama_sonucu,
        "onay_durumu": onay_durumu,
        "yurutme_sonucu": yurutme_sonucu,
        "baglam": baglam,
        "kural_uyarilari": list(kural_uyarilari or []),
        "kapi": kapidan_gelen,
        "hata": hata,
        "gecisler": list(izleyici.gecisler),
        "islem_suresi_ms": sure_ms,
    }
    if ekstra:
        paket.update(ekstra)
    return paket


def _baglam_hatasi_durumu(ctx: dict[str, Any]) -> dm.SorguDurumu:
    val = ctx.get("validation") or {}
    issues = " ".join(str(x) for x in (val.get("issues") or []))
    low = issues.lower()
    if "bütçe" in low or "butce" in low or "token" in low or "budget" in low:
        return dm.SorguDurumu.BAGLAM_BUTCESI_ASILDI
    if "çeliş" in low or "celis" in low or "conflict" in low or ctx.get("conflicts"):
        return dm.SorguDurumu.BAGLAM_CELISKISI
    return dm.SorguDurumu.BAGLAM_GECERSIZ


def sorgu_hazirla(
    soru: str,
    *,
    mode: str = "E1",
    catalog_data: dict[str, Any] | None = None,
    dsn: str | None = None,
    hybrid: rag.Hybrid | None = None,
    memo_answer: str | None = None,
    ollama_url: str | None = None,
    model: str | None = None,
    router_override: str = "auto",
    value_matches: list[dict[str, Any]] | None = None,
    conversation_history: list[dict[str, Any]] | None = None,
    use_llm_ambiguity: bool = False,
    onay_gerekli: bool = True,
    explain_kontrol: bool = False,
    sorgu_id: str | None = None,
    use_graph_rag: bool = True,
    onay_suresi_sn: int = ONAY_SURESI_SN,
    gate_result: dict[str, Any] | None = None,
    otomatik_onar: bool = False,
) -> dict[str, Any]:
    """Merkezi sorgu hazırlama hattı: güvenlik, takip, RAG, CB11, SQL üretimi, AST, kural ve EXPLAIN."""
    t0 = time.perf_counter()
    qid = sorgu_id or yeni_sorgu_id()
    izleyici = dm.SorguDurumIzleyici(qid, dm.SorguDurumu.SORU_ALINDI)

    cat = catalog_data or runtime.live_catalog(dsn=dsn)
    schema_name = str(cat.get("schema") or "lab")
    conn_id = baglanti_kimligi_uret(dsn)
    schema_ver = sema_parmak_izi_uret(cat)
    chosen_model = model or runtime.DEFAULT_MODEL
    memo_state = "kapali"
    resolved_q = str(soru or "").strip()

    def _paket(hata: str = "", **kwargs: Any) -> dict[str, Any]:
        return _sonuc_paketi(
            izleyici=izleyici,
            baslangic_ts=t0,
            orijinal_soru=soru,
            cozumlenmis_soru=resolved_q,
            veri_seti=schema_name,
            baglanti_kimligi=conn_id,
            sema_surumu=schema_ver,
            model=chosen_model,
            rag_modu=mode,
            memo_durumu=memo_state,
            hata=hata,
            **kwargs,
        )

    # 1. Ham soru güvenlik denetimi
    ham_kapi = runtime.inspect_question(
        soru,
        catalog_data=cat,
        use_llm_fallback=False,
        model=chosen_model,
        ollama_url=ollama_url,
        has_followup_context=False,
    )
    if ham_kapi.get("status") == "REJECTED":
        izleyici.gecis_yap(dm.SorguDurumu.REDDEDILDI, neden=ham_kapi.get("reason", ""))
        return _paket(hata=ham_kapi.get("reason", ""), kapidan_gelen=ham_kapi)

    # 2. Takip sorusu çözümleme (son 3 başarılı tur varsa)
    is_followup = False
    if conversation_history:
        takip_res = conv_ctx.resolve_followup(
            soru,
            conversation_history,
            model=chosen_model,
            ollama_url=ollama_url,
            catalog_data=cat,
        )
        is_followup = bool(takip_res.get("is_followup"))
        resolved_q = str(takip_res.get("resolved_question") or resolved_q).strip()

    # 3. Çözümlenmiş soru güvenlik ve belirsizlik denetimi
    if (
        gate_result is not None
        and gate_result.get("status") == "OK"
        and gate_result.get("_gate_sig") == runtime._gate_signature(resolved_q, cat)
    ):
        cozum_kapi = gate_result
    else:
        cozum_kapi = runtime.inspect_question(
            resolved_q,
            catalog_data=cat,
            use_llm_fallback=use_llm_ambiguity,
            model=chosen_model,
            ollama_url=ollama_url,
            has_followup_context=is_followup,
            konusma_turlari=conversation_history if is_followup else [],
            hucre_eslesmeleri=value_matches,
        )
    if cozum_kapi.get("status") != "OK":
        hedef = dm.turkce_duruma_cevir(cozum_kapi.get("status"))
        if hedef not in {dm.SorguDurumu.REDDEDILDI, dm.SorguDurumu.NETLESTIRME_GEREKLI}:
            hedef = dm.SorguDurumu.NETLESTIRME_GEREKLI
        izleyici.gecis_yap(hedef, neden=cozum_kapi.get("reason", ""))
        return _paket(hata=cozum_kapi.get("reason", ""), kapidan_gelen=cozum_kapi)

    # 4. MeMo (deneysel) ve RAG-01..04 + Context Builder 2.0
    resolved_memo = memo_answer
    memo_fallback: str | None = None
    if mode == "E2" and resolved_memo is None:
        m_res = memory.recall(resolved_q, schema_name=schema_name)
        resolved_memo = m_res.get("answer") or None
        if resolved_memo:
            memo_state = "aktif"
        else:
            memo_state = str(m_res.get("memo_status") or "MEMO_ERISILEMIYOR")
            memo_fallback = str(m_res.get("fallback_status") or "E2_MODUNDAN_E1_MODUNA_GECILDI")
    elif resolved_memo:
        memo_state = "aktif"

    try:
        ctx = rag.retrieve(
            question=resolved_q,
            live_schema=cat,
            hybrid=hybrid,
            mode=mode,
            memo_answer=resolved_memo,
            value_matches=value_matches,
            conversation_history=conversation_history,
            use_graph_rag=use_graph_rag,
        )
    except (KeyError, ValueError, TypeError, RuntimeError, OSError) as exc:
        izleyici.gecis_yap(dm.SorguDurumu.BILGI_GETIRME_BASARISIZ, neden=str(exc))
        return _paket(hata=f"RAG bilgi getirme hatası: {exc}")

    # 5. Zorunlu CB11 bağlam doğrulama kapısı (başarısızsa model çağrılmaz)
    ctx_val = ctx.get("validation") or {"valid": True}
    if not ctx_val.get("valid", True):
        hata_durumu = _baglam_hatasi_durumu(ctx)
        mesaj = "; ".join(str(i) for i in (ctx_val.get("issues") or [])) or dm.durum_aciklamasi(hata_durumu)
        izleyici.gecis_yap(hata_durumu, neden=mesaj)
        return _paket(hata=mesaj, baglam=ctx, dogrulama_sonucu=ctx_val)

    # 6. Yerel Qwen SQL üretimi
    route_decision = router.route_query(
        resolved_q,
        selected_tables=ctx.get("selected_tables", []),
        override=router_override,
    )
    try:
        raw_sql = runtime.ask_model(
            ctx["prompt"],
            system_prompt=ctx.get("system_prompt"),
            model=chosen_model,
            base_url=ollama_url,
            think=bool(route_decision.get("think", False)),
            num_predict=int(route_decision.get("num_predict", 512)),
        )
    except runtime.ModelUnavailableError as exc:
        izleyici.gecis_yap(dm.SorguDurumu.MODEL_ERISILEMIYOR, neden=str(exc))
        return _paket(hata=str(exc), baglam=ctx)

    sql = runtime.normalize_pg_dialect(raw_sql, cat)
    izleyici.gecis_yap(dm.SorguDurumu.SQL_URETILDI)

    # 7. SQLGlot AST doğrulaması (`ValidatedSQL`), isteğe bağlı 1 adımlı onarım ve iş kuralı denetimi
    try:
        v_sql = runtime.validate_sql(sql, cat)
        val = runtime.validate(v_sql.sql, cat)
    except runtime.InvalidSQLError as exc:
        if otomatik_onar:
            rep = runtime.repair_sql(
                resolved_q,
                bad_sql=sql,
                error=str(exc),
                ctx=ctx,
                catalog_data=cat,
                model=chosen_model,
                ollama_url=ollama_url,
                max_attempts=1,
            )
            if rep.get("status") == "SQL_READY" and rep.get("sql"):
                sql = str(rep["sql"])
                v_sql = runtime.validate_sql(sql, cat)
                val = runtime.validate(v_sql.sql, cat)
            else:
                izleyici.gecis_yap(dm.SorguDurumu.DOGRULAMA_BASARISIZ, neden=str(rep.get("error") or exc))
                return _paket(
                    hata=str(rep.get("error") or exc),
                    uretilen_sql=str(rep.get("sql") or sql),
                    baglam=ctx,
                    dogrulama_sonucu={"valid": False, "error": str(rep.get("error") or exc)},
                )
        else:
            izleyici.gecis_yap(dm.SorguDurumu.DOGRULAMA_BASARISIZ, neden=str(exc))
            return _paket(
                hata=str(exc),
                uretilen_sql=sql,
                baglam=ctx,
                dogrulama_sonucu={"valid": False, "error": str(exc)},
            )

    custom_rules = cat.get("business_rules", []) if schema_name != "lab" else None
    warnings = rule_linter.lint_sql(resolved_q, v_sql.sql, schema_name=schema_name, custom_rules=custom_rules)
    kritik = [w for w in warnings if str(w.get("severity", "")).upper() in {"CRITICAL", "ZORUNLU", "ERROR"}]
    if kritik:
        msg = "; ".join(str(w.get("message") or w.get("rule_id") or "") for w in kritik)
        izleyici.gecis_yap(dm.SorguDurumu.IS_KURALI_IHLALI, neden=msg)
        return _paket(
            hata=msg,
            uretilen_sql=v_sql.sql,
            baglam=ctx,
            dogrulama_sonucu=val,
            kural_uyarilari=warnings,
        )

    # 8. İsteğe bağlı EXPLAIN maliyet kontrolü
    if explain_kontrol:
        exp_res = runtime.explain_cost_check(v_sql, dsn=dsn)
        if not exp_res.get("ok"):
            ex_durum = (
                dm.SorguDurumu.MALIYET_SINIRI_ASILDI
                if exp_res.get("over_limit")
                else dm.SorguDurumu.SORGU_PLANI_BASARISIZ
            )
            izleyici.gecis_yap(ex_durum, neden=exp_res.get("error", ""))
            return _paket(
                hata=exp_res.get("error", "EXPLAIN başarısız."),
                uretilen_sql=v_sql.sql,
                baglam=ctx,
                dogrulama_sonucu=val,
                kural_uyarilari=warnings,
            )

    hedef_hazir = dm.SorguDurumu.ONAY_BEKLENIYOR if onay_gerekli else dm.SorguDurumu.SQL_HAZIR
    izleyici.gecis_yap(hedef_hazir)
    ekstra_alanlar: dict[str, Any] = {
        "router": route_decision,
        "_izleyici": izleyici,
        "validated_sql": v_sql,
        "onay_parmak_izi": _onay_parmak_izi_hesapla(v_sql, qid, conn_id, schema_ver),
        "onay_son_gecerlilik_ts": time.time() + max(1, int(onay_suresi_sn)),
    }
    if memo_fallback:
        ekstra_alanlar["memo_fallback"] = memo_fallback
    return _paket(
        uretilen_sql=v_sql.sql,
        baglam=ctx,
        dogrulama_sonucu=val,
        kural_uyarilari=warnings,
        onay_durumu="bekliyor" if onay_gerekli else "otomatik",
        ekstra=ekstra_alanlar,
    )


def explain_onizle(
    sql: str | runtime.ValidatedSQL,
    *,
    dsn: str | None = None,
    catalog_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Önizleme kartı için SQL'i `ValidatedSQL` olarak doğrulayıp EXPLAIN planını döndürür."""
    try:
        v_sql = runtime.validate_sql(sql, catalog_data)
    except runtime.InvalidSQLError as exc:
        return {"checked": False, "ok": False, "over_limit": False, "status": "DOGRULAMA_BASARISIZ", "error": str(exc)}
    return runtime.explain_cost_check(v_sql, dsn=dsn)


def tablo_onizle(
    schema_name: str,
    table_name: str,
    *,
    limit: int = 30,
    dsn: str | None = None,
    catalog_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """PostgreSQL Veri Merkezi için salt okunur tablo önizlemesini merkezi orkestrasyondan geçirir."""
    safe_limit = max(1, min(100, int(limit)))
    raw_sql = f"SELECT * FROM {schema_name}.{table_name} LIMIT {safe_limit};"
    v_sql = runtime.validate_sql(raw_sql, catalog_data)
    qid = yeni_sorgu_id()
    izleyici = dm.SorguDurumIzleyici(qid, dm.SorguDurumu.SORU_ALINDI)
    izleyici.gecis_yap(dm.SorguDurumu.SQL_HAZIR)
    izleyici.gecis_yap(dm.SorguDurumu.CALISTIRILIYOR)
    exec_res = runtime.execute(v_sql, dsn=dsn, allow_demo=False, catalog_data=catalog_data)
    if int(exec_res.get("row_count") or 0) == 0:
        izleyici.gecis_yap(dm.SorguDurumu.VERI_BULUNAMADI)
    else:
        izleyici.gecis_yap(dm.SorguDurumu.CEVAPLANDI, gercek_yurutme=True)
    return {**exec_res, "sorgu_id": qid, "durum": izleyici.durum.value, "gecisler": list(izleyici.gecisler)}


def sorgu_yurut(
    hazirlik: dict[str, Any],
    *,
    onaylandi: bool = False,
    iptal_edildi: bool = False,
    duzenlenmis_sql: str | None = None,
    onay_parmak_izi: str | None = None,
    beklenen_onay_parmak_izi: str | None = None,
    catalog_data: dict[str, Any] | None = None,
    dsn: str | None = None,
    allow_demo: bool = False,
    demo_referansi_mi: bool = False,
    gecmise_kaydet: bool = True,
    gecmis_dosyasi: Path | None = None,
) -> dict[str, Any]:
    """Hazırlanan sorguyu insan onayı, yeniden doğrulama ve salt okunur yürütme ile tamamlar."""
    t0 = time.perf_counter()
    qid = str(hazirlik.get("sorgu_id") or yeni_sorgu_id())
    bas_d = dm.turkce_duruma_cevir(hazirlik.get("durum"))
    izleyici = dm.SorguDurumIzleyici(qid, bas_d)
    if hazirlik.get("gecisler"):
        izleyici.gecisler = [dict(g) for g in hazirlik["gecisler"]]

    sql_raw = str(duzenlenmis_sql if duzenlenmis_sql is not None else hazirlik.get("uretilen_sql") or "").strip()
    edited_txt = str(duzenlenmis_sql or "").strip() if duzenlenmis_sql is not None else ""
    schema_name = str(hazirlik.get("veri_seti") or "lab")

    def _cikti(yurutme: dict[str, Any] | None = None, hata: str = "", onay_st: str = "bekliyor") -> dict[str, Any]:
        toplam_ms = int(hazirlik.get("islem_suresi_ms", 0)) + max(0, int((time.perf_counter() - t0) * 1000))
        durum = izleyici.durum
        sonuc = {
            **hazirlik,
            "sorgu_id": qid,
            "durum": durum.value,
            "eski_durum": dm.eski_duruma_cevir(durum),
            "durum_aciklamasi": dm.durum_aciklamasi(durum),
            "duzenlenmis_sql": edited_txt,
            "onay_durumu": onay_st,
            "yurutme_sonucu": yurutme,
            "hata": hata,
            "gecisler": list(izleyici.gecisler),
            "islem_suresi_ms": toplam_ms,
        }
        sonuc.pop("_izleyici", None)
        if gecmise_kaydet:
            ctx_tbls = (hazirlik.get("baglam") or {}).get("selected_tables", [])
            rc = (yurutme or {}).get("row_count")
            query_hist.append_record(
                question=hazirlik.get("orijinal_soru", ""),
                resolved_question=hazirlik.get("cozumlenmis_soru", ""),
                dataset=schema_name,
                schema=schema_name,
                connection_id=hazirlik.get("baglanti_kimligi", ""),
                schema_version=hazirlik.get("sema_surumu", ""),
                model=hazirlik.get("model", runtime.DEFAULT_MODEL),
                status=durum.value,
                sql=hazirlik.get("uretilen_sql", ""),
                edited_sql=edited_txt,
                tables=ctx_tbls,
                rag_used=hazirlik.get("rag_modu", "E1") != "E0",
                memo_used=hazirlik.get("memo_durumu") == "aktif",
                duration_ms=toplam_ms,
                row_count=rc,
                approval_status=onay_st,
                demo_reference=durum == dm.SorguDurumu.DEMO_REFERANSI,
                error_category=hata[:120] if hata else "",
                path=gecmis_dosyasi,
                sorgu_id=qid,
            )
        return sonuc

    if iptal_edildi:
        izleyici.gecis_yap(dm.SorguDurumu.IPTAL_EDILDI)
        return _cikti(onay_st="iptal")

    if not onaylandi:
        return _cikti(onay_st="bekliyor")

    if demo_referansi_mi:
        izleyici.gecis_yap(dm.SorguDurumu.DEMO_REFERANSI)
        return _cikti(onay_st="demo_referansi")

    beklenen_iz = onay_parmak_izi if onay_parmak_izi is not None else beklenen_onay_parmak_izi
    son_gecerlilik_ts = hazirlik.get("onay_son_gecerlilik_ts")
    if son_gecerlilik_ts is not None and time.time() > float(son_gecerlilik_ts):
        hata_mesaji = "Onay parmak izi süresi doldu; lütfen sorguyu yeniden önizleyip onaylayın."
        izleyici.gecis_yap(dm.SorguDurumu.DOGRULAMA_BASARISIZ, neden=hata_mesaji)
        return _cikti(hata=hata_mesaji, onay_st="reddedildi")

    if beklenen_iz is not None:
        guncel_iz = _onay_parmak_izi_hesapla(
            sql_raw,
            qid,
            str(hazirlik.get("baglanti_kimligi") or ""),
            str(hazirlik.get("sema_surumu") or ""),
        )
        if guncel_iz != beklenen_iz:
            hata_mesaji = "Onay parmak izi uyuşmuyor; SQL, bağlantı veya şema değişmiş olabilir."
            izleyici.gecis_yap(dm.SorguDurumu.DOGRULAMA_BASARISIZ, neden=hata_mesaji)
            return _cikti(hata=hata_mesaji, onay_st="reddedildi")

    try:
        v_sql = (
            hazirlik["validated_sql"]
            if (
                duzenlenmis_sql is None
                and isinstance(hazirlik.get("validated_sql"), runtime.ValidatedSQL)
                and hazirlik["validated_sql"].sql == sql_raw
            )
            else runtime.validate_sql(sql_raw, catalog_data)
        )
    except runtime.InvalidSQLError as exc:
        izleyici.gecis_yap(dm.SorguDurumu.DOGRULAMA_BASARISIZ, neden=str(exc))
        return _cikti(hata=str(exc), onay_st="reddedildi")

    izleyici.gecis_yap(dm.SorguDurumu.CALISTIRILIYOR)

    try:
        exec_res = runtime.execute(v_sql, dsn=dsn, allow_demo=allow_demo, catalog_data=catalog_data)
    except runtime.DatabaseUnavailableError as exc:
        izleyici.gecis_yap(dm.SorguDurumu.VERITABANINA_ERISILEMIYOR, neden=str(exc))
        return _cikti(hata=str(exc), onay_st="onaylandi")
    except runtime.QueryExecutionError as exc:
        izleyici.gecis_yap(dm.SorguDurumu.CALISTIRMA_HATASI, neden=str(exc))
        return _cikti(hata=str(exc), onay_st="onaylandi")

    if exec_res.get("status") == "REJECTED":
        izleyici.gecis_yap(dm.SorguDurumu.CALISTIRMA_HATASI, neden=exec_res.get("error", ""))
        return _cikti(yurutme=exec_res, hata=exec_res.get("error", ""), onay_st="onaylandi")

    if exec_res.get("source") in {"SQLITE_DEMO", "DEMO_FIXTURE_RO"}:
        izleyici.gecis_yap(dm.SorguDurumu.DEMO_REFERANSI)
        return _cikti(yurutme=exec_res, onay_st="demo_referansi")

    if int(exec_res.get("row_count") or 0) == 0:
        izleyici.gecis_yap(dm.SorguDurumu.VERI_BULUNAMADI)
        return _cikti(yurutme=exec_res, onay_st="onaylandi")

    if exec_res.get("truncated"):
        izleyici.gecis_yap(dm.SorguDurumu.SONUC_KIRPILDI)
        return _cikti(yurutme=exec_res, onay_st="onaylandi")

    izleyici.gecis_yap(dm.SorguDurumu.CEVAPLANDI, gercek_yurutme=True)
    return _cikti(yurutme=exec_res, onay_st="onaylandi")
