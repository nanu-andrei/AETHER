"""Application service for isolated hybrid retrieval, staged index rebuild, context, and benchmarks."""

from __future__ import annotations

from pathlib import Path

from aether.config.settings import Settings
from aether.domain.schemas import (
    ChunkContextResponse,
    CollectionStatusSummary,
    IndexRebuildResponse,
    RetrievalHitSummary,
    RetrievalSearchResponse,
    RetrievalStatusResponse,
)
from aether.retrieval.benchmark import (
    BenchmarkReport,
    evaluate_retrieval_benchmark,
    load_gold_questions,
)
from aether.retrieval.dense import resolve_embedder
from aether.retrieval.reranker import resolve_reranker
from aether.retrieval.service import (
    LITERATURE_COLLECTION,
    ORIGINAL_COLLECTION,
    RetrievalHit,
    RetrievalMode,
    RetrievalService,
)
from aether.storage.repositories import CatalogRepository, ProjectRepository


def _to_hit_summary(hit: RetrievalHit) -> RetrievalHitSummary:
    return RetrievalHitSummary(
        chunk_id=hit.chunk_id,
        source_id=hit.source_id,
        source_hash=hit.source_hash,
        paper_id=hit.paper_id,
        block_id=hit.block_id,
        block_start=hit.block_start,
        block_end=hit.block_end,
        page_index=hit.page_index,
        printed_page=hit.printed_page,
        section_path=hit.section_path,
        bbox=hit.bbox,
        coordinate_system=hit.coordinate_system,
        text=hit.text,
        dense_rank=hit.dense_rank,
        lexical_rank=hit.lexical_rank,
        rrf_rank=hit.rrf_rank,
        rerank_rank=hit.rerank_rank,
        rerank_score=hit.rerank_score,
        eligible_for_evidence=hit.eligible_for_evidence,
        element_kind=hit.element_kind,
    )


class RetrievalAppService:
    """Project-isolated retrieval service used identically across FastAPI and CLI."""

    def __init__(self, settings: Settings, *, repo_root: Path | None = None) -> None:
        self.settings = settings
        self.repo_root = (repo_root or Path.cwd()).resolve()
        self.data_root = settings.resolved_data_root(self.repo_root)
        self.catalog = CatalogRepository(self.data_root / "catalog.sqlite")

    def _retrieval_for_project(self, project_id_or_slug: str) -> tuple[str, RetrievalService]:
        row = self.catalog.get_project(project_id_or_slug)
        project_id = str(row["project_id"])
        project_root = Path(str(row["root"]))
        repo = ProjectRepository(project_root / "database" / "research.sqlite", project_id=project_id)
        repo.ensure_ready()
        embedder = resolve_embedder(
            device=self.settings.local_device,
            batch_size=self.settings.embedding_batch_size,
            prefer_bge_m3=False,
        )
        reranker = resolve_reranker(
            device=self.settings.local_device,
            prefer_cross_encoder=False,
        )
        svc = RetrievalService(
            project_root=project_root,
            research_db_path=repo.db_path,
            embedder=embedder,
            reranker=reranker,
        )
        return project_id, svc

    def get_status(self, project_id_or_slug: str) -> RetrievalStatusResponse:
        project_id, svc = self._retrieval_for_project(project_id_or_slug)
        cols = [CollectionStatusSummary(**entry) for entry in svc.get_collection_status()]
        return RetrievalStatusResponse(project_id=project_id, collections=tuple(cols))

    def search(
        self,
        project_id_or_slug: str,
        *,
        query: str,
        lane: str = "literature",
        mode: RetrievalMode = "hybrid_rerank",
        top_k: int = 10,
        paper_id: str | None = None,
        max_per_paper: int | None = 3,
        include_suspect: bool = False,
    ) -> RetrievalSearchResponse:
        project_id, svc = self._retrieval_for_project(project_id_or_slug)
        if lane == "original_work":
            collection_name = ORIGINAL_COLLECTION
            source_type = "original_work"
        else:
            collection_name = LITERATURE_COLLECTION
            source_type = "literature"
        res = svc.search(
            query=query,
            source_type=source_type,
            collection_name=collection_name,
            top_k=top_k,
            paper_id=paper_id,
            mode=mode,
            max_per_paper=max_per_paper,
            include_suspect=include_suspect,
        )
        return RetrievalSearchResponse(
            project_id=project_id,
            query=res.query,
            generation_id=res.generation_id,
            collection_name=res.collection_name,
            source_type=res.source_type,
            mode=res.mode,
            insufficient_evidence=res.insufficient_evidence,
            latency_ms=res.latency_ms,
            warnings=res.warnings,
            trace=res.trace,
            hits=tuple(_to_hit_summary(h) for h in res.hits),
        )

    def rebuild_index(
        self,
        project_id_or_slug: str,
        *,
        lane: str = "literature",
        use_docling: bool = False,
    ) -> IndexRebuildResponse:
        project_id, svc = self._retrieval_for_project(project_id_or_slug)
        col = ORIGINAL_COLLECTION if lane == "original_work" else LITERATURE_COLLECTION
        summary = svc.rebuild_collection_index(collection_name=col, use_docling=use_docling)
        return IndexRebuildResponse(
            project_id=project_id,
            collection_name=summary.collection_name,
            generation_id=summary.generation_id,
            source_count=summary.source_count,
            chunk_count=summary.chunk_count,
            suspect_source_ids=summary.suspect_source_ids,
            warnings=summary.warnings,
        )

    def get_chunk_context(
        self,
        project_id_or_slug: str,
        chunk_id: str,
        *,
        window: int = 1,
    ) -> ChunkContextResponse:
        project_id, svc = self._retrieval_for_project(project_id_or_slug)
        items = svc.retrieve_context(chunk_id, window=window)
        return ChunkContextResponse(
            project_id=project_id,
            chunk_id=chunk_id,
            items=tuple(_to_hit_summary(h) for h in items),
        )

    def run_benchmark(self, project_id_or_slug: str, *, gold_path: Path) -> BenchmarkReport:
        _pid, svc = self._retrieval_for_project(project_id_or_slug)
        questions = load_gold_questions(gold_path)
        return evaluate_retrieval_benchmark(svc, questions, gold_path=str(gold_path))
