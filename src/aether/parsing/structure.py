"""Structured extraction of tables, figures, equations, and bibliography entries with page provenance."""

from __future__ import annotations

import re
import uuid
from collections.abc import Sequence
from typing import Any

from aether.academic.identity import normalize_doi
from aether.domain.schemas import StrictRecord

_TABLE_CAPTION_RE = re.compile(r"^(?:Table|TABLE)\s+(\d+|[IVX]+)[.:]\s*(.+)$")
_FIGURE_CAPTION_RE = re.compile(r"^(?:Figure|Fig\.?|FIGURE)\s+(\d+|[IVX]+)[.:]\s*(.+)$")
_EQUATION_NUM_RE = re.compile(r"(?:\(\d+\)|=.*(?:\+|-|\*|/|\\sum|\\frac|±|≈|≤|≥))")
_YEAR_RE = re.compile(r"\b(19\d{2}|20[0-3]\d)\b")
_DOI_SEARCH_RE = re.compile(r"(10\.\d{4,9}/[^\s,;)\]>]+)", re.IGNORECASE)


class ExtractedTable(StrictRecord):
    table_id: str
    block_id: str
    page_index: int
    caption: str | None = None
    headers: tuple[str, ...] = ()
    rows: tuple[tuple[str, ...], ...] = ()
    serialized_text: str


class ExtractedFigure(StrictRecord):
    figure_id: str
    block_id: str
    page_index: int
    label: str
    caption: str


class ExtractedEquation(StrictRecord):
    equation_id: str
    block_id: str
    page_index: int
    expression: str
    context_label: str | None = None


class ExtractedReference(StrictRecord):
    reference_id: str
    block_id: str
    page_index: int
    raw_text: str
    doi: str | None = None
    year: int | None = None


class DocumentStructureBundle(StrictRecord):
    tables: tuple[ExtractedTable, ...] = ()
    figures: tuple[ExtractedFigure, ...] = ()
    equations: tuple[ExtractedEquation, ...] = ()
    references: tuple[ExtractedReference, ...] = ()


def _elem_id(kind: str, source_hash: str, page_index: int, seq: int) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"aether:struct:{kind}:{source_hash}:{page_index}:{seq}"))


def classify_block_element(text: str, section_path: tuple[str, ...]) -> str:
    """Heuristically classify a ParsedBlock into prose, table, equation, figure_caption, reference, or heading."""
    stripped = text.strip()
    lines = [ln.strip() for ln in stripped.splitlines() if ln.strip()]
    first = lines[0] if lines else stripped
    sec_joined = " ".join(section_path).lower()

    if _FIGURE_CAPTION_RE.match(first):
        return "figure_caption"
    if _TABLE_CAPTION_RE.match(first) or (len(lines) >= 2 and sum(1 for ln in lines if "|" in ln or "\t" in ln) >= 2):
        return "table"
    if "reference" in sec_joined or "bibliography" in sec_joined:
        return "reference"
    if len(lines) <= 2 and len(stripped) <= 240 and ("=" in stripped and _EQUATION_NUM_RE.search(stripped)):
        return "equation"
    if len(lines) == 1 and len(first) <= 90 and (
        first.lower().startswith("section ") or re.match(r"^\d+(?:\.\d+)*\s+[A-Z]", first)
    ):
        return "heading"
    return "prose"


def extract_document_structure(
    *,
    source_hash: str,
    blocks: Sequence[Any],
    pymupdf_tables: dict[int, list[dict[str, Any]]] | None = None,
) -> DocumentStructureBundle:
    """Extract structured tables, figures, equations, and bibliography entries deterministically."""
    tables: list[ExtractedTable] = []
    figures: list[ExtractedFigure] = []
    equations: list[ExtractedEquation] = []
    references: list[ExtractedReference] = []

    seen_table_keys: set[tuple[int, str]] = set()
    if pymupdf_tables:
        for page_idx, tbl_list in sorted(pymupdf_tables.items()):
            for idx, tbl in enumerate(tbl_list):
                rows_raw = tbl.get("rows") or []
                if not rows_raw:
                    continue
                headers = tuple(str(c or "").strip() for c in rows_raw[0])
                body_rows = tuple(tuple(str(c or "").strip() for c in r) for r in rows_raw[1:])
                serialized = "\n".join(" | ".join(r) for r in ([headers, *body_rows]))
                block_id = next((b.block_id for b in blocks if b.page_index == page_idx), f"page-{page_idx}")
                seen_table_keys.add((page_idx, serialized[:80]))
                tables.append(
                    ExtractedTable(
                        table_id=_elem_id("table", source_hash, page_idx, idx),
                        block_id=str(block_id),
                        page_index=page_idx,
                        caption=None,
                        headers=headers,
                        rows=body_rows,
                        serialized_text=serialized,
                    )
                )

    t_seq = len(tables)
    f_seq = 0
    e_seq = 0
    r_seq = 0
    for b in blocks:
        text = str(b.text).strip()
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        if not lines:
            continue
        first = lines[0]
        kind = getattr(b, "element_kind", "prose")

        fig_m = _FIGURE_CAPTION_RE.match(first)
        if fig_m or kind == "figure_caption":
            label = f"Figure {fig_m.group(1)}" if fig_m else "Figure"
            figures.append(
                ExtractedFigure(
                    figure_id=_elem_id("figure", source_hash, b.page_index, f_seq),
                    block_id=b.block_id,
                    page_index=b.page_index,
                    label=label,
                    caption=text,
                )
            )
            f_seq += 1
            continue

        tbl_m = _TABLE_CAPTION_RE.match(first)
        if (tbl_m or kind == "table") and (b.page_index, text[:80]) not in seen_table_keys:
            parsed_rows = [
                tuple(c.strip() for c in re.split(r"\s*\|\s*|\t+| {2,}", ln) if c.strip())
                for ln in lines[1:]
                if ln.strip()
            ]
            headers = parsed_rows[0] if parsed_rows else ()
            body = tuple(parsed_rows[1:]) if len(parsed_rows) > 1 else ()
            tables.append(
                ExtractedTable(
                    table_id=_elem_id("table", source_hash, b.page_index, t_seq),
                    block_id=b.block_id,
                    page_index=b.page_index,
                    caption=first if tbl_m else None,
                    headers=headers,
                    rows=body,
                    serialized_text=text,
                )
            )
            t_seq += 1
            continue

        if kind == "equation":
            equations.append(
                ExtractedEquation(
                    equation_id=_elem_id("eq", source_hash, b.page_index, e_seq),
                    block_id=b.block_id,
                    page_index=b.page_index,
                    expression=text,
                    context_label=" > ".join(b.section_path) if b.section_path else None,
                )
            )
            e_seq += 1
            continue

        if kind == "reference":
            for ln in lines:
                if len(ln) < 12:
                    continue
                doi_m = _DOI_SEARCH_RE.search(ln)
                year_m = _YEAR_RE.search(ln)
                references.append(
                    ExtractedReference(
                        reference_id=_elem_id("ref", source_hash, b.page_index, r_seq),
                        block_id=b.block_id,
                        page_index=b.page_index,
                        raw_text=ln,
                        doi=normalize_doi(doi_m.group(1)) if doi_m else None,
                        year=int(year_m.group(1)) if year_m else None,
                    )
                )
                r_seq += 1

    return DocumentStructureBundle(
        tables=tuple(tables),
        figures=tuple(figures),
        equations=tuple(equations),
        references=tuple(references),
    )
