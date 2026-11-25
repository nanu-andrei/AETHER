"""Deterministic Reciprocal Rank Fusion (RRF) for dense + lexical retrieval rankings."""

from __future__ import annotations

from collections import defaultdict


def reciprocal_rank_fusion(rankings: list[list[str]], *, k: int = 60) -> list[str]:
    """Fuse multiple ordered chunk ID lists deterministically using rank-based RRF."""
    scores: dict[str, float] = defaultdict(float)
    for ranking in rankings:
        for rank, chunk_id in enumerate(dict.fromkeys(ranking), start=1):
            scores[chunk_id] += 1.0 / (k + rank)
    return sorted(scores, key=lambda cid: (-scores[cid], cid))
