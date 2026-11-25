"""Canonical source-anchored chunking with deterministic UUIDv5 IDs and span verification."""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from aether.domain.errors import ValidationError
from aether.parsing.pipeline import ParsedBlock, ParsedDocument

CHUNKER_VERSION = "aether-chunk-1.0"


class ChunkRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    chunk_id: str
    source_id: str
    source_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    source_type: str
    paper_id: str | None = None
    parent_id: str | None = None
    block_id: str
    block_start: int = Field(ge=0)
    block_end: int = Field(gt=0)
    text: str = Field(min_length=1)
    embedding_text: str = Field(min_length=1)
    section_path: tuple[str, ...] = ()
    page_index: int = Field(ge=0)
    printed_page: str | None = None
    bbox: tuple[float, float, float, float] | None = None
    coordinate_system: str = "pdf-top-left"
    eligible_for_evidence: bool = True
    abstract_only: bool = False
    generation: str
    flags: dict[str, Any] = Field(default_factory=dict)


def _deterministic_chunk_id(
    source_hash: str,
    block_id: str,
    start: int,
    end: int,
    *,
    generation: str = "",
) -> str:
    suffix = f":{generation}" if generation else ""
    return str(
        uuid.uuid5(
            uuid.NAMESPACE_URL,
            f"aether:chunk:{source_hash}:{CHUNKER_VERSION}:{block_id}:{start}:{end}{suffix}",
        )
    )


def chunk_parsed_document(
    parsed: ParsedDocument,
    *,
    source_type: str,
    generation: str,
    paper_id: str | None = None,
    max_chars_per_chunk: int = 900,
    overlap_chars: int = 120,
    abstract_only: bool = False,
) -> list[ChunkRecord]:
    """Split ParsedBlocks along sentence boundaries with bounded intra-block overlap and exact span checks."""
    chunks: list[ChunkRecord] = []
    safe_overlap = max(0, min(overlap_chars, max_chars_per_chunk // 3))
    for block in parsed.blocks:
        raw_text = block.text
        total_len = len(raw_text)
        if total_len == 0:
            continue
        eligible = block.page_quality == "good" and not abstract_only
        section_label = " > ".join(block.section_path) if block.section_path else "Document"

        cursor = 0
        while cursor < total_len:
            target_end = min(total_len, cursor + max_chars_per_chunk)
            if target_end < total_len:
                # Prefer clean sentence or whitespace boundary within lookback window.
                split_at = raw_text.rfind(". ", cursor, target_end)
                if split_at != -1 and split_at > cursor + 80:
                    target_end = split_at + 1
                else:
                    ws = raw_text.rfind(" ", cursor, target_end)
                    if ws > cursor + 40:
                        target_end = ws
            # Trim leading/trailing whitespace strictly via indices so block.text[start:end] == slice
            start = cursor
            while start < target_end and raw_text[start].isspace():
                start += 1
            end = target_end
            while end > start and raw_text[end - 1].isspace():
                end -= 1
            if end > start:
                slice_text = raw_text[start:end]
                chunks.append(
                    ChunkRecord(
                        chunk_id=_deterministic_chunk_id(
                            parsed.source_hash,
                            block.block_id,
                            start,
                            end,
                            generation=generation,
                        ),
                        source_id=parsed.source_id,
                        source_hash=parsed.source_hash,
                        source_type=source_type,
                        paper_id=paper_id,
                        parent_id=block.block_id,
                        block_id=block.block_id,
                        block_start=start,
                        block_end=end,
                        text=slice_text,
                        embedding_text=f"{section_label}: {slice_text}",
                        section_path=block.section_path,
                        page_index=block.page_index,
                        printed_page=block.printed_page,
                        bbox=block.bbox,
                        coordinate_system=block.coordinate_system,
                        eligible_for_evidence=eligible,
                        abstract_only=abstract_only,
                        generation=generation,
                        flags={
                            "page_quality": block.page_quality,
                            "parser_engine": block.parser_engine,
                            "element_kind": block.element_kind,
                            "abstract_only": abstract_only,
                            "chunker_version": CHUNKER_VERSION,
                        },
                    )
                )
            if target_end >= total_len:
                break
            next_cursor = max(cursor + 1, target_end - safe_overlap)
            # Snap next_cursor forward to a word boundary so spans stay aligned with tokens
            if next_cursor < total_len and next_cursor > cursor + 1:
                ws_next = raw_text.find(" ", next_cursor, target_end)
                if ws_next != -1 and ws_next + 1 < total_len:
                    next_cursor = ws_next + 1
            cursor = next_cursor

    verify_chunk_spans(chunks, parsed.blocks)
    return chunks


def chunk_original_text_source(
    *,
    source_id: str,
    source_hash: str,
    relative_path: str,
    text: str,
    generation: str,
    source_type: str = "original_work",
    max_chars_per_chunk: int = 900,
) -> list[ChunkRecord]:
    """Chunk original code/summary text by file & line range for the isolated original_research collection."""
    clean = text.strip()
    if not clean:
        return []
    block_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"aether:origblock:{source_hash}:{relative_path}"))
    chunks: list[ChunkRecord] = []
    cursor = 0
    total = len(clean)
    while cursor < total:
        end = min(total, cursor + max_chars_per_chunk)
        if end < total:
            nl = clean.rfind("\n", cursor, end)
            if nl > cursor + 80:
                end = nl + 1
        start = cursor
        while start < end and clean[start].isspace():
            start += 1
        trimmed_end = end
        while trimmed_end > start and clean[trimmed_end - 1].isspace():
            trimmed_end -= 1
        if trimmed_end > start:
            snippet = clean[start:trimmed_end]
            start_line = clean[:start].count("\n") + 1
            end_line = clean[:trimmed_end].count("\n") + 1
            chunks.append(
                ChunkRecord(
                    chunk_id=_deterministic_chunk_id(
                        source_hash,
                        block_id,
                        start,
                        trimmed_end,
                        generation=generation,
                    ),
                    source_id=source_id,
                    source_hash=source_hash,
                    source_type=source_type,
                    paper_id=None,
                    parent_id=block_id,
                    block_id=block_id,
                    block_start=start,
                    block_end=trimmed_end,
                    text=snippet,
                    embedding_text=f"{relative_path} (L{start_line}-L{end_line}): {snippet}",
                    section_path=(relative_path, f"L{start_line}-L{end_line}"),
                    page_index=0,
                    printed_page=f"L{start_line}",
                    bbox=None,
                    coordinate_system="pdf-top-left",
                    eligible_for_evidence=True,
                    abstract_only=False,
                    generation=generation,
                    flags={
                        "page_quality": "good",
                        "parser_engine": "text",
                        "element_kind": "original_code_or_summary",
                        "abstract_only": False,
                        "chunker_version": CHUNKER_VERSION,
                    },
                )
            )
        cursor = end
    return chunks


def verify_chunk_spans(chunks: list[ChunkRecord], blocks: list[ParsedBlock]) -> None:
    """Assert every chunk slice maps byte/char-for-char onto its canonical ParsedBlock."""
    by_block = {b.block_id: b for b in blocks}
    for chunk in chunks:
        block = by_block.get(chunk.block_id)
        if block is None:
            raise ValidationError(f"Chunk {chunk.chunk_id} references unknown block {chunk.block_id}")
        if not (0 <= chunk.block_start < chunk.block_end <= len(block.text)):
            raise ValidationError(f"Chunk {chunk.chunk_id} span [{chunk.block_start}:{chunk.block_end}) out of bounds")
        if block.text[chunk.block_start : chunk.block_end] != chunk.text:
            raise ValidationError(f"Chunk {chunk.chunk_id} text mismatch against block {chunk.block_id}")
