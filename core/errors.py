"""TRSQL Studio ortak istisna (exception) hiyerarşisi."""

from __future__ import annotations


class AppError(Exception):
    """Tüm uygulama düzeyi hatalar için kök sınıf."""


class ValidationError(AppError, ValueError):
    """SQL veya bağlam doğrulama hataları için temel sınıf."""


class InvalidSQLError(ValidationError):
    """Doğrulanmamış, çoklu ifadeli veya güvenlik kuralını ihlal eden SQL için fırlatılır."""


class ContextValidationError(ValidationError, RuntimeError):
    """CB11 bağlam doğrulaması başarısız olduğunda fırlatılır; model çağrılmaz."""


class SecurityError(AppError):
    """Güvenlik politikası, hassas veri veya yetki ihlali hataları."""


class CatalogError(AppError):
    """Katalog, şema veya meta veri okuma hataları."""


class ExecutionError(AppError, RuntimeError):
    """Veritabanı bağlantısı veya sorgu yürütme hataları."""


class DatabaseUnavailableError(ExecutionError):
    """Yerel PostgreSQL veritabanına erişilemediğinde fırlatılır."""


class QueryExecutionError(ExecutionError):
    """Bağlantı kurulduktan sonra sorgu PostgreSQL tarafından reddedildiğinde fırlatılır."""

    def __init__(self, message: str, sqlstate: str | None = None) -> None:
        super().__init__(message)
        self.sqlstate = sqlstate


class LLMClientError(AppError, RuntimeError):
    """Yerel LLM istemcisi (Ollama HTTP) hataları."""


class ModelUnavailableError(LLMClientError):
    """Yerel Ollama servisine erişilemediğinde fırlatılır."""
