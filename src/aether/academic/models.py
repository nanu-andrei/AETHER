"""Strict domain models and provider protocols for academic discovery and acquisition."""

from __future__ import annotations

from typing import Any, Literal, Protocol, runtime_checkable

from pydantic import Field

from aether.domain.schemas import StrictRecord

RetractionStatus = Literal[
    "unknown",
    "verified_clean",
    "corrected",
    "expression_of_concern",
    "retracted",
]


class SearchTask(StrictRecord):
    query_text: str = Field(min_length=1, max_length=1000)
    provider_id: str
    cursor_or_offset: str | None = None
    limit: int = Field(default=10, ge=1, le=50)
    oa_only: bool = False
    year_min: int | None = None
    year_max: int | None = None


class CandidateLocation(StrictRecord):
    provider_id: str
    resolved_url: str
    url_type: Literal["pdf", "html", "doi", "local"]
    declared_license: str | None = None
    version_label: str | None = None
    access_status: str
    host: str


class PaperCandidate(StrictRecord):
    provider_id: str
    external_id: str | None = None
    normalized_doi: str | None = None
    normalized_title: str
    display_title: str
    year: int | None = None
    authors: tuple[str, ...] = ()
    venue: str | None = None
    publication_type: str | None = None
    abstract: str | None = None
    retraction_status: RetractionStatus = "unknown"
    source_url: str | None = None
    locations: tuple[CandidateLocation, ...] = ()
    version_type: str = "publishedVersion"
    score: float = 0.0
    metadata: dict[str, Any] = Field(default_factory=dict)


class ProviderPage(StrictRecord):
    provider_id: str
    items: tuple[PaperCandidate, ...] = ()
    next_cursor: str | None = None
    total_hits: int | None = None


class SelectedResolution(StrictRecord):
    input_ref: dict[str, Any]
    outcome: Literal["exact", "ambiguous", "unresolved"]
    matched_paper_id: str | None = None
    candidates: tuple[PaperCandidate, ...] = ()
    reason: str = ""


class DiscoveryReport(StrictRecord):
    project_id: str
    queries_executed: int = Field(ge=0)
    total_candidates: int = Field(ge=0)
    deduped_papers: int = Field(ge=0)
    selected_resolutions: tuple[SelectedResolution, ...] = ()
    warnings: tuple[str, ...] = ()


class ScreeningDecisionItem(StrictRecord):
    paper_id: str
    decision: Literal["included", "excluded", "ambiguous", "retracted_excluded", "retracted_pinned", "unresolved_selected"]
    retraction_status: RetractionStatus
    user_selected: bool
    reason: str


class ScreeningReport(StrictRecord):
    project_id: str
    included_count: int = Field(ge=0)
    excluded_count: int = Field(ge=0)
    retracted_excluded_count: int = Field(ge=0)
    retracted_pinned_count: int = Field(ge=0)
    ambiguous_count: int = Field(ge=0)
    items: tuple[ScreeningDecisionItem, ...] = ()


class AcquisitionManifest(StrictRecord):
    project_id: str
    acquired_source_ids: tuple[str, ...] = ()
    missing_selected_paper_ids: tuple[str, ...] = ()
    requires_waiver: bool = False
    warnings: tuple[str, ...] = ()


@runtime_checkable
class AcademicProvider(Protocol):
    provider_id: str

    def search(
        self,
        query: str,
        *,
        limit: int = 10,
        cursor: str | None = None,
    ) -> ProviderPage: ...

    def resolve_doi(self, doi: str) -> PaperCandidate | None: ...

    def get_references(self, external_id: str, *, limit: int = 10) -> tuple[PaperCandidate, ...]: ...

    def get_citing(self, external_id: str, *, limit: int = 10) -> tuple[PaperCandidate, ...]: ...
