"""Gold retrieval evaluation harness computing Recall@k, MRR@10, nDCG@10, and locator integrity."""

from __future__ import annotations

import json
import math
import statistics
from pathlib import Path

from aether.domain.schemas import StrictRecord
from aether.retrieval.service import (
    LITERATURE_COLLECTION,
    RetrievalHit,
    RetrievalMode,
    RetrievalService,
)


class GoldQuestion(StrictRecord):
    question_id: str
    category: str
    query: str
    source_type: str = "literature"
    collection_name: str = LITERATURE_COLLECTION
    answerable: bool = True
    expected_keywords: tuple[str, ...] = ()
    expected_source_ids: tuple[str, ...] = ()
    expected_page_indices: tuple[int, ...] = ()


class ModeBenchmarkMetrics(StrictRecord):
    mode: RetrievalMode
    answerable_questions: int
    unanswerable_questions: int
    recall_at_5: float
    recall_at_10: float
    mrr_at_10: float
    ndcg_at_10: float
    locator_integrity_rate: float
    negative_rejection_rate: float
    p50_ms: float
    p95_ms: float


class BenchmarkReport(StrictRecord):
    gold_path: str
    total_questions: int
    embedder_revision: str
    reranker_revision: str
    comparisons: tuple[ModeBenchmarkMetrics, ...]


def load_gold_questions(path: Path) -> list[GoldQuestion]:
    questions: list[GoldQuestion] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        questions.append(GoldQuestion.model_validate(json.loads(stripped)))
    return questions


def _hit_is_relevant(hit: RetrievalHit, q: GoldQuestion) -> bool:
    if q.expected_source_ids and hit.source_id not in q.expected_source_ids:
        return False
    if q.expected_page_indices and hit.page_index not in q.expected_page_indices:
        return False
    if q.expected_keywords:
        lower = hit.text.casefold()
        if not any(kw.casefold() in lower for kw in q.expected_keywords):
            return False
    return bool(q.expected_keywords or q.expected_source_ids or q.expected_page_indices)


def _hit_locator_valid(hit: RetrievalHit) -> bool:
    return bool(
        hit.source_id
        and len(hit.source_hash) == 64
        and hit.block_id
        and hit.page_index >= 0
        and 0 <= hit.block_start < hit.block_end
        and hit.eligible_for_evidence
    )


def evaluate_retrieval_benchmark(
    retrieval: RetrievalService,
    questions: list[GoldQuestion],
    *,
    gold_path: str = "tests/fixtures/retrieval/gold.jsonl",
    modes: tuple[RetrievalMode, ...] = ("dense_only", "lexical_only", "hybrid", "hybrid_rerank"),
    top_k: int = 10,
) -> BenchmarkReport:
    comparisons: list[ModeBenchmarkMetrics] = []

    for mode in modes:
        r5_scores: list[float] = []
        r10_scores: list[float] = []
        mrr_scores: list[float] = []
        ndcg_scores: list[float] = []
        neg_rejected = 0
        neg_total = 0
        valid_locators = 0
        total_locators = 0
        latencies: list[float] = []

        for q in questions:
            res = retrieval.search(
                query=q.query,
                source_type=q.source_type,
                collection_name=q.collection_name,
                top_k=top_k,
                mode=mode,
            )
            latencies.append(res.latency_ms)
            for hit in res.hits:
                total_locators += 1
                if _hit_locator_valid(hit):
                    valid_locators += 1

            if not q.answerable:
                neg_total += 1
                if res.insufficient_evidence or not any(_hit_is_relevant(h, q) for h in res.hits):
                    neg_rejected += 1
                continue

            rels = [1 if _hit_is_relevant(h, q) else 0 for h in res.hits[:top_k]]
            r5_scores.append(1.0 if any(rels[:5]) else 0.0)
            r10_scores.append(1.0 if any(rels[:10]) else 0.0)
            first_rel = next((idx + 1 for idx, val in enumerate(rels) if val == 1), None)
            mrr_scores.append((1.0 / first_rel) if first_rel is not None else 0.0)

            dcg = sum(val / math.log2(idx + 2) for idx, val in enumerate(rels))
            ideal_cnt = max(1, sum(rels))
            idcg = sum(1.0 / math.log2(i + 2) for i in range(ideal_cnt))
            ndcg_scores.append(dcg / idcg if idcg > 0 else 0.0)

        sorted_lat = sorted(latencies) if latencies else [0.0]
        p95_idx = min(len(sorted_lat) - 1, max(0, int(0.95 * (len(sorted_lat) - 1))))
        comparisons.append(
            ModeBenchmarkMetrics(
                mode=mode,
                answerable_questions=len(r10_scores),
                unanswerable_questions=neg_total,
                recall_at_5=round(sum(r5_scores) / max(1, len(r5_scores)), 4),
                recall_at_10=round(sum(r10_scores) / max(1, len(r10_scores)), 4),
                mrr_at_10=round(sum(mrr_scores) / max(1, len(mrr_scores)), 4),
                ndcg_at_10=round(sum(ndcg_scores) / max(1, len(ndcg_scores)), 4),
                locator_integrity_rate=round(valid_locators / max(1, total_locators), 4),
                negative_rejection_rate=round(neg_rejected / max(1, neg_total), 4) if neg_total else 1.0,
                p50_ms=round(statistics.median(sorted_lat), 2),
                p95_ms=round(sorted_lat[p95_idx], 2),
            )
        )

    return BenchmarkReport(
        gold_path=gold_path,
        total_questions=len(questions),
        embedder_revision=retrieval.embedder.model_revision,
        reranker_revision=retrieval.reranker.model_revision,
        comparisons=tuple(comparisons),
    )
