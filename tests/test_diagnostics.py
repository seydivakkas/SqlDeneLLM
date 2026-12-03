"""Hata sınıflandırma (diagnostics) ve evaluate normalize testleri."""

from decimal import Decimal

from kiyaslama import tani as diagnostics
from sqldene import degerlendirme as evaluate


def test_diagnostics_categories() -> None:
    assert diagnostics.category("execute", "column x does not exist", pgcode="42703") == "unknown_column"
    assert diagnostics.category("execute", "relation y does not exist", pgcode="42P01") == "unknown_table"
    assert diagnostics.category("execute", "syntax error at or near", pgcode="42601") == "sql_syntax"
    assert diagnostics.category("validate", "İzin verilmeyen SQL komutu") == "validator_rejection"
    assert diagnostics.category("execute", "canceling statement due to statement timeout", pgcode="57014") == "timeout"
    assert diagnostics.category("stop_l5", "Ollama Qwen3.5-4B erişilemiyor") == "model_error"


def test_evaluate_normalize_numeric_equivalence() -> None:
    r1 = evaluate.normalize([[100], [Decimal("250.50")]])
    r2 = evaluate.normalize([["100.00"], [250.5]])
    assert r1 == r2
