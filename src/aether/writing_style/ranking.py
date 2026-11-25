"""Versioned ICORE conference ranking provenance & strict full-research-track verification (Ch. 36.1/36.3)."""

from __future__ import annotations

import json
import re
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from aether.domain.errors import NotFoundError
from aether.domain.ids import sha256_bytes
from aether.domain.schemas import StrictRecord

_WORKSHOP_OR_SHORT_RE = re.compile(
    r"\b(?:workshop|poster|demo|extended\s+abstract|short\s+paper|keynote|tutorial|companion|symposium\s+abstract|doctoral)\b",
    re.IGNORECASE,
)


class Rank(StrEnum):
    A_STAR = "A*"
    A = "A"
    B = "B"
    OTHER = "OTHER"
    UNKNOWN = "UNKNOWN"


class VenueEntry(StrictRecord):
    canonical_venue_id: str
    acronym: str
    title: str
    rank: Rank
    record_url: str


class RankingSnapshot(StrictRecord):
    snapshot_id: str
    ranking_system: str
    checked_at: str
    source_url: str
    snapshot_sha256: str
    venues: tuple[VenueEntry, ...]


class ExemplarRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    paper_id: str
    canonical_venue_id: str
    doi: str | None = None
    publication_year: int
    ranking_snapshot_id: str
    rank: Rank
    full_research_track_verified: bool
    publication_verified: bool
    retracted: bool
    rights_reviewed: bool
    local_processing_allowed: bool
    external_processing_allowed: bool
    fulltext_verified: bool
    source_sha256: str | None = None


def eligible_for_profile(r: ExemplarRecord, expected_snapshot: str) -> bool:
    """Canonical Python predicate checking rank, main-track identity, rights, and verified full text."""
    return (
        r.ranking_snapshot_id == expected_snapshot
        and r.rank in {Rank.A_STAR, Rank.A, Rank.B}
        and r.full_research_track_verified
        and r.publication_verified
        and not r.retracted
        and r.rights_reviewed
        and r.local_processing_allowed
        and r.fulltext_verified
        and bool(r.source_sha256)
    )


def load_ranking_snapshot(repo_root: Path, snapshot_id: str = "ICORE2026") -> RankingSnapshot:
    fname = f"{snapshot_id.lower()}_snapshot.json"
    candidates = (
        repo_root / "config" / fname,
        Path(__file__).resolve().parents[3] / "config" / fname,
    )
    snap_path = next((p for p in candidates if p.is_file()), candidates[0])
    if not snap_path.is_file():
        raise NotFoundError(f"Ranking snapshot '{snapshot_id}' not found at {snap_path}", code="ranking_snapshot_missing")
    raw_bytes = snap_path.read_bytes()
    data = json.loads(raw_bytes.decode("utf-8"))
    venues = tuple(VenueEntry(**v) for v in data.get("venues", []))
    return RankingSnapshot(
        snapshot_id=str(data["snapshot_id"]),
        ranking_system=str(data["ranking_system"]),
        checked_at=str(data["checked_at"]),
        source_url=str(data["source_url"]),
        snapshot_sha256=sha256_bytes(raw_bytes),
        venues=venues,
    )


def verify_venue_rank(
    snapshot: RankingSnapshot,
    *,
    venue_name: str,
    canonical_venue_id: str | None = None,
    track_label: str = "main_track",
    publication_type: str = "full_research",
) -> tuple[VenueEntry | None, Rank, bool, str]:
    """Conservatively match venue & publication track; reject workshops/posters/ambiguous venues."""
    if publication_type != "full_research" or _WORKSHOP_OR_SHORT_RE.search(venue_name) or _WORKSHOP_OR_SHORT_RE.search(track_label):
        return None, Rank.UNKNOWN, False, "Excluded: non-main-track, workshop, poster, demo, or short paper."

    norm_q = " ".join(re.findall(r"[a-z0-9]+", venue_name.lower()))
    matches: list[VenueEntry] = []
    for entry in snapshot.venues:
        if canonical_venue_id and entry.canonical_venue_id == canonical_venue_id:
            matches = [entry]
            break
        acr = entry.acronym.lower()
        title_norm = " ".join(re.findall(r"[a-z0-9]+", entry.title.lower()))
        if acr and (acr == norm_q or acr in norm_q.split()) or (title_norm and title_norm == norm_q):
            matches.append(entry)

    if len(matches) != 1:
        reason = "Ambiguous venue match" if len(matches) > 1 else f"Venue '{venue_name}' absent from {snapshot.snapshot_id}"
        return None, Rank.UNKNOWN, False, reason

    chosen = matches[0]
    if chosen.rank not in {Rank.A_STAR, Rank.A, Rank.B}:
        return chosen, chosen.rank, True, f"Rank '{chosen.rank.value}' below required B/A/A* floor."
    return chosen, chosen.rank, True, f"Verified {chosen.acronym} ({chosen.rank.value}) in {snapshot.snapshot_id}."
