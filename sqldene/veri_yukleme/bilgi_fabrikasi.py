"""L2 Knowledge Dataset Factory: 6 bilgi veri setinin istatistik ve doğrulama özeti."""

from __future__ import annotations

from typing import Any

from sqldene import bilgi_tabani as knowledge, yansima_uretimi as reflection


def dataset_inventory() -> list[dict[str, Any]]:
    """L2 katmanındaki 6 bilgi veri setinin durumunu ve kayıt sayılarını döndürür."""
    sdict = knowledge.schema_dictionary()
    syns = knowledge.synonyms()
    fks = knowledge.load_json("foreign_keys.json")
    cat = knowledge.load_json("catalog.json")
    shots = knowledge.few_shots()
    eval_items = knowledge.load_json("eval.json")
    splits = reflection.splits()

    col_count = sum(len(t.get("columns", {})) for t in sdict.get("tables", {}).values())
    return [
        {
            "dataset": "Schema Dictionary",
            "file": "data/schema_dictionary.json",
            "count": f"{len(sdict.get('tables', {}))} tablo · {col_count} sütun",
            "status": "Hazır",
        },
        {
            "dataset": "Turkish Synonym Dataset",
            "file": "data/turkish_synonyms.json",
            "count": f"{len(syns)} kavram eşleştirmesi",
            "status": "Hazır",
        },
        {
            "dataset": "Foreign Key Dataset",
            "file": "data/foreign_keys.json",
            "count": f"{len(fks)} FK ilişkisi",
            "status": "Hazır",
        },
        {
            "dataset": "Question-SQL Dataset (Few-Shot)",
            "file": "data/few_shot.jsonl",
            "count": f"{len(shots)} soru-SQL örneği",
            "status": "Hazır",
        },
        {
            "dataset": "Business Rules & Reflection QA",
            "file": "data/catalog.json + sqldene/reflection.py",
            "count": f"{len(cat.get('business_rules', []))} kural · {len(splits['train'])}/{len(splits['dev'])}/{len(splits['test'])} QA",
            "status": "Hazır",
        },
        {
            "dataset": "Gold Standard & Eval Dataset",
            "file": "data/eval.json + benchmark/cases.py",
            "count": f"{len(eval_items)} temel + 40 Gold SQL + 100 Senaryo",
            "status": "Hazır",
        },
    ]
