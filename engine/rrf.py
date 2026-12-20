"""Ölçek bağımsız saf sıra-tabanlı Reciprocal Rank Fusion (RRF) motoru."""

from __future__ import annotations

from collections.abc import Mapping, Sequence


def rank_from_scores(doc_ids: Sequence[str], scores: Mapping[str, float]) -> list[str]:
    """Bir kanaldaki ham skorları azalan sırada kesin bir belge sıralamasına (`rank`) çevirir.

    Skoru <= 0 olan belgeler o kanalda eşleşmemiş sayılır ve sıralamaya dahil edilmez.
    """
    scored = [(doc_id, float(scores.get(doc_id, 0.0)), idx) for idx, doc_id in enumerate(doc_ids)]
    positive = [item for item in scored if item[1] > 0.0]
    positive.sort(key=lambda item: (-item[1], item[2]))
    return [item[0] for item in positive]


def fuse_ranks(
    channels: Mapping[str, Sequence[str]],
    weights: Mapping[str, float],
    *,
    k: int = 60,
    all_doc_ids: Sequence[str] | None = None,
) -> list[tuple[str, float, dict[str, int]]]:
    """Birden fazla kanalı yalnızca standart RRF ile birleştirir: `sum(w_i / (k + rank_i))`.

    Ham skorlar (BM25, cosine, PPR) asla doğrudan toplanmaz; her kanal 1-tabanlı sıraya
    dönüştürüldükten sonra ölçekten bağımsız olarak birleştirilir.
    """
    rrf_k = max(1, int(k))
    scores: dict[str, float] = {}
    ranks_by_doc: dict[str, dict[str, int]] = {}
    order_index: dict[str, int] = {}

    if all_doc_ids is not None:
        for idx, did in enumerate(all_doc_ids):
            scores.setdefault(did, 0.0)
            ranks_by_doc.setdefault(did, {})
            order_index.setdefault(did, idx)

    for ch_name, ranked_ids in channels.items():
        w = float(weights.get(ch_name, 0.0))
        if w <= 0.0:
            continue
        for pos, did in enumerate(ranked_ids, start=1):
            order_index.setdefault(did, len(order_index))
            scores[did] = scores.get(did, 0.0) + (w / float(rrf_k + pos))
            ranks_by_doc.setdefault(did, {})[ch_name] = pos

    fused = [
        (did, round(scores[did], 6), ranks_by_doc.get(did, {}))
        for did in scores
    ]
    fused.sort(key=lambda item: (-item[1], order_index.get(item[0], 0)))
    return fused
