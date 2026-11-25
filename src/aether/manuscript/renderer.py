"""Deterministic AST renderer formatting verified citations, figures, tables, and authoritative results."""

from __future__ import annotations

from aether.domain.errors import ValidationError
from aether.manuscript.schema import (
    CitationRun,
    FigureRefBlock,
    Heading,
    InlineRun,
    LimitationBlock,
    Paragraph,
    ResultRun,
    SectionDocument,
    TableRefBlock,
    TextRun,
)


def format_result_value(value: float | int, fmt: str) -> str:
    if fmt == "integer":
        return str(int(round(float(value))))
    if fmt == "decimal_2":
        return f"{float(value):.2f}"
    if fmt == "percent_1":
        return f"{float(value) * 100.0:.1f}%"
    raise ValidationError(f"Unsupported result format '{fmt}'")


def render_inline_runs(
    runs: list[InlineRun],
    *,
    evidence_citations: dict[str, str],
    result_values: dict[str, float | int],
) -> str:
    parts: list[str] = []
    for run in runs:
        if isinstance(run, TextRun):
            parts.append(run.text)
        elif isinstance(run, CitationRun):
            keys: list[str] = []
            for ev_id in run.evidence_ids:
                cite_key = evidence_citations.get(ev_id)
                if not cite_key:
                    raise ValidationError(
                        f"Unverified or unknown evidence_id '{ev_id}' referenced in CitationRun",
                        code="unverified_citation_reference",
                    )
                keys.append(cite_key)
            parts.append(f"[{', '.join(keys)}]")
        elif isinstance(run, ResultRun):
            if run.result_id not in result_values:
                raise ValidationError(
                    f"Unknown result_id '{run.result_id}' referenced in ResultRun",
                    code="unverified_result_reference",
                )
            parts.append(format_result_value(result_values[run.result_id], run.format))
    return "".join(parts)


def render_section_markdown(
    doc: SectionDocument,
    *,
    evidence_citations: dict[str, str],
    result_values: dict[str, float | int],
) -> str:
    """Deterministically render structured AST blocks into Markdown without unverified citations."""
    lines: list[str] = []
    if doc.is_synthetic:
        lines.append("> **Notice**: Sample workspace · synthetic research fixture (not original clinical/physical work).\n")
    lines.append(f"# {doc.title}\n")
    for block in doc.blocks:
        if isinstance(block, Heading):
            prefix = "#" * min(6, block.level + 1)
            lines.append(f"{prefix} {block.text}\n")
        elif isinstance(block, Paragraph):
            rendered = render_inline_runs(
                block.runs,
                evidence_citations=evidence_citations,
                result_values=result_values,
            )
            lines.append(rendered + "\n")
        elif isinstance(block, FigureRefBlock):
            prefix = "[Synthetic] " if block.is_synthetic else ""
            lines.append(f"> **{block.label}**: {prefix}{block.caption} *(artifact `{block.artifact_id}`)*\n")
        elif isinstance(block, TableRefBlock):
            lines.append(f"**{block.label}**: {block.caption}\n")
            lines.append("| " + " | ".join(block.headers) + " |")
            lines.append("| " + " | ".join("---" for _ in block.headers) + " |")
            for row in block.rows:
                lines.append("| " + " | ".join(row) + " |")
            lines.append("")
        elif isinstance(block, LimitationBlock):
            lines.append(f"> **Limitation**: {block.text}\n")
    return "\n".join(lines).strip() + "\n"
