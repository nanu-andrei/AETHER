"""Qdrant embedded local dense index with deterministic local hashing fallback and model adapter."""

from __future__ import annotations

import hashlib
import logging
import math
import re
from pathlib import Path
from typing import Any, Protocol

import numpy as np
from qdrant_client import QdrantClient, models

from aether.domain.errors import StorageError
from aether.retrieval.chunker import ChunkRecord

logger = logging.getLogger(__name__)
_WORD_RE = re.compile(r"[a-z0-9]+")


class TextEmbedder(Protocol):
    model_revision: str
    dimension: int

    def encode(self, texts: list[str]) -> list[list[float]]: ...


class BgeM3Embedder:
    """Local SentenceTransformer wrapper for pinned BAAI/bge-m3 weights (local_files_only=True)."""

    def __init__(
        self,
        model_id: str = "BAAI/bge-m3",
        *,
        revision: str | None = None,
        device: str = "cpu",
        batch_size: int = 8,
    ) -> None:
        from sentence_transformers import SentenceTransformer

        kwargs: dict[str, Any] = {
            "device": device,
            "trust_remote_code": False,
            "local_files_only": True,
        }
        if revision is not None:
            kwargs["revision"] = revision
        self.model = SentenceTransformer(model_id, **kwargs)
        dim = self.model.get_sentence_embedding_dimension()
        if dim is None or int(dim) <= 0:
            raise StorageError("Invalid SentenceTransformer embedding dimension", code="invalid_embedding")
        self.dimension = int(dim)
        self.model_revision = f"{model_id}@{revision or 'local'}"
        self.batch_size = batch_size

    def encode(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        arr = self.model.encode(texts, batch_size=self.batch_size, normalize_embeddings=True)
        return [[float(x) for x in row] for row in arr.tolist()]


def resolve_embedder(
    *,
    device: str = "cpu",
    batch_size: int = 8,
    prefer_bge_m3: bool = False,
    model_id: str = "BAAI/bge-m3",
    revision: str | None = None,
) -> TextEmbedder:
    """Select local BGE-M3 weights when explicitly enabled and cached; else deterministic LocalHashEmbedder."""
    if prefer_bge_m3:
        try:
            return BgeM3Embedder(
                model_id=model_id,
                revision=revision,
                device=device,
                batch_size=batch_size,
            )
        except Exception as exc:
            logger.warning("Local BGE-M3 weights unavailable (%s); falling back to LocalHashEmbedder.", exc)
    return LocalHashEmbedder()


class LocalHashEmbedder:
    """Zero-network deterministic 384-d L2-normalized character-trigram + word projection embedder."""

    def __init__(self, dimension: int = 384) -> None:
        self.dimension = dimension
        self.model_revision = f"local-hash-v1-dim{dimension}"

    def _embed_one(self, text: str) -> list[float]:
        vec = np.zeros(self.dimension, dtype=np.float64)
        tokens = _WORD_RE.findall(text.casefold())
        for tok in tokens:
            h = int.from_bytes(hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest(), "little")
            idx = h % self.dimension
            sign = 1.0 if ((h >> 16) & 1) == 0 else -1.0
            vec[idx] += sign * 2.0
            if len(tok) >= 3:
                for i in range(len(tok) - 2):
                    tri = tok[i : i + 3]
                    th = int.from_bytes(hashlib.blake2b(tri.encode("utf-8"), digest_size=8).digest(), "little")
                    vec[th % self.dimension] += 1.0 if ((th >> 12) & 1) == 0 else -1.0
        norm = float(np.linalg.norm(vec))
        if norm > 0.0:
            vec /= norm
        else:
            vec[0] = 1.0
        return [float(x) for x in vec.tolist()]

    def encode(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]


class DenseIndex:
    """Single-owner embedded Qdrant collection manager scoped strictly inside a project workspace."""

    def __init__(self, path: Path, embedder: TextEmbedder | None = None) -> None:
        path.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.embedder: TextEmbedder = embedder or LocalHashEmbedder()
        self.dimension = self.embedder.dimension
        self.client = QdrantClient(path=str(path))

    def ensure_collection(self, collection: str) -> None:
        if self.client.collection_exists(collection):
            info = self.client.get_collection(collection)
            vectors_cfg = info.config.params.vectors
            existing_dim = getattr(vectors_cfg, "size", None)
            if existing_dim is not None and int(existing_dim) != self.dimension:
                raise StorageError(
                    f"Qdrant collection '{collection}' dimension {existing_dim} != {self.dimension}",
                    code="vector_dimension_mismatch",
                )
            return
        self.client.create_collection(
            collection_name=collection,
            vectors_config=models.VectorParams(
                size=self.dimension,
                distance=models.Distance.COSINE,
            ),
        )

    def upsert_chunks(self, collection: str, chunks: list[ChunkRecord]) -> int:
        if not chunks:
            return 0
        self.ensure_collection(collection)
        vectors = self.embedder.encode([c.embedding_text for c in chunks])
        points: list[models.PointStruct] = []
        for chunk, vec in zip(chunks, vectors, strict=True):
            if len(vec) != self.dimension or not all(math.isfinite(x) for x in vec):
                raise StorageError("Non-finite or wrong-dimension embedding produced", code="invalid_embedding")
            payload: dict[str, object] = {
                "source_id": chunk.source_id,
                "source_type": chunk.source_type,
                "source_hash": chunk.source_hash,
                "generation": chunk.generation,
                "eligible": chunk.eligible_for_evidence,
            }
            if chunk.paper_id is not None:
                payload["paper_id"] = chunk.paper_id
            points.append(models.PointStruct(id=chunk.chunk_id, vector=vec, payload=payload))
        self.client.upsert(collection_name=collection, wait=True, points=points)
        return len(points)

    def search(
        self,
        collection: str,
        *,
        query: str,
        generation: str,
        source_type: str,
        limit: int = 30,
        paper_id: str | None = None,
        include_suspect: bool = False,
    ) -> list[str]:
        if not self.client.collection_exists(collection):
            return []
        vec = self.embedder.encode([query])[0]
        conditions: list[models.Condition] = [
            models.FieldCondition(key="generation", match=models.MatchValue(value=generation)),
            models.FieldCondition(key="source_type", match=models.MatchValue(value=source_type)),
        ]
        if not include_suspect:
            conditions.append(
                models.FieldCondition(key="eligible", match=models.MatchValue(value=True))
            )
        if paper_id is not None:
            conditions.append(
                models.FieldCondition(key="paper_id", match=models.MatchValue(value=paper_id))
            )
        hits = self.client.query_points(
            collection_name=collection,
            query=vec,
            query_filter=models.Filter(must=conditions),
            limit=limit,
            with_payload=False,
            with_vectors=False,
        ).points
        return [str(hit.id) for hit in hits]

    def close(self) -> None:
        self.client.close()
