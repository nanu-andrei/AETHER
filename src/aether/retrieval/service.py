"""Project-isolated hybrid retrieval service (Qdrant local dense + SQLite FTS5 + RRF)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aether.domain.ids import new_uuid, sha256_json, utc_now_iso
from aether.retrieval.chunker import ChunkRecord
from aether.retrieval.dense import DenseIndex, LocalHashEmbedder, TextEmbedder
from aether.retrieval.fusion import reciprocal_rank_fusion
from aether.retrieval.lexical import lexical_ids
from aether.storage.db import db_session

LITERATURE_COLLECTION = "literature_chunks"
ORIGINAL_COLLECTION = "original_research"


@dataclass(frozen=True)
class RetrievalHit:
    chunk_id: str
    source_id: str
    source_hash: str
    block_id: str
    block_start: int
    block_end: int
    page_index: int
    printed_page: str | None
    section_path: tuple[str, ...]
    bbox: tuple[float, float, float, float] | None
    coordinate_system: str
    text: str
    dense_rank: int | None
    lexical_rank: int | None
    rrf_rank: int
    eligible_for_evidence: bool


@dataclass(frozen=True)
class RetrievalResult:
    query: str
    generation_id: str
    collection_name: str
    source_type: str
    hits: list[RetrievalHit]
    insufficient_evidence: bool


class RetrievalService:
    """Single owner of project Qdrant + SQLite FTS5 chunk indexing and hybrid querying."""

    def __init__(
        self,
        *,
        project_root: Path,
        research_db_path: Path,
        embedder: TextEmbedder | None = None,
    ) -> None:
        self.project_root = project_root
        self.db_path = research_db_path
        self.vector_dir = project_root / "vector_store"
        self.embedder: TextEmbedder = embedder or LocalHashEmbedder()

    def index_chunks(
        self,
        *,
        chunks: list[ChunkRecord],
        collection_name: str = LITERATURE_COLLECTION,
        config_hash: str,
        source_manifest_hash: str,
    ) -> str:
        """Create a generation ('building' -> 'validated' -> 'active'), index FTS5 + Qdrant, and promote atomically."""
        generation_id = chunks[0].generation if chunks else new_uuid()
        now = utc_now_iso()

        with db_session(self.db_path, immediate=True) as conn:
            conn.execute(
                """
                INSERT INTO index_generations(
                    generation_id, collection_name, model_revision, dimension,
                    config_hash, source_manifest_hash, state, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, 'building', ?)
                """,
                (
                    generation_id,
                    collection_name,
                    self.embedder.model_revision,
                    self.embedder.dimension,
                    config_hash,
                    source_manifest_hash,
                    now,
                ),
            )
            for chunk in chunks:
                locator_json = json.dumps(
                    {
                        "block_id": chunk.block_id,
                        "block_start": chunk.block_start,
                        "block_end": chunk.block_end,
                        "printed_page": chunk.printed_page,
                        "bbox": list(chunk.bbox) if chunk.bbox else None,
                        "coordinate_system": chunk.coordinate_system,
                    },
                    sort_keys=True,
                )
                flags_payload = {
                    **chunk.flags,
                    "eligible_for_evidence": chunk.eligible_for_evidence,
                }
                conn.execute(
                    """
                    INSERT INTO chunks(
                        chunk_id, source_id, source_hash, parent_id, text,
                        section_path, page_index, locator_json, flags_json, generation
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        chunk.chunk_id,
                        chunk.source_id,
                        chunk.source_hash,
                        chunk.parent_id,
                        chunk.text,
                        json.dumps(list(chunk.section_path)),
                        chunk.page_index,
                        locator_json,
                        json.dumps(flags_payload, sort_keys=True),
                        generation_id,
                    ),
                )
                conn.execute(
                    "INSERT INTO chunks_fts(chunk_id, text, section) VALUES (?, ?, ?)",
                    (chunk.chunk_id, chunk.text, " > ".join(chunk.section_path)),
                )

        dense = DenseIndex(self.vector_dir, embedder=self.embedder)
        try:
            upserted = dense.upsert_chunks(collection_name, chunks)
        except Exception:
            with db_session(self.db_path, immediate=True) as conn:
                conn.execute(
                    "UPDATE index_generations SET state = 'failed' WHERE generation_id = ?",
                    (generation_id,),
                )
            dense.close()
            raise
        dense.close()

        with db_session(self.db_path, immediate=True) as conn:
            count_row = conn.execute(
                "SELECT COUNT(*) AS n FROM chunks WHERE generation = ?",
                (generation_id,),
            ).fetchone()
            stored_count = int(count_row["n"]) if count_row is not None else 0
            if stored_count != len(chunks) or upserted != len(chunks):
                conn.execute(
                    "UPDATE index_generations SET state = 'failed' WHERE generation_id = ?",
                    (generation_id,),
                )
                raise RuntimeError("Index generation verification failed (count mismatch)")
            conn.execute(
                "UPDATE index_generations SET state = 'validated' WHERE generation_id = ?",
                (generation_id,),
            )
            conn.execute(
                "UPDATE index_generations SET state = 'retired' WHERE collection_name = ? AND state = 'active'",
                (collection_name,),
            )
            conn.execute(
                "UPDATE index_generations SET state = 'active' WHERE generation_id = ?",
                (generation_id,),
            )

        return generation_id

    def active_generation(self, collection_name: str = LITERATURE_COLLECTION) -> str | None:
        with db_session(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT generation_id FROM index_generations
                WHERE collection_name = ? AND state = 'active'
                ORDER BY created_at DESC LIMIT 1
                """,
                (collection_name,),
            ).fetchone()
        return str(row["generation_id"]) if row is not None else None

    def search(
        self,
        *,
        query: str,
        source_type: str = "literature",
        collection_name: str = LITERATURE_COLLECTION,
        top_k: int = 10,
        dense_candidates: int = 30,
        sparse_candidates: int = 30,
        paper_id: str | None = None,
    ) -> RetrievalResult:
        gen_id = self.active_generation(collection_name)
        if gen_id is None:
            return RetrievalResult(
                query=query,
                generation_id="",
                collection_name=collection_name,
                source_type=source_type,
                hits=[],
                insufficient_evidence=True,
            )

        dense = DenseIndex(self.vector_dir, embedder=self.embedder)
        try:
            dense_ids = dense.search(
                collection_name,
                query=query,
                generation=gen_id,
                source_type=source_type,
                limit=dense_candidates,
                paper_id=paper_id,
            )
        finally:
            dense.close()

        with db_session(self.db_path) as conn:
            lex_ids = lexical_ids(
                conn,
                query=query,
                generation=gen_id,
                source_type=source_type,
                limit=sparse_candidates,
                paper_id=paper_id,
            )
            fused = reciprocal_rank_fusion([dense_ids, lex_ids])[:top_k]
            if not fused:
                return RetrievalResult(
                    query=query,
                    generation_id=gen_id,
                    collection_name=collection_name,
                    source_type=source_type,
                    hits=[],
                    insufficient_evidence=True,
                )

            placeholders = ",".join("?" for _ in fused)
            rows = conn.execute(
                f"""
                SELECT chunk_id, source_id, source_hash, text, section_path,
                       page_index, locator_json, flags_json
                FROM chunks
                WHERE generation = ? AND chunk_id IN ({placeholders})
                """,
                [gen_id, *fused],
            ).fetchall()

        by_id: dict[str, dict[str, Any]] = {str(r["chunk_id"]): dict(r) for r in rows}
        dense_pos = {cid: idx + 1 for idx, cid in enumerate(dense_ids)}
        lex_pos = {cid: idx + 1 for idx, cid in enumerate(lex_ids)}

        hits: list[RetrievalHit] = []
        for rrf_idx, cid in enumerate(fused, start=1):
            row = by_id.get(cid)
            if row is None:
                continue
            loc = json.loads(str(row["locator_json"]))
            flags = json.loads(str(row["flags_json"]))
            bbox_raw = loc.get("bbox")
            bbox_tuple: tuple[float, float, float, float] | None = None
            if isinstance(bbox_raw, list) and len(bbox_raw) == 4:
                bbox_tuple = (
                    float(bbox_raw[0]),
                    float(bbox_raw[1]),
                    float(bbox_raw[2]),
                    float(bbox_raw[3]),
                )
            hits.append(
                RetrievalHit(
                    chunk_id=cid,
                    source_id=str(row["source_id"]),
                    source_hash=str(row["source_hash"]),
                    block_id=str(loc["block_id"]),
                    block_start=int(loc["block_start"]),
                    block_end=int(loc["block_end"]),
                    page_index=int(row["page_index"] or 0),
                    printed_page=str(loc["printed_page"]) if loc.get("printed_page") is not None else None,
                    section_path=tuple(json.loads(str(row["section_path"]))),
                    bbox=bbox_tuple,
                    coordinate_system=str(loc.get("coordinate_system", "pdf-top-left")),
                    text=str(row["text"]),
                    dense_rank=dense_pos.get(cid),
                    lexical_rank=lex_pos.get(cid),
                    rrf_rank=rrf_idx,
                    eligible_for_evidence=bool(flags.get("eligible_for_evidence", True)),
                )
            )
        return RetrievalResult(
            query=query,
            generation_id=gen_id,
            collection_name=collection_name,
            source_type=source_type,
            hits=hits,
            insufficient_evidence=len(hits) == 0,
        )


def compute_source_manifest_hash(source_hashes: list[str]) -> str:
    return sha256_json(sorted(source_hashes))
