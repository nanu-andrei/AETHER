"""Local n-gram & near-duplicate originality inspection against lawfully processed sources (Ch. 38.4)."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any, Literal, cast

import pymupdf

from aether.domain.ids import new_uuid, sha256_json, utc_now, utc_now_iso
from aether.domain.schemas import ArtifactRecord
from aether.manuscript.authoring import load_section_ast_by_path
from aether.manuscript.schema import LimitationBlock, Paragraph, TextRun
from aether.storage.blobs import put_blob_bytes
from aether.storage.db import db_session
from aether.storage.paths import safe_resolve_under
from aether.storage.repositories import ProjectRepository

_COMMON_TERMS: frozenset[str] = frozenset(
    {"wi", "fi", "csi", "ofdm", "mimo", "rmse", "mae", "auc", "iqr", "synthetic"}
)


def normalized_words(text: str) -> list[str]:
    return [w for w in re.findall(r"\b\w+\b", text.casefold()) if w not in _COMMON_TERMS]


def ngrams(words: list[str], n: int) -> Iterable[tuple[str, ...]]:
    if n < 1:
        raise ValueError("n must be positive")
    for i in range(max(0, len(words) - n + 1)):
        yield tuple(words[i : i + n])


def shared_exact_sequences(draft: str, reference: str, n: int = 12) -> set[tuple[str, ...]]:
    return set(ngrams(normalized_words(draft), n)) & set(ngrams(normalized_words(reference), n))


def run_originality_check(
    *,
    project_root: Path,
    repo: ProjectRepository,
    sequence_n: int = 12,
) -> dict[str, Any]:
    """Compare manuscript paragraphs against locally permitted full texts without leaking copyrighted text."""
    sections = repo.list_sections()
    manuscript_hash = repo.compute_current_manuscript_hash()
    run_id = repo.ensure_manuscript_run()

    # Gather lawfully readable local PDF texts
    sources = repo.list_sources(source_type="pdf")
    source_texts: list[tuple[str, str]] = []
    uncovered_sources: list[str] = []
    for src in sources:
        rel = str(src["relative_path"])
        abs_p = safe_resolve_under(project_root, rel)
        if not abs_p.is_file():
            uncovered_sources.append(str(src["source_id"]))
            continue
        try:
            with cast(Any, pymupdf).open(str(abs_p)) as doc:
                txt = "\n".join(str(doc[i].get_text("text") or "") for i in range(len(doc)))
            if txt.strip():
                source_texts.append((str(src["source_id"]), txt))
            else:
                uncovered_sources.append(str(src["source_id"]))
        except Exception:
            uncovered_sources.append(str(src["source_id"]))

    matches: list[dict[str, Any]] = []
    first_rev_id = str(sections[0].get("current_revision_id") or "") if sections else ""
    for sec in sections:
        sec_rel = sec.get("ast_relative_path")
        rev_id = sec.get("current_revision_id")
        if not sec_rel or not rev_id:
            continue
        ast = load_section_ast_by_path(project_root, str(sec_rel))
        first_rev_id = str(rev_id)
        for blk in ast.blocks:
            para_text = ""
            if isinstance(blk, Paragraph):
                para_text = "".join(r.text for r in blk.runs if isinstance(r, TextRun))
            elif isinstance(blk, LimitationBlock):
                para_text = blk.text
            if not para_text.strip():
                continue
            p_words = set(ngrams(normalized_words(para_text), 5))
            for src_id, ref_text in source_texts:
                exact_seqs = shared_exact_sequences(para_text, ref_text, n=sequence_n)
                ref_5grams = set(ngrams(normalized_words(ref_text), 5))
                jaccard_5 = (
                    len(p_words & ref_5grams) / max(1, len(p_words))
                    if len(p_words) >= 6
                    else 0.0
                )
                if exact_seqs or jaccard_5 >= 0.55:
                    # Report locator + counts ONLY — zero raw copyrighted prose leaked!
                    matches.append(
                        {
                            "section_id": ast.section_id,
                            "block_id": blk.block_id,
                            "source_id": src_id,
                            "exact_12gram_match_count": len(exact_seqs),
                            "five_gram_overlap_ratio": round(jaccard_5, 4),
                            "reason": "exact_sequence_overlap" if exact_seqs else "high_ngram_overlap",
                        }
                    )

    if matches:
        status_val: Literal["clear", "flagged_needs_review", "blocked", "partial_coverage"] = "flagged_needs_review"
    elif uncovered_sources:
        status_val = "partial_coverage"
    else:
        status_val = "clear"

    corpus_hash = sha256_json([s[0] for s in source_texts])
    report = {
        "manuscript_hash": manuscript_hash,
        "checked_corpus_hash": corpus_hash,
        "checked_source_count": len(source_texts),
        "uncovered_source_count": len(uncovered_sources),
        "status": status_val,
        "matches": matches,
        "checked_at": utc_now_iso(),
    }
    raw = json.dumps(report, indent=2, sort_keys=True).encode("utf-8")
    sha, _ = put_blob_bytes(project_root / "sources" / "blobs", raw)
    art_id = new_uuid()
    repo.register_artifact(
        ArtifactRecord(
            artifact_id=art_id,
            kind="originality_report",
            relative_path=f"sources/blobs/{sha[:2]}/{sha}",
            sha256=sha,
            bytes=len(raw),
            schema_version=1,
            producer_stage="AUX-05",
            created_at=utc_now(),
        )
    )
    check_id = new_uuid()
    if first_rev_id:
        with db_session(repo.db_path, immediate=True) as conn:
            conn.execute(
                """
                INSERT INTO originality_checks(
                    check_id, run_id, section_revision_id, manuscript_hash,
                    checked_corpus_hash, report_artifact_id, status, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (check_id, run_id, first_rev_id, manuscript_hash, corpus_hash, art_id, status_val, utc_now_iso()),
            )
    return {"check_id": check_id, **report}
