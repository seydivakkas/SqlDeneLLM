"""Veri Setine Özel İzole Bilgi Profilleri (data/profiles/<schema>.json)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqldene import knowledge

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
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "schema": schema_name,
        "table_descriptions": {},
        "column_descriptions": {},
        "business_rules": [],
        "few_shots": [],
    }


def save_profile(schema_name: str, profile: dict[str, Any]) -> Path:
    """Şema bilgi profilini diske UTF-8 JSON olarak kaydeder."""
    path = _profile_path(schema_name)
    profile["schema"] = schema_name
    path.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def ensure_profile_from_catalog(schema_name: str, catalog_data: dict[str, Any]) -> dict[str, Any]:
    """Yeni yüklenen bir şema için tablo ve sütun adlarından otomatik başlangıç sözlüğü oluşturur."""
    prof = load_profile(schema_name)
    changed = False
    t_descs = prof.setdefault("table_descriptions", {})
    c_descs = prof.setdefault("column_descriptions", {})

    for tname, tinfo in catalog_data.get("tables", {}).items():
        if tname not in t_descs:
            t_descs[tname] = tinfo.get("description") or f"{schema_name}.{tname} veri tablosu"
            changed = True
        t_cols = c_descs.setdefault(tname, {})
        for cname, cinfo in tinfo.get("columns", {}).items():
            if cname not in t_cols:
                t_cols[cname] = cinfo.get("description") or f"{cname} ({cinfo.get('type', 'TEXT')})"
                changed = True

    if changed:
        save_profile(schema_name, prof)
    return prof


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
    rid = f"CR{len(rules) + 1:02d}"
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

    rec = {
        "id": f"CFS{len(shots) + 1:02d}",
        "question": " ".join(question.split()).strip(),
        "sql": sql.strip(),
        "tables": list(tables or []),
        "tags": [schema_name],
    }
    shots.append(rec)
    save_profile(schema_name, prof)
    return {"saved": True, "record": rec, "total": len(shots)}
