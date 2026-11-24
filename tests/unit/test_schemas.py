"""Tests for strict domain Pydantic contracts."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from aether.domain import (
    ClaimProposal,
    ClaimType,
    EvidenceRecord,
    Locator,
    ProblemDetails,
    StageResult,
)


def test_locator_rejects_invalid_span_and_bad_hash() -> None:
    valid_hash = "a" * 64
    loc = Locator(
        source_id="src-1",
        source_hash=valid_hash,
        page_index=0,
        block_id="blk-1",
        start=5,
        end=10,
    )
    assert loc.end - loc.start == 5

    with pytest.raises(ValidationError, match="Invalid half-open span"):
        Locator(source_id="src-1", source_hash=valid_hash, block_id="blk-1", start=10, end=10)

    with pytest.raises(ValidationError):
        Locator(source_id="src-1", source_hash="short", block_id="blk-1", start=0, end=2)


def test_strict_record_forbids_extra_and_mutation() -> None:
    ev = EvidenceRecord(
        evidence_id="ev-1",
        chunk_id="chk-1",
        locator=Locator(source_id="src-1", source_hash="b" * 64, block_id="b1", start=0, end=4),
        exact_text="test",
        relation="supports",
        status="span_verified",
    )
    with pytest.raises(ValidationError):
        ev.exact_text = "changed"  # type: ignore[misc]

    with pytest.raises(ValidationError):
        ClaimProposal(text="Claim", kind=ClaimType.ORIGINAL, extra_field=1)  # type: ignore[call-arg]

    sr = StageResult(stage_id="STG-01", status="succeeded")
    pd = ProblemDetails(title="Err", status=409, code="conflict", detail="dup", request_id="r1")
    assert sr.status == "succeeded"
    assert pd.status == 409
