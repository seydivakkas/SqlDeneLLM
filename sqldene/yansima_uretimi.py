"""MeMo eğitim verisi üreticisi: 30 iş kuralından 300 eğitim, 60 doğrulama ve 100 test QA kaydı üretir."""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

from sqldene import bilgi_tabani as knowledge

ROOT_DIR = Path(__file__).resolve().parent.parent
OUTPUTS_DIR = ROOT_DIR / "outputs"

_TRAIN_TEMPLATES = [
    "{title} nedir?",
    "Kurumun {title_lower} politikası nasıl uygulanır?",
    "Raporlama sırasında {title_lower} nasıl yorumlanmalıdır?",
    "SQL sorgularında {title_lower} için hangi kural geçerlidir?",
    "{title} konusunda dikkat edilmesi gereken temel ilke nedir?",
    "Analizlerde {title_lower} nasıl hesaplanır veya filtrelenir?",
    "{title} için standart kurumsal tanım nedir?",
    "Veri tabanı sorgulamasında {title_lower} kuralı neyi zorunlu kılar?",
    "Yönetim raporlarında {title_lower} hangi koşulla değerlendirilir?",
    "İş zekâsı ekibi {title_lower} için hangi formülü veya filtreyi kullanır?",
]

_DEV_TEMPLATES = [
    "Doğrulama sorusu: {title_lower} kuralını açıklar mısınız?",
    "Kurumsal bellekte {title_lower} nasıl tanımlanmıştır?",
]

_TEST_TEMPLATES = [
    "Test değerlendirmesi: {title_lower} kuralı nedir?",
    "Denetim açısından {title_lower} hangi kurala tabidir?",
    "Sorgu üretiminde {title_lower} nasıl ele alınır?",
    "Finansal doğruluk için {title_lower} kuralını belirtin.",
]


def _make_record(rule: dict[str, Any], template: str, split_name: str, idx: int) -> dict[str, Any]:
    title = rule["title"]
    question = template.format(title=title, title_lower=title.lower())
    return {
        "id": f"{split_name.upper()}-{idx:03d}",
        "rule_id": rule["id"],
        "split": split_name,
        "question": question,
        "answer": rule["rule"],
        "tables": rule.get("tables", []),
    }


def splits(seed: int = 42) -> dict[str, list[dict[str, Any]]]:
    """30 iş kuralından sıfır soru kesişimli 300 train, 60 dev, 100 test QA grubu oluşturur."""
    cat = knowledge.load_json("catalog.json")
    rules = cat.get("business_rules", [])
    if not rules:
        raise ValueError("catalog.json içinde business_rules bulunamadı.")

    rng = random.Random(seed)
    train_records: list[dict[str, Any]] = []
    dev_records: list[dict[str, Any]] = []
    test_records: list[dict[str, Any]] = []

    for r_idx, rule in enumerate(rules):
        for t_idx, tpl in enumerate(_TRAIN_TEMPLATES):
            train_records.append(_make_record(rule, tpl, "train", len(train_records) + 1))
        for d_idx, tpl in enumerate(_DEV_TEMPLATES):
            dev_records.append(_make_record(rule, tpl, "dev", len(dev_records) + 1))

    # 30 kuraldan 100 benzersiz test sorusu üret (ilk 10 kural için 4 şablon, kalan 20 kural için 3 şablon = 40 + 60 = 100)
    for r_idx, rule in enumerate(rules):
        count = 4 if r_idx < 10 else 3
        for t_idx in range(count):
            test_records.append(_make_record(rule, _TEST_TEMPLATES[t_idx], "test", len(test_records) + 1))

    rng.shuffle(train_records)
    rng.shuffle(dev_records)
    rng.shuffle(test_records)

    return {
        "train": train_records[:300],
        "dev": dev_records[:60],
        "test": test_records[:100],
    }


def main(output_dir: str | Path | None = None, seed: int = 42) -> dict[str, Path]:
    """Oluşturulan QA kayıtlarını outputs/ klasörüne JSONL olarak kaydeder."""
    out = Path(output_dir) if output_dir is not None else OUTPUTS_DIR
    out.mkdir(parents=True, exist_ok=True)
    data = splits(seed=seed)

    written: dict[str, Path] = {}
    for split_name, records in data.items():
        path = out / f"reflection_{split_name}.jsonl"
        path.write_text(
            "\n".join(json.dumps(rec, ensure_ascii=False) for rec in records) + "\n",
            encoding="utf-8",
        )
        written[split_name] = path
    return written


if __name__ == "__main__":
    paths = main()
    for name, p in paths.items():
        print(f"{name}: {p}")
