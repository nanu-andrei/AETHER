"""Project-isolated hybrid retrieval service (Qdrant local dense + SQLite FTS5 + RRF + reranker)."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from aether.domain.errors import NotFoundError
from aether.domain.ids import new_uuid, sha256_json, utc_now_iso
from aether.parsing.pipeline import parse_pdf_source
from aether.retrieval.chunker import (
    CHUNKER_VERSION,
    ChunkRecord,
    chunk_original_text_source,
    chunk_parsed_document,
)
from aether.retrieval.dense import DenseIndex, LocalHashEmbedder, TextEmbedder
from aether.retrieval.fusion import reciprocal_rank_fusion
from aether.retrieval.lexical import lexical_ids
from aether.retrieval.reranker import LexicalCrossTermReranker, TextReranker
from aether.storage.blobs import verify_blob
from aether.storage.db import db_session
from aether.storage.paths import safe_resolve_under

LITERATURE_COLLECTION = "literature_chunks"
ORIGINAL_COLLECTION = "original_research"
RetrievalMode = Literal["dense_only", "lexical_only", "hybrid", "hybrid_rerank"]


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
    paper_id: str | None = None
    rerank_rank: int | None = None
    rerank_score: float | None = None
    element_kind: str = "prose"


@dataclass(frozen=True)
class RetrievalResult:
    query: str
    generation_id: str
    collection_name: str
    source_type: str
    hits: list[RetrievalHit]
    insufficient_evidence: bool
    mode: str = "hybrid_rerank"
    latency_ms: float = 0.0
    warnings: tuple[str, ...] = ()
    trace: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class IndexRebuildSummary:
    collection_name: str
    generation_id: str
    source_count: int
    chunk_count: int
    suspect_source_ids: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


class RetrievalService:
    """Single owner of project Qdrant + SQLite FTS5 chunk indexing and hybrid querying."""

    def __init__(
        self,
        *,
        project_root: Path,
        research_db_path: Path,
        embedder: TextEmbedder | None = None,
        reranker: TextReranker | None = None,
    ) -> None:
        self.project_root = project_root
        self.db_path = research_db_path
        self.vector_dir = project_root / "vector_store"
        self.embedder: TextEmbedder = embedder or LocalHashEmbedder()
        self.reranker: TextReranker = reranker or LexicalCrossTermReranker()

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

    def get_collection_status(self) -> list[dict[str, Any]]:
        """Summarize active generations and chunk counts per retrieval collection."""
        statuses: list[dict[str, Any]] = []
        with db_session(self.db_path) as conn:
            for col in (LITERATURE_COLLECTION, ORIGINAL_COLLECTION):
                row = conn.execute(
                    """
                    SELECT generation_id, model_revision, dimension, source_manifest_hash, state, created_at
                    FROM index_generations
                    WHERE collection_name = ? AND state = 'active'
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    (col,),
                ).fetchone()
                if row is None:
                    statuses.append(
                        {
                            "collection_name": col,
                            "active_generation_id": None,
                            "model_revision": self.embedder.model_revision,
                            "reranker_revision": self.reranker.model_revision,
                            "dimension": self.embedder.dimension,
                            "chunk_count": 0,
                            "eligible_chunk_count": 0,
                            "state": "unindexed",
                        }
                    )
                else:
                    gen_id = str(row["generation_id"])
                    cnt = conn.execute(
                        """
                        SELECT COUNT(*) AS total,
                               COALESCE(SUM(CASE WHEN json_extract(flags_json, '$.eligible_for_evidence') = 1 THEN 1 ELSE 0 END), 0) AS elig
                        FROM chunks WHERE generation = ?
                        """,
                        (gen_id,),
                    ).fetchone()
                    statuses.append(
                        {
                            "collection_name": col,
                            "active_generation_id": gen_id,
                            "model_revision": str(row["model_revision"]),
                            "reranker_revision": self.reranker.model_revision,
                            "dimension": int(row["dimension"]),
                            "chunk_count": int(cnt["total"]) if cnt else 0,
                            "eligible_chunk_count": int(cnt["elig"]) if cnt else 0,
                            "state": str(row["state"]),
                        }
                    )
        return statuses

    def rebuild_collection_index(
        self,
        *,
        collection_name: str = LITERATURE_COLLECTION,
        use_docling: bool = False,
        max_chars_per_chunk: int = 900,
    ) -> IndexRebuildSummary:
        """Deterministically re-parse registered project sources and promote a fresh staged index generation."""
        gen_id = new_uuid()
        all_chunks: list[ChunkRecord] = []
        source_hashes: list[str] = []
        suspect_ids: list[str] = []
        warnings: list[str] = []

        source_filter: tuple[str, ...]
        if collection_name == LITERATURE_COLLECTION:
            source_filter = ("literature", "pdf")
            target_source_type = "literature"
        else:
            source_filter = ("original_work", "code", "csv_summary")
            target_source_type = "original_work"

        placeholders = ",".join("?" for _ in source_filter)
        with db_session(self.db_path) as conn:
            src_rows = conn.execute(
                f"""
                SELECT s.source_id, s.paper_id, s.source_type, s.sha256, a.relative_path
                FROM sources s
                JOIN artifacts a ON a.artifact_id = s.artifact_id
                WHERE s.source_type IN ({placeholders})
                ORDER BY a.created_at ASC
                """,
                source_filter,
            ).fetchall()

        blob_root = safe_resolve_under(self.project_root, "sources/blobs")
        for row in src_rows:
            src_id = str(row["source_id"])
            src_hash = str(row["sha256"])
            rel = str(row["relative_path"]).replace("\\", "/")
            paper_id = str(row["paper_id"]) if row["paper_id"] is not None else None
            path = (
                verify_blob(blob_root, src_hash)
                if rel.startswith("sources/blobs/")
                else safe_resolve_under(self.project_root, rel)
            )
            source_hashes.append(src_hash)
            if collection_name == LITERATURE_COLLECTION:
                parsed = parse_pdf_source(
                    pdf_path=path,
                    source_id=src_id,
                    source_hash=src_hash,
                    use_docling=use_docling,
                )
                if parsed.overall_quality != "good":
                    suspect_ids.append(src_id)
                warnings.extend(parsed.warnings)
                all_chunks.extend(
                    chunk_parsed_document(
                        parsed,
                        source_type=target_source_type,
                        generation=gen_id,
                        paper_id=paper_id,
                        max_chars_per_chunk=max_chars_per_chunk,
                    )
                )
            else:
                text = path.read_text(encoding="utf-8", errors="replace")
                all_chunks.extend(
                    chunk_original_text_source(
                        source_id=src_id,
                        source_hash=src_hash,
                        relative_path=rel,
                        text=text,
                        generation=gen_id,
                        source_type=target_source_type,
                        max_chars_per_chunk=max_chars_per_chunk,
                    )
                )

        if not all_chunks:
            # Record empty validated generation cleanly only if sources existed, or return cleanly without corrupting active gen
            return IndexRebuildSummary(
                collection_name=collection_name,
                generation_id="",
                source_count=len(src_rows),
                chunk_count=0,
                suspect_source_ids=tuple(suspect_ids),
                warnings=tuple(dict.fromkeys(warnings)),
            )

        cfg_hash = sha256_json(
            {
                "chunker_version": CHUNKER_VERSION,
                "embedder": self.embedder.model_revision,
                "collection": collection_name,
                "use_docling": use_docling,
                "max_chars": max_chars_per_chunk,
            }
        )
        active_gen = self.index_chunks(
            chunks=all_chunks,
            collection_name=collection_name,
            config_hash=cfg_hash,
            source_manifest_hash=compute_source_manifest_hash(source_hashes),
        )
        return IndexRebuildSummary(
            collection_name=collection_name,
            generation_id=active_gen,
            source_count=len(src_rows),
            chunk_count=len(all_chunks),
            suspect_source_ids=tuple(suspect_ids),
            warnings=tuple(dict.fromkeys(warnings)),
        )

    @staticmethod
    def _row_to_hit(
        row: dict[str, Any],
        *,
        dense_rank: int | None,
        lexical_rank: int | None,
        rrf_rank: int,
    ) -> RetrievalHit:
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
        return RetrievalHit(
            chunk_id=str(row["chunk_id"]),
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
            dense_rank=dense_rank,
            lexical_rank=lexical_rank,
            rrf_rank=rrf_rank,
            eligible_for_evidence=bool(flags.get("eligible_for_evidence", True)),
            paper_id=str(row["paper_id"]) if row.get("paper_id") is not None else None,
            element_kind=str(flags.get("element_kind", "prose")),
        )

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
        mode: RetrievalMode = "hybrid_rerank",
        max_per_paper: int | None = 3,
        include_suspect: bool = False,
        min_rerank_score: float = 0.25,
    ) -> RetrievalResult:
        t0 = time.perf_counter()
        gen_id = self.active_generation(collection_name)
        if gen_id is None:
            return RetrievalResult(
                query=query,
                generation_id="",
                collection_name=collection_name,
                source_type=source_type,
                hits=[],
                insufficient_evidence=True,
                mode=mode,
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                warnings=("No active index generation for collection.",),
            )

        dense_ids: list[str] = []
        if mode in {"dense_only", "hybrid", "hybrid_rerank"}:
            dense = DenseIndex(self.vector_dir, embedder=self.embedder)
            try:
                dense_ids = dense.search(
                    collection_name,
                    query=query,
                    generation=gen_id,
                    source_type=source_type,
                    limit=dense_candidates,
                    paper_id=paper_id,
                    include_suspect=include_suspect,
                )
            finally:
                dense.close()

        lex_ids: list[str] = []
        with db_session(self.db_path) as conn:
            if mode in {"lexical_only", "hybrid", "hybrid_rerank"}:
                lex_ids = lexical_ids(
                    conn,
                    query=query,
                    generation=gen_id,
                    source_type=source_type,
                    limit=sparse_candidates,
                    paper_id=paper_id,
                    include_suspect=include_suspect,
                )

            if mode == "dense_only":
                candidate_pool = dense_ids[: max(top_k, 30)]
            elif mode == "lexical_only":
                candidate_pool = lex_ids[: max(top_k, 30)]
            else:
                candidate_pool = reciprocal_rank_fusion([dense_ids, lex_ids])[:30]

            if not candidate_pool:
                return RetrievalResult(
                    query=query,
                    generation_id=gen_id,
                    collection_name=collection_name,
                    source_type=source_type,
                    hits=[],
                    insufficient_evidence=True,
                    mode=mode,
                    latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                    trace={
                        "dense_count": len(dense_ids),
                        "lexical_count": len(lex_ids),
                        "embedder": self.embedder.model_revision,
                        "reranker": self.reranker.model_revision,
                    },
                )

            placeholders = ",".join("?" for _ in candidate_pool)
            rows = conn.execute(
                f"""
                SELECT c.chunk_id, c.source_id, c.source_hash, c.text, c.section_path,
                       c.page_index, c.locator_json, c.flags_json, s.paper_id
                FROM chunks c
                JOIN sources s ON s.source_id = c.source_id
                WHERE c.generation = ? AND c.chunk_id IN ({placeholders})
                """,
                [gen_id, *candidate_pool],
            ).fetchall()

        by_id: dict[str, dict[str, Any]] = {str(r["chunk_id"]): dict(r) for r in rows}
        dense_pos = {cid: idx + 1 for idx, cid in enumerate(dense_ids)}
        lex_pos = {cid: idx + 1 for idx, cid in enumerate(lex_ids)}

        pool_hits: list[RetrievalHit] = []
        for rrf_idx, cid in enumerate(candidate_pool, start=1):
            row = by_id.get(cid)
            if row is None:
                continue
            pool_hits.append(
                self._row_to_hit(
                    row,
                    dense_rank=dense_pos.get(cid),
                    lexical_rank=lex_pos.get(cid),
                    rrf_rank=rrf_idx,
                )
            )

        if mode == "hybrid_rerank" and pool_hits:
            reranked = self.reranker.rank(query, pool_hits, top_k=len(pool_hits))
            ordered_hits = [
                RetrievalHit(
                    chunk_id=h.chunk_id,
                    source_id=h.source_id,
                    source_hash=h.source_hash,
                    block_id=h.block_id,
                    block_start=h.block_start,
                    block_end=h.block_end,
                    page_index=h.page_index,
                    printed_page=h.printed_page,
                    section_path=h.section_path,
                    bbox=h.bbox,
                    coordinate_system=h.coordinate_system,
                    text=h.text,
                    dense_rank=h.dense_rank,
                    lexical_rank=h.lexical_rank,
                    rrf_rank=h.rrf_rank,
                    eligible_for_evidence=h.eligible_for_evidence,
                    paper_id=h.paper_id,
                    rerank_rank=rank_idx,
                    rerank_score=score,
                    element_kind=h.element_kind,
                )
                for rank_idx, (h, score) in enumerate(reranked, start=1)
            ]
        else:
            ordered_hits = pool_hits

        # Diversity-aware capping per paper unless exact paper_id filter requested
        final_hits: list[RetrievalHit] = []
        if paper_id is None and max_per_paper is not None and max_per_paper > 0:
            per_source_counts: dict[str, int] = {}
            for hit in ordered_hits:
                key = hit.paper_id or hit.source_id
                cnt = per_source_counts.get(key, 0)
                if cnt >= max_per_paper:
                    continue
                per_source_counts[key] = cnt + 1
                final_hits.append(hit)
                if len(final_hits) >= top_k:
                    break
        else:
            final_hits = ordered_hits[:top_k]

        top_score = final_hits[0].rerank_score if final_hits else None
        low_confidence = (
            mode == "hybrid_rerank"
            and top_score is not None
            and top_score < min_rerank_score
        )
        insufficient = len(final_hits) == 0 or low_confidence
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return RetrievalResult(
            query=query,
            generation_id=gen_id,
            collection_name=collection_name,
            source_type=source_type,
            hits=final_hits,
            insufficient_evidence=insufficient,
            mode=mode,
            latency_ms=latency_ms,
            trace={
                "dense_count": len(dense_ids),
                "lexical_count": len(lex_ids),
                "pool_count": len(pool_hits),
                "returned_count": len(final_hits),
                "embedder": self.embedder.model_revision,
                "reranker": self.reranker.model_revision,
                "top_rerank_score": top_score,
            },
        )

    def retrieve_context(self, chunk_id: str, *, window: int = 1) -> list[RetrievalHit]:
        """Expand same-source adjacent chunks around target chunk within the same active generation."""
        with db_session(self.db_path) as conn:
            target = conn.execute(
                """
                SELECT c.chunk_id, c.source_id, c.source_hash, c.text, c.section_path,
                       c.page_index, c.locator_json, c.flags_json, c.generation, s.paper_id
                FROM chunks c
                JOIN sources s ON s.source_id = c.source_id
                WHERE c.chunk_id = ?
                """,
                (chunk_id,),
            ).fetchone()
            if target is None:
                raise NotFoundError(f"Chunk '{chunk_id}' not found", code="chunk_not_found")
            gen_id = str(target["generation"])
            src_id = str(target["source_id"])
            siblings = conn.execute(
                """
                SELECT c.chunk_id, c.source_id, c.source_hash, c.text, c.section_path,
                       c.page_index, c.locator_json, c.flags_json, s.paper_id
                FROM chunks c
                JOIN sources s ON s.source_id = c.source_id
                WHERE c.generation = ? AND c.source_id = ?
                ORDER BY c.page_index ASC, c.rowid ASC
                """,
                (gen_id, src_id),
            ).fetchall()

        sib_list = [dict(r) for r in siblings]
        idx = next((i for i, r in enumerate(sib_list) if str(r["chunk_id"]) == chunk_id), 0)
        lo = max(0, idx - window)
        hi = min(len(sib_list), idx + window + 1)
        return [
            self._row_to_hit(r, dense_rank=None, lexical_rank=None, rrf_rank=pos + 1)
            for pos, r in enumerate(sib_list[lo:hi])
        ]


def compute_source_manifest_hash(source_hashes: list[str]) -> str:
    return sha256_json(sorted(source_hashes))
