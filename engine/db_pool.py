"""Thread-safe PostgreSQL bağlantı havuzu (`psycopg_pool.ConnectionPool`) yöneticisi."""

from __future__ import annotations

import atexit
import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg

logger = logging.getLogger(__name__)

_ORIG_PSYCOPG_CONNECT = psycopg.connect
_POOL_LOCK = threading.RLock()
_POOLS: dict[str, Any] = {}


def get_pool(dsn: str, *, min_size: int = 0, max_size: int = 10, timeout: float = 5.0) -> Any:
    """Verilen DSN için thread-safe paylaşımlı `ConnectionPool` döndürür."""
    from psycopg_pool import ConnectionPool

    with _POOL_LOCK:
        pool = _POOLS.get(dsn)
        if pool is None or getattr(pool, "closed", False):
            pool = ConnectionPool(
                conninfo=dsn,
                min_size=min_size,
                max_size=max_size,
                timeout=timeout,
                open=True,
                kwargs={"connect_timeout": max(1, int(timeout))},
            )
            _POOLS[dsn] = pool
        return pool


@contextmanager
def get_connection(dsn: str, *, connect_timeout: int = 2) -> Iterator[Any]:
    """PostgreSQL bağlantısını `ConnectionPool` üzerinden ödünç verir.

    Testlerde `psycopg.connect` monkeypatch edildiyse test izolasyonunu korumak için
    doğrudan yamalanmış `psycopg.connect` çağrılır.
    """
    if psycopg.connect is not _ORIG_PSYCOPG_CONNECT:
        with psycopg.connect(dsn, connect_timeout=connect_timeout) as conn:
            yield conn
        return

    from psycopg_pool import PoolTimeout

    pool = get_pool(dsn, min_size=0, max_size=10, timeout=float(max(1, connect_timeout)))
    try:
        with pool.connection(timeout=float(max(1, connect_timeout))) as conn:
            yield conn
    except PoolTimeout as exc:
        raise psycopg.OperationalError(f"PostgreSQL bağlantı havuzu zaman aşımı: {exc}") from exc


def close_all_pools() -> None:
    """Açık tüm PostgreSQL bağlantı havuzlarını güvenli biçimde kapatır."""
    with _POOL_LOCK:
        for dsn, pool in list(_POOLS.items()):
            try:
                pool.close()
            except (psycopg.Error, OSError, RuntimeError) as exc:
                logger.debug("Havuz kapatılırken uyarı (%s): %s", dsn[:24], exc)
        _POOLS.clear()


def pool_count() -> int:
    """Aktif havuz sayısını döndürür."""
    with _POOL_LOCK:
        return len(_POOLS)


atexit.register(close_all_pools)
