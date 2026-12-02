"""Bilgi yönetim motoru: sözlük, Türkçe kavram eşleştirme ve ek çözümleme."""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"

_TR_SUFFIXES = (
    "lerimizdeki", "larımızdaki", "lerimizde", "larımızda", "lerimizden", "larımızdan",
    "lerimizin", "larımızın", "lerimizi", "larımızı", "lerimize", "larımıza",
    "lerimiz", "larımız", "lerinden", "larından", "lerinde", "larında",
    "lerini", "larını", "lerine", "larına", "lerin", "ların",
    "ımızdaki", "imizdeki", "umuzdaki", "ümüzdeki",
    "ımızda", "imizde", "umuzda", "ümüzde",
    "ımızdan", "imizden", "umuzdan", "ümüzden",
    "ımızın", "imizin", "umuzun", "ümüzün",
    "ımızı", "imizi", "umuzu", "ümüzü",
    "ımıza", "imize", "umuza", "ümüze",
    "ımız", "imiz", "umuz", "ümüz",
    "daki", "deki", "taki", "teki",
    "ndan", "nden", "dan", "den", "tan", "ten",
    "nda", "nde", "da", "de", "ta", "te",
    "nın", "nin", "nun", "nün", "ın", "in", "un", "ün",
    "leri", "ları", "ler", "lar",
    "sı", "si", "su", "sü",
    "ı", "i", "u", "ü", "a", "e",
)

_ASCII_TR_MAP = str.maketrans({
    "ç": "c",
    "ğ": "g",
    "ı": "i",
    "ö": "o",
    "ş": "s",
    "ü": "u",
})


def load_json(path: str | Path) -> Any:
    """UTF-8 kodlamalı JSON dosyasını okur."""
    target = Path(path)
    if not target.is_absolute():
        target = DATA_DIR / target
    return json.loads(target.read_text(encoding="utf-8"))


def schema_dictionary() -> dict[str, Any]:
    """4 tablo ve 15 sütunluk şema sözlüğünü döndürür."""
    return load_json(DATA_DIR / "schema_dictionary.json")


def synonyms() -> list[dict[str, str]]:
    """200 Türkçe kavram eşleştirmesini döndürür."""
    return load_json(DATA_DIR / "turkish_synonyms.json")


def few_shots() -> list[dict[str, Any]]:
    """60+ soru-SQL örneğini JSONL dosyasından okur."""
    path = DATA_DIR / "few_shot.jsonl"
    items: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            items.append(json.loads(line))
    return items


def append_few_shot(
    question: str,
    sql: str,
    tables: list[str] | None = None,
    tags: list[str] | None = None,
    path: Path | None = None,
) -> dict[str, Any]:
    """Doğrulanmış bir Soru-SQL çiftini data/few_shot.jsonl havuzuna ekler."""
    target_path = path or (DATA_DIR / "few_shot.jsonl")
    existing = []
    if target_path.exists():
        for line in target_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                existing.append(json.loads(line))

    q_clean = " ".join(question.split()).strip()
    sql_clean = sql.strip()
    q_norm = normalized(q_clean)
    if not q_clean or not sql_clean:
        return {"saved": False, "reason": "Soru ve SQL boş olamaz."}

    for item in existing:
        if normalized(item.get("question", "")) == q_norm:
            return {"saved": False, "reason": f"Bu soru havuzda zaten kayıtlı ({item.get('id', '')})."}

    next_num = len(existing) + 1
    existing_ids = {item.get("id") for item in existing}
    while f"FS{next_num:02d}" in existing_ids:
        next_num += 1

    record = {
        "id": f"FS{next_num:02d}",
        "question": q_clean,
        "sql": sql_clean,
        "tables": list(tables or []),
        "tags": list(tags or ["user_saved"]),
    }
    with target_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return {"saved": True, "record": record, "total": len(existing) + 1}


def normalized(text: str) -> str:
    """Türkçe metni küçük harfe, aksansız ve sadeleştirilmiş arama biçimine dönüştürür."""
    if not text:
        return ""
    lowered = text.replace("İ", "i").replace("I", "ı").lower()
    decomposed = unicodedata.normalize("NFKD", lowered)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    ascii_tr = stripped.translate(_ASCII_TR_MAP)
    cleaned = re.sub(r"[^a-z0-9]+", " ", ascii_tr)
    return re.sub(r"\s+", " ", cleaned).strip()


def stem_tr(word: str) -> str:
    """Türkçe çekim eklerini hafif kural tabanlı yaklaşımla kırpar (örn. hasilatimiz -> hasilat)."""
    norm = normalized(word)
    if not norm or " " in norm:
        return norm
    norm_suffixes = tuple(normalized(s) for s in _TR_SUFFIXES)
    for suf in sorted(set(norm_suffixes), key=len, reverse=True):
        if norm.endswith(suf) and len(norm) - len(suf) >= 3:
            return norm[: -len(suf)]
    return norm


def _stemmed_text(text: str) -> str:
    toks = normalized(text).split()
    return " ".join(stem_tr(t) for t in toks)


def phrase_index(items: list[dict[str, str]] | None = None) -> list[dict[str, str]]:
    """Kavramları uzun ifadelerden kısa ifadelere doğru sıralar."""
    entries = items if items is not None else synonyms()
    enriched = []
    for item in entries:
        phrase = item["phrase"]
        norm = normalized(phrase)
        enriched.append({
            **item,
            "normalized": norm,
            "stemmed": _stemmed_text(phrase),
        })
    return sorted(enriched, key=lambda x: len(x["normalized"]), reverse=True)


def query_links(question: str) -> list[dict[str, str]]:
    """Kullanıcı sorusundaki Türkçe kavramları tespit eder (tam ifade + ek kırpma)."""
    q_norm = f" {normalized(question)} "
    q_stem = f" {_stemmed_text(question)} "
    q_tokens = normalized(question).split()
    q_stems = [stem_tr(t) for t in q_tokens]

    matches: list[dict[str, str]] = []
    seen_targets: set[tuple[str, str]] = set()

    for entry in phrase_index():
        p_norm = entry["normalized"]
        p_stem = entry["stemmed"]
        if not p_norm:
            continue
        matched = False
        match_mode = "exact"
        if f" {p_norm} " in q_norm:
            matched = True
        elif p_stem and f" {p_stem} " in q_stem:
            matched = True
            match_mode = "stem"
        elif " " not in p_stem and len(p_stem) >= 4:
            if any(st == p_stem or (len(st) >= 5 and st.startswith(p_stem)) for st in q_stems):
                matched = True
                match_mode = "stem"

        if matched:
            key = (entry["phrase"], entry["target"])
            if key not in seen_targets:
                seen_targets.add(key)
                matches.append({
                    "phrase": entry["phrase"],
                    "target": entry["target"],
                    "type": entry.get("type", "concept"),
                    "match_mode": match_mode,
                })
    return matches


def expand_query(question: str) -> str:
    """Arama sorusuna tespit edilen teknik tablo ve sütun adlarını ekler."""
    links = query_links(question)
    targets: list[str] = []
    for link in links:
        t = link["target"]
        if t not in targets:
            targets.append(t)
    if not targets:
        return question
    return f"{question} | Teknik alanlar: {', '.join(targets)}"


def enrich_catalog(base_catalog: dict[str, Any] | None = None) -> dict[str, Any]:
    """Veritabanı kataloğunu Türkçe sözlük ve eşanlamlı kavramlarla zenginleştirir."""
    cat = json.loads(json.dumps(base_catalog)) if base_catalog is not None else load_json(DATA_DIR / "catalog.json")
    sdict = schema_dictionary()
    syn_list = synonyms()

    tables = cat.setdefault("tables", {})
    for tname, tinfo in sdict.get("tables", {}).items():
        if tname not in tables:
            tables[tname] = tinfo
        else:
            tables[tname].setdefault("description", tinfo.get("description", ""))
            cols = tables[tname].setdefault("columns", {})
            for cname, cinfo in tinfo.get("columns", {}).items():
                if cname not in cols:
                    cols[cname] = cinfo
                else:
                    cols[cname].setdefault("description", cinfo.get("description", ""))
                    cols[cname].setdefault("type", cinfo.get("type", "TEXT"))

    cat["synonyms_count"] = len(syn_list)
    cat["synonyms"] = syn_list
    return cat
