"""Academic discovery, identity resolution, screening, and lawful SSRF-safe acquisition."""

from aether.academic.download import DownloadBroker, validate_public_url
from aether.academic.identity import (
    deduplicate_candidates,
    first_author_surname,
    match_selected_paper,
    normalize_doi,
    normalize_title,
    title_similarity,
)
from aether.academic.models import (
    AcademicProvider,
    AcquisitionManifest,
    CandidateLocation,
    DiscoveryReport,
    PaperCandidate,
    ProviderPage,
    RetractionStatus,
    ScreeningDecisionItem,
    ScreeningReport,
    SearchTask,
    SelectedResolution,
)

__all__ = [
    "AcademicProvider",
    "AcquisitionManifest",
    "CandidateLocation",
    "DiscoveryReport",
    "DownloadBroker",
    "PaperCandidate",
    "ProviderPage",
    "RetractionStatus",
    "ScreeningDecisionItem",
    "ScreeningReport",
    "SearchTask",
    "SelectedResolution",
    "deduplicate_candidates",
    "first_author_surname",
    "match_selected_paper",
    "normalize_doi",
    "normalize_title",
    "title_similarity",
    "validate_public_url",
]
