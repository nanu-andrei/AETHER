"""Exact substring provenance validation mapping evidence candidates back to canonical blocks."""

from __future__ import annotations

from typing import Literal

from aether.domain.errors import ValidationError
from aether.domain.ids import new_uuid
from aether.domain.schemas import EvidenceCandidate, EvidenceRecord, Locator
from aether.parsing.pipeline import ParsedBlock
from aether.retrieval.chunker import ChunkRecord


def validate_span(
    *,
    candidate: EvidenceCandidate,
    chunk: ChunkRecord,
    block: ParsedBlock,
) -> EvidenceRecord:
    """Validate that an EvidenceCandidate maps byte-exact onto its source Chunk and ParsedBlock."""
    if chunk.chunk_id != candidate.chunk_id:
        raise ValidationError("Evidence candidate chunk_id mismatch", code="chunk_mismatch")
    if chunk.source_id != block.source_id or chunk.source_hash != block.source_hash:
        raise ValidationError("Stale or mismatched source version", code="source_version_mismatch")
    if not chunk.eligible_for_evidence:
        raise ValidationError(
            "Source chunk requires human review before use as evidence",
            code="ineligible_source_chunk",
        )
    if not (0 <= candidate.start < candidate.end <= len(chunk.text)):
        raise ValidationError("Invalid half-open span inside chunk text", code="invalid_evidence_span")

    exact_text = chunk.text[candidate.start : candidate.end]
    block_start = chunk.block_start + candidate.start
    block_end = chunk.block_start + candidate.end
    if not (0 <= block_start < block_end <= len(block.text)):
        raise ValidationError("Mapped block span out of range", code="invalid_block_span")
    if block.text[block_start:block_end] != exact_text:
        raise ValidationError("Chunk-to-source block text mismatch", code="span_mapping_mismatch")

    coord_sys: Literal["pdf-top-left", "docling-bottom-left"] | None = (
        "pdf-top-left" if chunk.coordinate_system == "pdf-top-left" else "docling-bottom-left"
    )
    locator = Locator(
        source_id=chunk.source_id,
        source_hash=chunk.source_hash,
        page_index=block.page_index,
        printed_page=block.printed_page,
        section_path=block.section_path,
        bbox=block.bbox,
        coordinate_system=coord_sys,
        block_id=block.block_id,
        start=block_start,
        end=block_end,
    )
    return EvidenceRecord(
        evidence_id=new_uuid(),
        chunk_id=chunk.chunk_id,
        locator=locator,
        exact_text=exact_text,
        relation=candidate.relation,
        status="span_verified",
    )
