"""Hata sınıflandırma modülü: başarısız sorguları 6 temel kategoriye ayırır."""

from __future__ import annotations


def category(stage: str, error_msg: str = "", pgcode: str | None = None) -> str:
    """Oluşan hatayı aşama, hata mesajı ve PostgreSQL koduna göre sınıflandırır."""
    msg = (error_msg or "").lower()
    st = (stage or "").lower()

    if st in {"timeout", "db_timeout"} or pgcode == "57014" or "timeout" in msg or "canceling statement" in msg:
        return "timeout"
    if st in {"model", "model_unavailable", "stop_l5"} or "ollama" in msg or "model" in msg:
        return "model_error"
    if pgcode == "42703" or "bilinmeyen sütun" in msg or "unknown column" in msg or ("column" in msg and "does not exist" in msg):
        return "unknown_column"
    if pgcode == "42P01" or "bilinmeyen tablo" in msg or "unknown table" in msg or ("relation" in msg and "does not exist" in msg):
        return "unknown_table"
    if st in {"validate", "validator", "stop_l6"} or "izin verilmeyen" in msg or "yasak" in msg or "rejected" in msg:
        return "validator_rejection"
    if pgcode == "42601" or "syntax" in msg or "sözdizimi" in msg or "parse" in msg:
        return "sql_syntax"
    return "model_error"
