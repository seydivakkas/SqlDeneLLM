"""Veri Setine Özel İzole Bilgi Profilleri (data/profiles/<schema>.json)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import sqlglot

from sqldene import iliski_grafi as fk_graph, bilgi_tabani as knowledge

PROFILES_DIR = knowledge.DATA_DIR / "profiles"


def _profile_path(schema_name: str) -> Path:
    PROFILES_DIR.mkdir(parents=True, exist_ok=True)
    safe = "".join(ch for ch in schema_name.lower() if ch.isalnum() or ch == "_") or "custom"
    return PROFILES_DIR / f"{safe}.json"


def load_profile(schema_name: str) -> dict[str, Any]:
    """İlgili şemanın izole bilgi profilini okur; yoksa boş profil şablonu döndürür."""
    path = _profile_path(schema_name)
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("kpis", [])
                return data
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return {
        "schema": schema_name,
        "table_descriptions": {},
        "column_descriptions": {},
        "synonyms": [],
        "business_rules": [],
        "few_shots": [],
        "kpis": [],
    }


def save_profile(schema_name: str, profile: dict[str, Any]) -> Path:
    """Şema bilgi profilini diske UTF-8 JSON olarak kaydeder ve RAG önbelleğini yeniler."""
    path = _profile_path(schema_name)
    profile["schema"] = schema_name
    path.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        from sqldene import rag_motoru

        rag_motoru.invalidate_schema_cache(schema_name)
    except (OSError, ValueError, KeyError, RuntimeError):
        pass
    return path


def _tr_label(identifier: str) -> str:
    """Tablo/sütun adını Türkçe soru kalıbı için okunabilir etikete çevirir."""
    toks = [t for t in identifier.lower().split("_") if t and t not in {"id", "no", "kod"}]
    mapped = []
    for tok in toks:
        tr_list = knowledge._IDENTIFIER_TR_LEXICON.get(tok)
        mapped.append(tr_list[0] if tr_list else tok)
    return " ".join(mapped) if mapped else identifier


def _is_valid_pg_select(sql: str) -> bool:
    try:
        sqlglot.parse_one(sql, read="postgres")
        return True
    except (sqlglot.errors.SqlglotError, ValueError):
        return False


def synthesize_few_shots(schema_name: str, catalog_data: dict[str, Any]) -> list[dict[str, Any]]:
    """Şemanın kendi tablo, sütun, örnek değer ve FK yapısından otomatik Türkçe few-shot SQL üretir."""
    tables = catalog_data.get("tables", {})
    if not tables:
        return []

    fks = fk_graph.infer_virtual_fks(tables, catalog_data.get("foreign_keys", []))
    fk_cols_by_table: dict[str, set[str]] = {}
    for fk in fks:
        fk_cols_by_table.setdefault(fk["from_table"], set()).add(fk["from_column"])

    num_types = ("INT", "NUMERIC", "DECIMAL", "DOUBLE", "REAL", "FLOAT")
    text_types = ("TEXT", "VARCHAR", "CHAR", "CHARACTER")

    table_info_cache: dict[str, dict[str, Any]] = {}
    for tname, tinfo in tables.items():
        cols = tinfo.get("columns", {})
        pks = set(tinfo.get("primary_keys") or [])
        fks_here = fk_cols_by_table.get(tname, set())
        num_cols: list[str] = []
        cat_cols: list[str] = []
        label_cols: list[str] = []
        samples_list: list[tuple[str, str]] = []

        for cname, cinfo in cols.items():
            dtype = str(cinfo.get("type", "TEXT")).upper()
            low = cname.lower()
            is_key = cname in pks or cname in fks_here or low == "id" or low.endswith(("_id", "_no", "_kod"))
            if any(nt in dtype for nt in num_types) and not is_key:
                num_cols.append(cname)
            elif any(tt in dtype for tt in text_types):
                cat_cols.append(cname)
                if any(k in low for k in ("name", "ad", "title", "city", "sehir", "specialty", "type")):
                    label_cols.append(cname)
                for s in (cinfo.get("samples") or [])[:2]:
                    if isinstance(s, str) and 2 <= len(s.strip()) <= 40 and not s.strip().isdigit():
                        samples_list.append((cname, s.strip()))

        table_info_cache[tname] = {
            "num_cols": num_cols,
            "cat_cols": cat_cols,
            "label_col": label_cols[0] if label_cols else (cat_cols[0] if cat_cols else next(iter(cols.keys()), "")),
            "samples": samples_list,
        }

    ordered_tables = sorted(
        tables.keys(),
        key=lambda t: (-len(table_info_cache[t]["num_cols"]), -len(table_info_cache[t]["cat_cols"]), t),
    )
    main_t = ordered_tables[0]
    main_meta = table_info_cache[main_t]
    main_tr = _tr_label(main_t)

    candidates: list[dict[str, Any]] = []

    # 1. Ana tablo toplam kayıt sayısı
    candidates.append({
        "question": f"Toplam kaç {main_tr} kaydı var?",
        "sql": f"SELECT COUNT(*) AS toplam_kayit FROM {schema_name}.{main_t};",
        "tables": [main_t],
    })

    # 2. Örnek değer filtresi (varsa)
    for tname in ordered_tables:
        if table_info_cache[tname]["samples"]:
            scol, sval = table_info_cache[tname]["samples"][0]
            safe_val = sval.replace("'", "''")
            t_tr = _tr_label(tname)
            candidates.append({
                "question": f"{sval} için {t_tr} kayıtlarını listele.",
                "sql": f"SELECT * FROM {schema_name}.{tname} WHERE {scol} = '{safe_val}' LIMIT 20;",
                "tables": [tname],
            })
            break

    # 3. Kategorik dağılım (GROUP BY + COUNT)
    for tname in ordered_tables:
        cats = table_info_cache[tname]["cat_cols"]
        if cats:
            gcol = cats[-1] if len(cats) > 1 else cats[0]
            t_tr = _tr_label(tname)
            c_tr = _tr_label(gcol)
            candidates.append({
                "question": f"{c_tr} kırılımına göre {t_tr} sayısını göster.",
                "sql": f"SELECT {gcol}, COUNT(*) AS kayit_sayisi FROM {schema_name}.{tname} GROUP BY {gcol} ORDER BY kayit_sayisi DESC;",
                "tables": [tname],
            })
            break

    # 4. Sayısal özet (AVG + SUM)
    if main_meta["num_cols"]:
        ncol = main_meta["num_cols"][0]
        n_tr = _tr_label(ncol)
        candidates.append({
            "question": f"{main_tr} tablosunda ortalama ve toplam {n_tr} nedir?",
            "sql": f"SELECT ROUND(AVG({ncol}::numeric), 2) AS ortalama_{ncol}, ROUND(SUM({ncol}::numeric), 2) AS toplam_{ncol} FROM {schema_name}.{main_t};",
            "tables": [main_t],
        })

    # 5. FK JOIN + GROUP BY (ilk 2 FK için)
    for fk in fks[:2]:
        ft, fc, tt, tc = fk["from_table"], fk["from_column"], fk["to_table"], fk["to_column"]
        p_label = table_info_cache.get(tt, {}).get("label_col") or tc
        c_nums = table_info_cache.get(ft, {}).get("num_cols") or []
        tt_tr = _tr_label(tt)
        ft_tr = _tr_label(ft)
        if c_nums:
            ncol = c_nums[0]
            n_tr = _tr_label(ncol)
            q_txt = f"{tt_tr} bazında {ft_tr} sayısı ve ortalama {n_tr} nedir?"
            sql_txt = (
                f"SELECT p.{p_label}, COUNT(*) AS adet, ROUND(AVG(c.{ncol}::numeric), 2) AS ortalama_{ncol} "
                f"FROM {schema_name}.{ft} c "
                f"JOIN {schema_name}.{tt} p ON c.{fc} = p.{tc} "
                f"GROUP BY p.{p_label} ORDER BY ortalama_{ncol} DESC;"
            )
        else:
            q_txt = f"{tt_tr} bazında toplam {ft_tr} sayısını azalan sırada göster."
            sql_txt = (
                f"SELECT p.{p_label}, COUNT(*) AS adet "
                f"FROM {schema_name}.{ft} c "
                f"JOIN {schema_name}.{tt} p ON c.{fc} = p.{tc} "
                f"GROUP BY p.{p_label} ORDER BY adet DESC;"
            )
        candidates.append({"question": q_txt, "sql": sql_txt, "tables": [ft, tt]})

    # 6. En yüksek 5 kayıt (ORDER BY DESC LIMIT 5)
    if main_meta["num_cols"]:
        ncol = main_meta["num_cols"][0]
        lcol = main_meta["label_col"]
        sel_cols = f"{lcol}, {ncol}" if lcol and lcol != ncol else ncol
        n_tr = _tr_label(ncol)
        candidates.append({
            "question": f"En yüksek {n_tr} değerine sahip ilk 5 {main_tr} kaydını göster.",
            "sql": f"SELECT {sel_cols} FROM {schema_name}.{main_t} ORDER BY {ncol} DESC LIMIT 5;",
            "tables": [main_t],
        })

    shots: list[dict[str, Any]] = []
    seen_q: set[str] = set()
    for cand in candidates:
        q_norm = knowledge.normalized(cand["question"])
        if q_norm in seen_q or not _is_valid_pg_select(cand["sql"]):
            continue
        seen_q.add(q_norm)
        shots.append({
            "id": f"AFS{len(shots) + 1:02d}",
            "question": cand["question"],
            "sql": cand["sql"],
            "tables": cand["tables"],
            "tags": [schema_name, "auto_rag04"],
            "auto_generated": True,
        })
        if len(shots) >= 6:
            break
    return shots


def add_profile_synonym(
    schema_name: str,
    phrase: str,
    target: str,
    syn_type: str = "custom",
) -> dict[str, Any]:
    """Özel şema profiline Türkçe kavram-sütun eşlemesi (RAG-01) ekler."""
    prof = load_profile(schema_name)
    syns: list[dict[str, Any]] = prof.setdefault("synonyms", [])
    ph_clean = " ".join(phrase.split()).strip()
    tgt_clean = target.strip()
    if not ph_clean or not tgt_clean:
        return {"saved": False, "reason": "Kavram ve hedef alan boş olamaz."}
    norm_ph = knowledge.normalized(ph_clean)
    for item in syns:
        if knowledge.normalized(item.get("phrase", "")) == norm_ph and item.get("target") == tgt_clean:
            return {"saved": False, "reason": "Bu kavram eşlemesi zaten kayıtlı."}
    entry = {"phrase": ph_clean, "target": tgt_clean, "type": syn_type}
    syns.append(entry)
    save_profile(schema_name, prof)
    return {"saved": True, "record": entry, "total": len(syns)}


def synthesize_initial_business_rules(schema_name: str, catalog_data: dict[str, Any]) -> list[dict[str, Any]]:
    """Katalogdaki durum sütunları, FK ilişkileri ve PK tanımlarından ilk taslak iş kurallarını üretir."""
    tables = catalog_data.get("tables") or {}
    if not tables:
        return []

    drafts: list[dict[str, Any]] = []
    idx = 1

    # 1. Durum / statü sütunlarında hariç tutulabilecek değerler için taslak kural
    status_tokens = ("status", "durum", "state", "aktif", "active")
    neg_tokens = ("iptal", "cancel", "pasif", "inactive", "deleted", "silindi", "red", "rejected")
    for tname, tinfo in tables.items():
        for cname, cinfo in (tinfo.get("columns") or {}).items():
            low_col = cname.lower()
            if not any(tok in low_col for tok in status_tokens):
                continue
            samples = [str(s).strip() for s in (cinfo.get("samples") or []) if str(s).strip()]
            matched_neg = [s for s in samples if any(nt in s.lower() for nt in neg_tokens)]
            if matched_neg:
                drafts.append({
                    "id": f"AR{idx:02d}",
                    "title": f"{tname}.{cname} durum filtresi (taslak)",
                    "rule": (
                        f"`{tname}` tablosundaki `{cname}` sütununda {', '.join(matched_neg[:3])} gibi "
                        "değerler bulunuyor. Toplam/özet sorgularda bu kayıtların hariç tutulup tutulmayacağını "
                        "kurum iş kuralına göre netleştirin."
                    ),
                    "tables": [tname],
                    "must_contain": "",
                    "auto_generated": True,
                })
                idx += 1

    # 2. FK birleştirme (JOIN) taslağı
    fks = catalog_data.get("foreign_keys") or []
    if fks:
        fk_summary = ", ".join(
            f"{fk['from_table']}.{fk['from_column']} = {fk['to_table']}.{fk['to_column']}"
            for fk in fks[:5]
        )
        if len(fks) > 5:
            fk_summary += f" (+{len(fks) - 5} ilişki)"
        fk_tables = sorted({fk["from_table"] for fk in fks} | {fk["to_table"] for fk in fks})
        drafts.append({
            "id": f"AR{idx:02d}",
            "title": f"{schema_name} onaylı JOIN ilişkileri (taslak)",
            "rule": f"Çok tablolu sorgularda yalnızca onaylı FK ilişkilerini kullanın: {fk_summary}.",
            "tables": fk_tables,
            "must_contain": "",
            "auto_generated": True,
        })
        idx += 1

    # 3. Birincil anahtar (PK) sayım/tekillik taslağı
    pk_parts: list[str] = []
    pk_tables: list[str] = []
    for tname, tinfo in tables.items():
        pks = tinfo.get("primary_keys") or []
        if pks:
            pk_parts.append(f"{tname}({', '.join(pks)})")
            pk_tables.append(tname)
    if pk_parts:
        drafts.append({
            "id": f"AR{idx:02d}",
            "title": "Birincil anahtar ile tekil sayım (taslak)",
            "rule": (
                f"Kayıt sayısı ve tekil varlık hesaplamalarında birincil anahtarları esas alın: "
                f"{', '.join(pk_parts[:6])}."
            ),
            "tables": pk_tables,
            "must_contain": "",
            "auto_generated": True,
        })

    return drafts


def ensure_profile_from_catalog(schema_name: str, catalog_data: dict[str, Any]) -> dict[str, Any]:
    """Yeni yüklenen bir şema için otomatik sözlük, taslak iş kuralları ve RAG-04 few-shot havuzu oluşturur."""
    prof = load_profile(schema_name)
    changed = False
    t_descs = prof.setdefault("table_descriptions", {})
    c_descs = prof.setdefault("column_descriptions", {})
    prof.setdefault("synonyms", [])
    rules = prof.setdefault("business_rules", [])

    for tname, tinfo in catalog_data.get("tables", {}).items():
        if tname not in t_descs:
            t_descs[tname] = tinfo.get("description") or f"{schema_name}.{tname} veri tablosu"
            changed = True
        t_cols = c_descs.setdefault(tname, {})
        for cname, cinfo in tinfo.get("columns", {}).items():
            if cname not in t_cols:
                sem = knowledge.semantic_tags_for_column(tname, cname, cinfo)
                base_desc = cinfo.get("description") or f"{cname} ({cinfo.get('type', 'TEXT')})"
                t_cols[cname] = f"{base_desc} · {sem}" if sem and sem not in base_desc else base_desc
                changed = True

    if catalog_data.get("tables") and not prof.get("business_rules_initialized"):
        existing_ids = {r.get("id") for r in rules}
        for draft in synthesize_initial_business_rules(schema_name, catalog_data):
            if draft["id"] not in existing_ids:
                rules.append(draft)
                existing_ids.add(draft["id"])
        prof["business_rules_initialized"] = True
        changed = True

    sig = sorted(catalog_data.get("tables", {}).keys())
    existing_shots: list[dict[str, Any]] = prof.get("few_shots", [])
    has_auto = any(fs.get("auto_generated") for fs in existing_shots)
    already_initialized = bool(prof.get("auto_shots_initialized")) or has_auto
    if sig and (prof.get("tables_signature") != sig or not already_initialized):
        user_shots = [fs for fs in existing_shots if not fs.get("auto_generated")]
        auto_shots = synthesize_few_shots(schema_name, catalog_data)
        prof["few_shots"] = user_shots + auto_shots
        prof["tables_signature"] = sig
        prof["auto_shots_initialized"] = True
        changed = True

    if changed:
        save_profile(schema_name, prof)
    return prof


def update_table_descriptions(schema_name: str, rows: list[dict[str, str]]) -> dict[str, Any]:
    """Özel şema profilindeki tablo açıklamalarını toplu günceller."""
    prof = load_profile(schema_name)
    t_descs = prof.setdefault("table_descriptions", {})
    updated = 0
    for row in rows:
        tname = str(row.get("Tablo") or row.get("table") or "").strip()
        desc = str(row.get("Açıklama") if "Açıklama" in row else row.get("description", "")).strip()
        if not tname:
            continue
        if t_descs.get(tname) != desc:
            t_descs[tname] = desc
            updated += 1
    save_profile(schema_name, prof)
    return {"updated": updated}


def update_column_descriptions(schema_name: str, rows: list[dict[str, str]]) -> dict[str, Any]:
    """Özel şema profilindeki sütun açıklamalarını toplu günceller."""
    prof = load_profile(schema_name)
    c_descs = prof.setdefault("column_descriptions", {})
    updated = 0
    for row in rows:
        tname = str(row.get("Tablo") or row.get("table") or "").strip()
        cname = str(row.get("Sütun") or row.get("column") or "").strip()
        desc = str(row.get("Açıklama") if "Açıklama" in row else row.get("description", "")).strip()
        if not tname or not cname:
            continue
        t_cols = c_descs.setdefault(tname, {})
        if t_cols.get(cname) != desc:
            t_cols[cname] = desc
            updated += 1
    save_profile(schema_name, prof)
    return {"updated": updated}


def reset_schema_descriptions(schema_name: str, catalog_data: dict[str, Any]) -> dict[str, Any]:
    """Tablo ve sütun açıklamalarını katalogdan otomatik anlamsal etiketlerle yeniden üretir."""
    prof = load_profile(schema_name)
    t_descs: dict[str, str] = {}
    c_descs: dict[str, dict[str, str]] = {}
    for tname, tinfo in catalog_data.get("tables", {}).items():
        t_descs[tname] = tinfo.get("description") or f"{schema_name}.{tname} veri tablosu"
        t_cols: dict[str, str] = {}
        for cname, cinfo in tinfo.get("columns", {}).items():
            sem = knowledge.semantic_tags_for_column(tname, cname, cinfo)
            base_desc = cinfo.get("description") or f"{cname} ({cinfo.get('type', 'TEXT')})"
            t_cols[cname] = f"{base_desc} · {sem}" if sem and sem not in base_desc else base_desc
        c_descs[tname] = t_cols
    prof["table_descriptions"] = t_descs
    prof["column_descriptions"] = c_descs
    save_profile(schema_name, prof)
    return prof


def delete_profile_synonym(schema_name: str, phrase: str, target: str) -> dict[str, Any]:
    """Özel şema profilinden eşleşen RAG-01 kavram eşlemesini siler."""
    prof = load_profile(schema_name)
    syns: list[dict[str, Any]] = prof.get("synonyms", [])
    norm_ph = knowledge.normalized(phrase)
    tgt_clean = target.strip()
    kept = [
        item for item in syns
        if not (knowledge.normalized(item.get("phrase", "")) == norm_ph and str(item.get("target", "")).strip() == tgt_clean)
    ]
    deleted = len(kept) != len(syns)
    if deleted:
        prof["synonyms"] = kept
        save_profile(schema_name, prof)
    return {"deleted": deleted, "remaining": len(kept)}


def add_profile_rule(
    schema_name: str,
    title: str,
    rule_text: str,
    tables: list[str] | None = None,
    must_contain: str = "",
) -> dict[str, Any]:
    """Özel şema profiline yeni bir iş kuralı ekler."""
    prof = load_profile(schema_name)
    rules: list[dict[str, Any]] = prof.setdefault("business_rules", [])
    existing_ids = {r.get("id") for r in rules}
    n = len(rules) + 1
    while f"CR{n:02d}" in existing_ids:
        n += 1
    rid = f"CR{n:02d}"
    entry = {
        "id": rid,
        "title": title.strip() or rid,
        "rule": rule_text.strip(),
        "tables": list(tables or []),
        "must_contain": must_contain.strip(),
    }
    rules.append(entry)
    save_profile(schema_name, prof)
    return entry


def update_profile_rule(
    schema_name: str,
    rule_id: str,
    title: str,
    rule_text: str,
    must_contain: str = "",
    tables: list[str] | None = None,
) -> dict[str, Any]:
    """Özel şema profilindeki mevcut bir iş kuralını günceller."""
    prof = load_profile(schema_name)
    rules: list[dict[str, Any]] = prof.get("business_rules", [])
    for r in rules:
        if r.get("id") == rule_id:
            r["title"] = title.strip() or rule_id
            r["rule"] = rule_text.strip()
            r["must_contain"] = must_contain.strip()
            if tables is not None:
                r["tables"] = list(tables)
            save_profile(schema_name, prof)
            return {"updated": True, "record": r}
    return {"updated": False, "reason": f"Kural bulunamadı: {rule_id}"}


def delete_profile_rule(schema_name: str, rule_id: str) -> dict[str, Any]:
    """Özel şema profilinden bir iş kuralını siler."""
    prof = load_profile(schema_name)
    rules: list[dict[str, Any]] = prof.get("business_rules", [])
    kept = [r for r in rules if r.get("id") != rule_id]
    deleted = len(kept) != len(rules)
    if deleted:
        prof["business_rules"] = kept
        save_profile(schema_name, prof)
    return {"deleted": deleted, "remaining": len(kept)}


FEW_SHOT_ASAMALARI: tuple[str, ...] = (
    "ONERILDI",
    "GUVENLIK_DOGRULANDI",
    "CALISTIRMA_DOGRULANDI",
    "ANLAMSAL_INCELEME",
    "ONAYLANDI",
    "AKTIF",
)


def propose_profile_few_shot(
    schema_name: str,
    question: str,
    sql: str,
    tables: list[str] | None = None,
    tags: list[str] | None = None,
) -> dict[str, Any]:
    """Kullanıcı geri bildiriminden gelen örneği doğrudan aktif etmeden `ONERILDI` aşamasında kaydeder."""
    prof = load_profile(schema_name)
    shots: list[dict[str, Any]] = prof.setdefault("few_shots", [])
    q_norm = knowledge.normalized(question)
    for item in shots:
        if knowledge.normalized(item.get("question", "")) == q_norm:
            return {"saved": False, "reason": f"Bu soru `{schema_name}` profilinde zaten kayıtlı ({item.get('id')})."}

    existing_ids = {s.get("id") for s in shots}
    n = len(shots) + 1
    while f"PFS{n:02d}" in existing_ids:
        n += 1
    rec = {
        "id": f"PFS{n:02d}",
        "question": " ".join(question.split()).strip(),
        "sql": sql.strip(),
        "tables": list(tables or []),
        "tags": list(tags or [schema_name, "onerildi"]),
        "auto_generated": False,
        "lifecycle_status": "ONERILDI",
    }
    shots.append(rec)
    save_profile(schema_name, prof)
    return {"saved": True, "record": rec, "lifecycle_status": "ONERILDI", "total": len(shots)}


def advance_few_shot_status(
    schema_name: str,
    shot_id: str,
    yeni_asama: str,
) -> dict[str, Any]:
    """Önerilen few-shot örneğini izinli yaşam döngüsü aşamasına geçirir."""
    target_stage = str(yeni_asama or "").strip().upper()
    if target_stage not in FEW_SHOT_ASAMALARI:
        return {"updated": False, "reason": f"Geçersiz yaşam döngüsü aşaması: {yeni_asama}"}
    prof = load_profile(schema_name)
    for item in prof.get("few_shots", []):
        if item.get("id") == shot_id:
            item["lifecycle_status"] = target_stage
            save_profile(schema_name, prof)
            return {"updated": True, "record": item, "lifecycle_status": target_stage}
    return {"updated": False, "reason": f"Örnek bulunamadı: {shot_id}"}


def add_profile_few_shot(
    schema_name: str,
    question: str,
    sql: str,
    tables: list[str] | None = None,
) -> dict[str, Any]:
    """Özel şema profiline doğrulanmış bir Soru-SQL örneği ekler."""
    prof = load_profile(schema_name)
    shots: list[dict[str, Any]] = prof.setdefault("few_shots", [])
    q_norm = knowledge.normalized(question)
    for item in shots:
        if knowledge.normalized(item.get("question", "")) == q_norm:
            return {"saved": False, "reason": f"Bu soru `{schema_name}` profilinde zaten kayıtlı ({item.get('id')})."}

    existing_ids = {s.get("id") for s in shots}
    n = len(shots) + 1
    while f"CFS{n:02d}" in existing_ids:
        n += 1
    rec = {
        "id": f"CFS{n:02d}",
        "question": " ".join(question.split()).strip(),
        "sql": sql.strip(),
        "tables": list(tables or []),
        "tags": [schema_name],
        "auto_generated": False,
    }
    shots.append(rec)
    save_profile(schema_name, prof)
    return {"saved": True, "record": rec, "total": len(shots)}


def delete_profile_few_shot(schema_name: str, shot_id: str) -> dict[str, Any]:
    """Özel şema profilinden bir few-shot örneğini siler."""
    prof = load_profile(schema_name)
    shots: list[dict[str, Any]] = prof.get("few_shots", [])
    kept = [s for s in shots if s.get("id") != shot_id]
    deleted = len(kept) != len(shots)
    if deleted:
        prof["few_shots"] = kept
        prof["auto_shots_initialized"] = True
        save_profile(schema_name, prof)
    return {"deleted": deleted, "remaining": len(kept)}


def refresh_auto_few_shots(schema_name: str, catalog_data: dict[str, Any]) -> dict[str, Any]:
    """Kullanıcı örneklerini koruyarak otomatik AFS* few-shot örneklerini yeniden sentezler."""
    prof = load_profile(schema_name)
    existing_shots: list[dict[str, Any]] = prof.get("few_shots", [])
    user_shots = [fs for fs in existing_shots if not fs.get("auto_generated")]
    auto_shots = synthesize_few_shots(schema_name, catalog_data)
    prof["few_shots"] = user_shots + auto_shots
    prof["tables_signature"] = sorted(catalog_data.get("tables", {}).keys())
    prof["auto_shots_initialized"] = True
    save_profile(schema_name, prof)
    return {
        "refreshed": True,
        "auto_count": len(auto_shots),
        "user_count": len(user_shots),
        "total": len(prof["few_shots"]),
    }


def validate_kpi_formula(formula: str, catalog_data: dict[str, Any] | None = None) -> dict[str, Any]:
    """KPI SQL hesaplama ifadesini SQLGlot ile sözdizimi ve güvenlik açısından doğrular."""
    expr = (formula or "").strip()
    if not expr:
        return {"valid": False, "error": "SQL hesaplama ifadesi boş olamaz."}
    if ";" in expr:
        return {"valid": False, "error": "KPI ifadesinde noktalı virgül (;) kullanılamaz."}
    forbidden = ("drop ", "delete ", "update ", "insert ", "alter ", "attach ", "copy ", "truncate ")
    low = expr.lower()
    if any(tok in low for tok in forbidden):
        return {"valid": False, "error": "KPI ifadesinde yazma veya DDL komutu kullanılamaz."}
    try:
        parsed = sqlglot.parse_one(f"SELECT {expr} AS kpi_deger", read="postgres")
        if parsed is None:
            return {"valid": False, "error": "Geçerli bir SQL ifadesi ayrıştırılamadı."}
    except (sqlglot.errors.SqlglotError, ValueError) as exc:
        return {"valid": False, "error": f"SQL sözdizimi hatası: {exc}"}
    return {"valid": True, "error": ""}


def add_profile_kpi(
    schema_name: str,
    name: str,
    synonyms: list[str] | str,
    description: str,
    formula: str,
    tables: list[str],
    columns: list[str],
    mandatory_filters: str = "",
    unit: str = "",
    approved: bool = True,
    catalog_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Özel şema profiline doğrulanmış bir semantik KPI tanımı ekler."""
    val = validate_kpi_formula(formula, catalog_data)
    if not val["valid"]:
        return {"saved": False, "reason": val["error"]}
    clean_name = " ".join((name or "").split()).strip()
    if not clean_name:
        return {"saved": False, "reason": "KPI adı boş olamaz."}

    prof = load_profile(schema_name)
    kpis: list[dict[str, Any]] = prof.setdefault("kpis", [])
    existing_ids = {k.get("id") for k in kpis}
    n = len(kpis) + 1
    while f"KPI{n:02d}" in existing_ids:
        n += 1
    syn_list = (
        [s.strip() for s in synonyms.split(",") if s.strip()]
        if isinstance(synonyms, str)
        else [str(s).strip() for s in (synonyms or []) if str(s).strip()]
    )
    entry = {
        "id": f"KPI{n:02d}",
        "name": clean_name,
        "synonyms": syn_list,
        "description": (description or "").strip(),
        "formula": formula.strip(),
        "tables": list(dict.fromkeys(tables or [])),
        "columns": list(dict.fromkeys(columns or [])),
        "mandatory_filters": (mandatory_filters or "").strip(),
        "unit": (unit or "").strip(),
        "approved": bool(approved),
    }
    kpis.append(entry)
    save_profile(schema_name, prof)
    return {"saved": True, "record": entry, "total": len(kpis)}


def update_profile_kpi(
    schema_name: str,
    kpi_id: str,
    name: str,
    synonyms: list[str] | str,
    description: str,
    formula: str,
    tables: list[str],
    columns: list[str],
    mandatory_filters: str = "",
    unit: str = "",
    approved: bool = True,
) -> dict[str, Any]:
    """Mevcut bir semantik KPI tanımını doğrulayarak günceller."""
    val = validate_kpi_formula(formula)
    if not val["valid"]:
        return {"updated": False, "reason": val["error"]}
    prof = load_profile(schema_name)
    kpis: list[dict[str, Any]] = prof.get("kpis", [])
    syn_list = (
        [s.strip() for s in synonyms.split(",") if s.strip()]
        if isinstance(synonyms, str)
        else [str(s).strip() for s in (synonyms or []) if str(s).strip()]
    )
    for k in kpis:
        if k.get("id") == kpi_id:
            k["name"] = " ".join((name or kpi_id).split()).strip()
            k["synonyms"] = syn_list
            k["description"] = (description or "").strip()
            k["formula"] = formula.strip()
            k["tables"] = list(dict.fromkeys(tables or []))
            k["columns"] = list(dict.fromkeys(columns or []))
            k["mandatory_filters"] = (mandatory_filters or "").strip()
            k["unit"] = (unit or "").strip()
            k["approved"] = bool(approved)
            save_profile(schema_name, prof)
            return {"updated": True, "record": k}
    return {"updated": False, "reason": f"KPI bulunamadı: {kpi_id}"}


def set_kpi_approval(schema_name: str, kpi_id: str, approved: bool) -> dict[str, Any]:
    """Semantik KPI onay durumunu değiştirir."""
    prof = load_profile(schema_name)
    for k in prof.get("kpis", []):
        if k.get("id") == kpi_id:
            k["approved"] = bool(approved)
            save_profile(schema_name, prof)
            return {"updated": True, "approved": bool(approved)}
    return {"updated": False}


def delete_profile_kpi(schema_name: str, kpi_id: str) -> dict[str, Any]:
    """Özel şema profilinden bir KPI tanımını siler."""
    prof = load_profile(schema_name)
    kpis: list[dict[str, Any]] = prof.get("kpis", [])
    kept = [k for k in kpis if k.get("id") != kpi_id]
    deleted = len(kept) != len(kpis)
    if deleted:
        prof["kpis"] = kept
        save_profile(schema_name, prof)
    return {"deleted": deleted, "remaining": len(kept)}
