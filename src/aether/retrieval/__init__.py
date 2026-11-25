"""Hybrid retrieval, canonical chunking, lexical FTS5, Qdrant local dense vectors, and RRF."""

from aether.retrieval.chunker import ChunkRecord, chunk_parsed_document, verify_chunk_spans
from aether.retrieval.dense import DenseIndex, LocalHashEmbedder
from aether.retrieval.fusion import reciprocal_rank_fusion
from aether.retrieval.lexical import fts_expression, lexical_ids
from aether.retrieval.service import RetrievalHit, RetrievalResult, RetrievalService

__all__ = [
    "ChunkRecord",
    "DenseIndex",
    "LocalHashEmbedder",
    "RetrievalHit",
    "RetrievalResult",
    "RetrievalService",
    "chunk_parsed_document",
    "fts_expression",
    "lexical_ids",
    "reciprocal_rank_fusion",
    "verify_chunk_spans",
]
