"""Faz 4 — Concurrency (RLock/LRU), ConnectionPool, COPY 50k+ yükleme ve UI cache testleri."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest

from engine import db_pool
from sqldene import rag_motoru as rag


def test_rag_caches_thread_safe_under_10_threads() -> None:
    """10 eşzamanlı iş parçacığı altında Hybrid ve _GRAPH_CACHE yarış durumu/RuntimeError üretmemelidir."""
    hybrid = rag.Hybrid(force_demo=True)
    cat = rag.catalog()
    questions = [
        "2026-04 döneminde ciroya göre ilk 3 müşteri",
        "Şehirlere göre tamamlanan sipariş ciroları",
        "En çok satan ürünler hangileri?",
        "Müşteri sayısı nedir?",
        "İptal edilen sipariş tutarı",
    ]
    errors: list[Exception] = []

    def _worker(worker_id: int) -> int:
        completed = 0
        for i in range(20):
            hybrid._cached(f"sutun_{worker_id}_{i}", is_query=(i % 2 == 0), namespace=f"ns_{worker_id % 3}")
            completed += 1
        for step in range(3):
            q = f"{questions[(worker_id + step) % len(questions)]} #{worker_id}-{step}"
            ctx = rag.retrieve(q, live_schema=cat, hybrid=hybrid, mode="E1", use_graph_rag=True)
            assert ctx["selected_tables"]
            if step == 1:
                rag.invalidate_schema_cache("lab")
            completed += 1
        return completed

    with ThreadPoolExecutor(max_workers=10) as pool:
        futures = [pool.submit(_worker, idx) for idx in range(10)]
        totals = []
        for fut in futures:
            try:
                totals.append(fut.result())
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

    assert errors == [], f"Eşzamanlı önbellek hatası: {errors}"
    assert sum(totals) == 230
    info = hybrid.cache_info()
    assert info["size"] <= rag.MAX_CACHE_SIZE
    assert len(rag._GRAPH_CACHE) <= rag.MAX_GRAPH_CACHE_SIZE


@pytest.mark.unit
def test_yukleyici_uses_copy_from_stdin_not_executemany() -> None:
    """`yukleyici.py` toplu yüklemede `executemany()` yerine `COPY ... FROM STDIN` kullanmalıdır (canlı 50k testi PG16 integration'da)."""
    from pathlib import Path

    src = (Path(__file__).resolve().parent.parent / "sqldene" / "veri_yukleme" / "yukleyici.py").read_text(encoding="utf-8")
    assert "COPY {}.{} ({}) FROM STDIN" in src
    assert "cur.copy(" in src
    assert "cur.executemany(" not in src


def test_db_pool_thread_safe_singleton_and_close() -> None:
    """Aynı DSN için 10 thread tek bir paylaşımlı ConnectionPool örneği almalıdır."""
    db_pool.close_all_pools()
    dsn = "postgresql://u:p@127.0.0.1:55432/db_pool_test"
    try:
        with ThreadPoolExecutor(max_workers=10) as ex:
            pools = list(ex.map(lambda _: db_pool.get_pool(dsn, min_size=0, max_size=4, timeout=1.0), range(10)))
        assert len({id(p) for p in pools}) == 1
        assert db_pool.pool_count() >= 1
    finally:
        db_pool.close_all_pools()
    assert db_pool.pool_count() == 0
