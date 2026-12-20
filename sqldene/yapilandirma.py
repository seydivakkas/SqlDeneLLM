"""Merkezi ortam değişkeni tabanlı yapılandırma ve hata yönetimi."""

from __future__ import annotations

import os


class ConfigurationError(RuntimeError):
    """Zorunlu bir ortam değişkeni veya yapılandırma değeri eksik/geçersiz olduğunda fırlatılır."""


def get_reader_dsn(dsn: str | None = None) -> str:
    """Salt okunur PostgreSQL DSN değerini açık parametreden veya SQLDENE_READER_DSN ortam değişkeninden alır."""
    value = str(dsn).strip() if dsn is not None and str(dsn).strip() else os.getenv("SQLDENE_READER_DSN", "").strip()
    if not value:
        raise ConfigurationError(
            "SQLDENE_READER_DSN ortam değişkeni tanımlı değil. "
            "Lütfen .env.example dosyasındaki şablona göre ayarlayın veya açıkça dsn parametresi verin."
        )
    return value


def get_admin_dsn(dsn: str | None = None) -> str:
    """Yönetici PostgreSQL DSN değerini açık parametreden veya SQLDENE_ADMIN_DSN ortam değişkeninden alır."""
    value = str(dsn).strip() if dsn is not None and str(dsn).strip() else os.getenv("SQLDENE_ADMIN_DSN", "").strip()
    if not value:
        raise ConfigurationError(
            "SQLDENE_ADMIN_DSN ortam değişkeni tanımlı değil. "
            "Lütfen .env.example dosyasındaki şablona göre ayarlayın veya açıkça dsn parametresi verin."
        )
    return value


def is_experimental_memo_enabled() -> bool:
    """Deneysel MeMo LoRA bellek katmanının açık olup olmadığını döndürür (varsayılan: False)."""
    raw = os.getenv("ENABLE_EXPERIMENTAL_MEMO", "false").strip().lower()
    return raw in {"1", "true", "yes", "on", "evet"}
