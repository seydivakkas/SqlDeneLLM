"""Veri Seti Yöneticisi (F02): Çoklu şema kaydı, seçimi, silinmesi ve veri setleri arası açık ilişkiler."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from sqldene import bilgi_tabani as knowledge
from sqldene.veri_yukleme import yukleyici as loader
from sqldene.yapilandirma import ConfigurationError, get_admin_dsn

REGISTRY_PATH = knowledge.DATA_DIR / "datasets.json"


def _default_registry() -> dict[str, Any]:
    return {
        "datasets": {
            "lab": {
                "schema": "lab",
                "display_name": "Örnek Perakende Satış (lab)",
                "description": "Varsayılan benchmark ve eğitim veri seti (4 tablo, 3 FK).",
                "created_at": "2026-01-01T00:00:00",
                "is_default": True,
            }
        },
        "cross_relations": [],
    }


def load_registry() -> dict[str, Any]:
    """Kayıtlı veri setleri ve veri setleri arası ilişkiler dosyasını okur."""
    if REGISTRY_PATH.exists():
        try:
            data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("datasets", {})
                data.setdefault("cross_relations", [])
                return data
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return _default_registry()


def save_registry(data: dict[str, Any]) -> Path:
    """Veri seti kayıt defterini diske UTF-8 JSON olarak yazar."""
    REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return REGISTRY_PATH


def list_datasets(dsn: str | None = None) -> list[dict[str, Any]]:
    """Canlı PostgreSQL şemalarını kayıtlı veri seti üst verileriyle birleştirerek döndürür."""
    reg = load_registry()
    saved_map: dict[str, dict[str, Any]] = reg.get("datasets", {})
    live_schemas = loader.list_user_schemas(dsn=dsn)

    ordered_schemas = list(dict.fromkeys(live_schemas))
    out: list[dict[str, Any]] = []
    for sc in ordered_schemas:
        meta = saved_map.get(sc, {})
        safe = "".join(ch for ch in sc.lower() if ch.isalnum() or ch == "_") or "custom"
        profile_file = knowledge.DATA_DIR / "profiles" / f"{safe}.json"
        adapter_dir = knowledge.ROOT_DIR / "models" / "memo-adapters" / safe
        if sc == "lab" and not adapter_dir.exists():
            adapter_dir = knowledge.ROOT_DIR / "models" / "memo-adapter"

        out.append({
            "schema": sc,
            "display_name": meta.get("display_name") or (
                "Örnek Perakende Satış (lab)" if sc == "lab"
                else ("Örnek İK Veri Seti (hr_demo)" if sc == "hr_demo" else sc)
            ),
            "description": meta.get("description") or f"PostgreSQL `{sc}` şeması",
            "created_at": meta.get("created_at", "—"),
            "is_default": sc == "lab",
            "profile_ready": sc == "lab" or profile_file.exists(),
            "memo_ready": adapter_dir.exists(),
        })
    return out


def register_dataset(
    schema_name: str,
    display_name: str = "",
    description: str = "",
) -> dict[str, Any]:
    """Bir veri setini (PostgreSQL şemasını) kayıt defterine ekler veya günceller."""
    safe = loader.sanitize_identifier(schema_name, "ozel_veri")
    reg = load_registry()
    ds_map = reg.setdefault("datasets", {})
    existing = ds_map.get(safe, {})
    entry = {
        "schema": safe,
        "display_name": display_name.strip() or existing.get("display_name") or safe,
        "description": description.strip() or existing.get("description") or f"PostgreSQL `{safe}` veri seti",
        "created_at": existing.get("created_at") or datetime.now().isoformat(timespec="seconds"),
        "is_default": safe == "lab",
    }
    ds_map[safe] = entry
    save_registry(reg)
    return entry


def delete_dataset(
    schema_name: str,
    drop_pg_schema: bool = False,
    dsn: str | None = None,
) -> dict[str, Any]:
    """Özel veri setini kayıttan (ve istenirse PostgreSQL'den + izole profilinden) kaldırır."""
    safe = loader.sanitize_identifier(schema_name, "")
    if not safe or safe == "lab":
        return {"deleted": False, "reason": "Varsayılan `lab` veri seti silinemez."}

    reg = load_registry()
    ds_map = reg.get("datasets", {})
    existed = safe in ds_map
    ds_map.pop(safe, None)
    reg["cross_relations"] = [
        r for r in reg.get("cross_relations", [])
        if r.get("from_schema") != safe and r.get("to_schema") != safe
    ]
    save_registry(reg)

    profile_path = knowledge.DATA_DIR / "profiles" / f"{safe}.json"
    if profile_path.exists():
        profile_path.unlink(missing_ok=True)

    pg_dropped = False
    pg_error = None
    if drop_pg_schema:
        target_dsn = get_admin_dsn(dsn)
        try:
            import psycopg
            from psycopg import sql as psql

            with psycopg.connect(target_dsn, connect_timeout=3) as conn:
                with conn.cursor() as cur:
                    cur.execute(psql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(psql.Identifier(safe)))
                conn.commit()
            pg_dropped = True
        except (psycopg.Error, OSError, ConfigurationError, ValueError) as exc:
            pg_error = str(exc)

    return {
        "deleted": existed or pg_dropped,
        "schema": safe,
        "pg_dropped": pg_dropped,
        "pg_error": pg_error,
    }


def list_cross_dataset_relations() -> list[dict[str, Any]]:
    """Farklı veri setleri arasında açıkça tanımlanmış ilişkileri listeler."""
    return list(load_registry().get("cross_relations", []))


def add_cross_dataset_relation(
    from_schema: str,
    from_table: str,
    from_column: str,
    to_schema: str,
    to_table: str,
    to_column: str,
    note: str = "",
) -> dict[str, Any]:
    """İki farklı veri seti/şema arasında açık bir ilişki tanımı ekler."""
    reg = load_registry()
    rels: list[dict[str, Any]] = reg.setdefault("cross_relations", [])
    existing_ids = {r.get("id") for r in rels}
    n = len(rels) + 1
    while f"XR{n:02d}" in existing_ids:
        n += 1
    entry = {
        "id": f"XR{n:02d}",
        "from_schema": from_schema.strip(),
        "from_table": from_table.strip(),
        "from_column": from_column.strip(),
        "to_schema": to_schema.strip(),
        "to_table": to_table.strip(),
        "to_column": to_column.strip(),
        "note": note.strip(),
    }
    rels.append(entry)
    save_registry(reg)
    return {"saved": True, "record": entry}


def delete_cross_dataset_relation(rel_id: str) -> dict[str, Any]:
    """Veri setleri arası tanımlı bir ilişkiyi siler."""
    reg = load_registry()
    rels = reg.get("cross_relations", [])
    kept = [r for r in rels if r.get("id") != rel_id]
    deleted = len(kept) != len(rels)
    if deleted:
        reg["cross_relations"] = kept
        save_registry(reg)
    return {"deleted": deleted, "remaining": len(kept)}
