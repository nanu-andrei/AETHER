"""Local cross-encoder reranking with offline CPU-safe deterministic cross-term fallback."""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from typing import Any, Protocol, TypeVar

logger = logging.getLogger(__name__)
_TOKEN_RE = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?")
_UNIT_NUM_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:ghz|mhz|db|ms|%|f1|auc|rmse)\b", re.IGNORECASE)
_STOPWORDS: frozenset[str] = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "how",
        "in", "is", "it", "of", "on", "or", "that", "the", "this", "to", "via",
        "was", "were", "what", "when", "where", "which", "with",
    }
)


class RerankCandidate(Protocol):
    @property
    def chunk_id(self) -> str: ...
    @property
    def text(self) -> str: ...
    @property
    def section_path(self) -> tuple[str, ...]: ...


_CandT = TypeVar("_CandT", bound=RerankCandidate)


class TextReranker(Protocol):
    model_revision: str

    def rank(
        self,
        query: str,
        candidates: Sequence[_CandT],
        *,
        top_k: int = 10,
    ) -> list[tuple[_CandT, float]]: ...


class LexicalCrossTermReranker:
    """Offline-capable cross-term + bigram + numeric/unit coverage reranker."""

    def __init__(self) -> None:
        self.model_revision = "lexical-cross-v1"

    @staticmethod
    def score_pair(query: str, text: str, section_path: tuple[str, ...]) -> float:
        raw_q = _TOKEN_RE.findall(query.casefold())
        q_tokens = [t for t in raw_q if t not in _STOPWORDS] or raw_q
        if not q_tokens:
            return 0.0
        q_unique = list(dict.fromkeys(q_tokens))
        doc_lower = text.casefold()
        doc_tokens = _TOKEN_RE.findall(doc_lower)
        doc_set = set(doc_tokens)

        matched = sum(1 for t in q_unique if t in doc_set)
        coverage = matched / len(q_unique)

        # Bigram proximity bonus
        q_bigrams = {f"{q_tokens[i]} {q_tokens[i + 1]}" for i in range(len(q_tokens) - 1)}
        doc_bigrams = {f"{doc_tokens[i]} {doc_tokens[i + 1]}" for i in range(len(doc_tokens) - 1)}
        bigram_overlap = (len(q_bigrams & doc_bigrams) / len(q_bigrams)) if q_bigrams else 0.0

        # Exact numeric/unit match boost
        q_nums = {m.lower().replace(" ", "") for m in _UNIT_NUM_RE.findall(query)}
        doc_nums = {m.lower().replace(" ", "") for m in _UNIT_NUM_RE.findall(text)}
        num_bonus = (0.35 * (len(q_nums & doc_nums) / len(q_nums))) if q_nums else 0.0

        # Section header overlap
        sec_text = " ".join(section_path).casefold()
        sec_tokens = set(_TOKEN_RE.findall(sec_text))
        sec_bonus = 0.15 * (sum(1 for t in q_unique if t in sec_tokens) / len(q_unique))

        # Exact phrase occurrence bonus
        phrase_bonus = 0.25 if len(q_unique) >= 2 and " ".join(q_tokens[:3]) in doc_lower else 0.0

        return float(round(coverage + 0.6 * bigram_overlap + num_bonus + sec_bonus + phrase_bonus, 6))

    def rank(
        self,
        query: str,
        candidates: Sequence[_CandT],
        *,
        top_k: int = 10,
    ) -> list[tuple[_CandT, float]]:
        if not candidates:
            return []
        scored = [
            (cand, self.score_pair(query, cand.text, cand.section_path))
            for cand in candidates
        ]
        scored.sort(key=lambda pair: (-pair[1], pair[0].chunk_id))
        return scored[:top_k]


class LocalCrossEncoderReranker:
    """Sentence-Transformers CrossEncoder loaded strictly from local cached weights."""

    def __init__(
        self,
        model_id: str = "BAAI/bge-reranker-v2-m3",
        *,
        revision: str | None = None,
        device: str = "cpu",
    ) -> None:
        from sentence_transformers import CrossEncoder

        kwargs: dict[str, Any] = {
            "device": device,
            "trust_remote_code": False,
            "max_length": 512,
            "local_files_only": True,
        }
        if revision is not None:
            kwargs["revision"] = revision
        self.model = CrossEncoder(model_id, **kwargs)
        self.model_revision = f"{model_id}@{revision or 'local'}"

    def rank(
        self,
        query: str,
        candidates: Sequence[_CandT],
        *,
        top_k: int = 10,
    ) -> list[tuple[_CandT, float]]:
        if not candidates:
            return []
        scores = self.model.predict([(query, c.text) for c in candidates], batch_size=4)
        ranked = sorted(
            zip(candidates, scores, strict=True),
            key=lambda pair: (-float(pair[1]), pair[0].chunk_id),
        )
        return [(cand, float(score)) for cand, score in ranked[:top_k]]


def resolve_reranker(
    *,
    device: str = "cpu",
    prefer_cross_encoder: bool = False,
    model_id: str = "BAAI/bge-reranker-v2-m3",
    revision: str | None = None,
) -> TextReranker:
    """Use cached CrossEncoder when explicitly requested and locally present; else deterministic CPU fallback."""
    if prefer_cross_encoder:
        try:
            return LocalCrossEncoderReranker(model_id=model_id, revision=revision, device=device)
        except Exception as exc:
            logger.warning("Local CrossEncoder weights unavailable (%s); falling back to LexicalCrossTermReranker.", exc)
    return LexicalCrossTermReranker()
