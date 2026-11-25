"""DOI canonicalization, conservative title/author/year matching, and paper deduplication."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from difflib import SequenceMatcher
from urllib.parse import unquote, urlsplit

from aether.academic.models import CandidateLocation, PaperCandidate, SelectedResolution
from aether.config.project_config import SelectedPaperInput

_DOI_PREFIX_RE = re.compile(
    r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)",
    re.IGNORECASE,
)
_DOI_CORE_RE = re.compile(r"^10\.\d{4,9}/[^\s]+$")
_LATEX_CMD_RE = re.compile(r"\\[a-zA-Z]+\{([^}]*)\}")
_NON_ALNUM_RE = re.compile(r"[^\w\s]+", re.UNICODE)
_WHITESPACE_RE = re.compile(r"\s+")
_ARXIV_ID_RE = re.compile(r"(?:arxiv\.org/(?:abs|pdf)/|arXiv:)(\d{4}\.\d{4,5}(?:v\d+)?)", re.IGNORECASE)
_STOPWORDS: frozenset[str] = frozenset({"a", "an", "the", "of", "and", "or", "in", "on", "for", "with", "to", "via"})


def normalize_doi(raw: str | None) -> str | None:
    """Canonicalize DOI strings cleanly; return None for absent/invalid values."""
    if not raw:
        return None
    cleaned = unquote(raw.strip())
    cleaned = _DOI_PREFIX_RE.sub("", cleaned).strip()
    cleaned = cleaned.rstrip(".,;)>]}")
    cleaned = cleaned.lower()
    if not cleaned or not _DOI_CORE_RE.fullmatch(cleaned):
        return None
    return cleaned


def extract_arxiv_id(raw: str | None) -> str | None:
    if not raw:
        return None
    match = _ARXIV_ID_RE.search(raw.strip())
    if not match:
        return None
    return re.sub(r"v\d+$", "", match.group(1).lower())


def normalize_title(raw: str | None) -> str:
    """Unicode-normalized, punctuation-stripped lowercase title string."""
    if not raw:
        return ""
    text = unicodedata.normalize("NFKC", raw).strip()
    text = _LATEX_CMD_RE.sub(r"\1", text)
    text = text.lower()
    text = _NON_ALNUM_RE.sub(" ", text)
    return _WHITESPACE_RE.sub(" ", text).strip()


def title_similarity(title_a: str, title_b: str) -> float:
    """Conservative hybrid sequence + token-set similarity in [0.0, 1.0]."""
    na = normalize_title(title_a)
    nb = normalize_title(title_b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    seq_ratio = SequenceMatcher(None, na, nb).ratio()
    toks_a = {t for t in na.split() if t not in _STOPWORDS}
    toks_b = {t for t in nb.split() if t not in _STOPWORDS}
    if not toks_a or not toks_b:
        return seq_ratio
    jaccard = len(toks_a & toks_b) / len(toks_a | toks_b)
    return min(seq_ratio, 0.5 * seq_ratio + 0.5 * jaccard) if seq_ratio < 0.94 else 0.5 * seq_ratio + 0.5 * jaccard


def first_author_surname(authors: Sequence[str]) -> str | None:
    if not authors:
        return None
    first = unicodedata.normalize("NFKC", authors[0]).strip().lower()
    if not first:
        return None
    if "," in first:
        surname = first.split(",", 1)[0].strip()
    else:
        parts = [p for p in _NON_ALNUM_RE.sub(" ", first).split() if p]
        surname = parts[-1] if parts else ""
    return surname or None


def _retraction_severity(status: str) -> int:
    return {
        "unknown": 0,
        "verified_clean": 1,
        "corrected": 2,
        "expression_of_concern": 3,
        "retracted": 4,
    }.get(status, 0)


def deduplicate_candidates(candidates: Sequence[PaperCandidate]) -> list[PaperCandidate]:
    """Deterministically merge duplicate candidates by canonical DOI or (normalized_title, year)."""
    merged_by_key: dict[str, PaperCandidate] = {}
    title_only_to_key: dict[str, str] = {}

    for cand in candidates:
        doi = normalize_doi(cand.normalized_doi)
        norm_title = cand.normalized_title or normalize_title(cand.display_title)
        if not norm_title and doi is None:
            continue

        if doi is not None:
            key = f"doi:{doi}"
        elif cand.year is not None:
            key = f"ty:{norm_title}:{cand.year}"
            if key not in merged_by_key and norm_title in title_only_to_key:
                key = title_only_to_key[norm_title]
        else:
            key = title_only_to_key.get(norm_title) or f"t:{norm_title}"

        # Also bridge an un-DOI'd matching (title, year) record if present
        if key not in merged_by_key and doi is not None:
            ty_key = f"ty:{norm_title}:{cand.year}" if cand.year is not None else None
            if ty_key and ty_key in merged_by_key:
                prev = merged_by_key.pop(ty_key)
                merged_by_key[key] = prev

        existing = merged_by_key.get(key)
        if existing is None:
            cleaned = cand.model_copy(
                update={
                    "normalized_doi": doi,
                    "normalized_title": norm_title,
                }
            )
            merged_by_key[key] = cleaned
            if cand.year is None and norm_title not in title_only_to_key:
                title_only_to_key[norm_title] = key
            continue

        seen_locs: dict[tuple[str, str], CandidateLocation] = {
            (loc.provider_id, loc.resolved_url): loc for loc in existing.locations
        }
        for loc in cand.locations:
            seen_locs[(loc.provider_id, loc.resolved_url)] = loc

        best_authors = cand.authors if len(cand.authors) > len(existing.authors) else existing.authors
        best_title = cand.display_title if len(cand.display_title) > len(existing.display_title) else existing.display_title
        best_abstract = existing.abstract or cand.abstract
        best_venue = existing.venue or cand.venue
        best_year = existing.year if existing.year is not None else cand.year
        best_retraction = (
            cand.retraction_status
            if _retraction_severity(cand.retraction_status) >= _retraction_severity(existing.retraction_status)
            else existing.retraction_status
        )
        merged_meta = dict(existing.metadata)
        for k, v in cand.metadata.items():
            merged_meta.setdefault(k, v)
        providers = sorted({*existing.metadata.get("providers", [existing.provider_id]), cand.provider_id})
        merged_meta["providers"] = providers

        merged_by_key[key] = existing.model_copy(
            update={
                "normalized_doi": existing.normalized_doi or doi,
                "display_title": best_title,
                "year": best_year,
                "authors": best_authors,
                "venue": best_venue,
                "publication_type": existing.publication_type or cand.publication_type,
                "abstract": best_abstract,
                "retraction_status": best_retraction,
                "source_url": existing.source_url or cand.source_url,
                "locations": tuple(seen_locs.values()),
                "score": max(existing.score, cand.score),
                "metadata": merged_meta,
            }
        )
    return list(merged_by_key.values())


def _url_matches_candidate(target_url: str, cand: PaperCandidate) -> bool:
    norm_target = target_url.strip().rstrip("/").lower()
    target_arxiv = extract_arxiv_id(norm_target)
    target_doi = normalize_doi(norm_target)
    if target_doi and cand.normalized_doi and target_doi == cand.normalized_doi:
        return True
    if target_arxiv:
        if cand.external_id and extract_arxiv_id(cand.external_id) == target_arxiv:
            return True
        if cand.source_url and extract_arxiv_id(cand.source_url) == target_arxiv:
            return True
    parsed_target = urlsplit(norm_target)
    for loc in cand.locations:
        loc_norm = loc.resolved_url.strip().rstrip("/").lower()
        if loc_norm == norm_target:
            return True
        if target_arxiv and extract_arxiv_id(loc_norm) == target_arxiv:
            return True
    if cand.source_url and cand.source_url.strip().rstrip("/").lower() == norm_target:
        return True
    _ = parsed_target
    return False


def match_selected_paper(
    selected: SelectedPaperInput,
    candidates: Sequence[PaperCandidate],
) -> SelectedResolution:
    """Resolve user-selected paper conservatively; surface ambiguity instead of guessing."""
    deduped = deduplicate_candidates(candidates)
    input_ref = selected.model_dump(exclude_none=True)

    target_doi = normalize_doi(selected.doi)
    if target_doi is not None:
        doi_matches = [c for c in deduped if c.normalized_doi == target_doi]
        if len(doi_matches) == 1:
            return SelectedResolution(
                input_ref=input_ref,
                outcome="exact",
                candidates=(doi_matches[0],),
                reason=f"Exact canonical DOI match ({target_doi}).",
            )
        if len(doi_matches) > 1:
            return SelectedResolution(
                input_ref=input_ref,
                outcome="ambiguous",
                candidates=tuple(doi_matches[:5]),
                reason=f"Multiple distinct records share DOI {target_doi}.",
            )

    if selected.url:
        url_matches = [c for c in deduped if _url_matches_candidate(selected.url, c)]
        if len(url_matches) == 1:
            return SelectedResolution(
                input_ref=input_ref,
                outcome="exact",
                candidates=(url_matches[0],),
                reason="Exact URL / arXiv / DOI identifier match.",
            )
        if len(url_matches) > 1:
            return SelectedResolution(
                input_ref=input_ref,
                outcome="ambiguous",
                candidates=tuple(url_matches[:5]),
                reason="Multiple candidate records match the selected URL.",
            )

    if selected.title:
        norm_target = normalize_title(selected.title)
        scored: list[tuple[float, PaperCandidate]] = []
        for cand in deduped:
            sim = title_similarity(norm_target, cand.display_title)
            if cand.normalized_title == norm_target:
                sim = 1.0
            if sim >= 0.94:
                scored.append((sim, cand))
        scored.sort(key=lambda pair: (-pair[0], -(pair[1].year or 0)))

        if not scored:
            # Surface low-confidence near misses as unresolved (never silent attach)
            return SelectedResolution(
                input_ref=input_ref,
                outcome="unresolved",
                candidates=(),
                reason="No candidate met conservative >= 0.94 title similarity threshold.",
            )

        exact_hits = [cand for sim, cand in scored if sim == 1.0]
        if len(exact_hits) == 1:
            return SelectedResolution(
                input_ref=input_ref,
                outcome="exact",
                candidates=(exact_hits[0],),
                reason="Exact normalized title match.",
            )
        if len(exact_hits) > 1:
            return SelectedResolution(
                input_ref=input_ref,
                outcome="ambiguous",
                candidates=tuple(exact_hits[:5]),
                reason="Multiple candidate works share identical normalized title; human selection required.",
            )
        if len(scored) == 1:
            return SelectedResolution(
                input_ref=input_ref,
                outcome="ambiguous",
                candidates=(scored[0][1],),
                reason=(
                    f"Fuzzy title match ({scored[0][0]:.2f} >= 0.94) without corroborating DOI/URL; "
                    "confirm exact edition before locking."
                ),
            )
        return SelectedResolution(
            input_ref=input_ref,
            outcome="ambiguous",
            candidates=tuple(c for _, c in scored[:5]),
            reason="Multiple candidates scored >= 0.94 similarity; human selection required.",
        )

    return SelectedResolution(
        input_ref=input_ref,
        outcome="unresolved",
        candidates=(),
        reason="No candidate matched DOI, URL, or title criteria.",
    )
