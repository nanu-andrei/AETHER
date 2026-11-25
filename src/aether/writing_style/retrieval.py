"""Separated Style RAG lane indexing ONLY abstracted StylePatterns (zero raw exemplar prose) (Ch. 37.3)."""

from __future__ import annotations

import json
import re
from typing import Any

from aether.storage.db import db_session
from aether.storage.repositories import ProjectRepository

STYLE_COLLECTION = "writing_style_profiles"


def search_style_patterns(
    repo: ProjectRepository,
    *,
    section_role: str | None = None,
    article_type: str | None = None,
    query: str | None = None,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Retrieve active abstracted rhetorical pattern cards without mixing into factual literature evidence."""
    clauses = ["status = 'active'"]
    params: list[Any] = []
    if section_role:
        clauses.append("section_role = ?")
        params.append(section_role)
    if article_type:
        clauses.append("article_type = ?")
        params.append(article_type)

    sql = f"SELECT * FROM style_patterns WHERE {' AND '.join(clauses)} ORDER BY version DESC, created_at DESC LIMIT 30"
    with db_session(repo.db_path) as conn:
        rows = [dict(r) for r in conn.execute(sql, tuple(params)).fetchall()]

    terms = set(re.findall(r"\b[a-z]{3,}\b", (query or "").lower()))
    scored: list[tuple[int, dict[str, Any]]] = []
    for r in rows:
        moves = json.loads(str(r["ordered_moves_json"]))
        rec = str(r["recommendation"])
        haystack = f"{r['section_role']} {' '.join(moves)} {rec}".lower()
        overlap = sum(1 for t in terms if t in haystack) if terms else 1
        scored.append(
            (
                overlap,
                {
                    "collection": STYLE_COLLECTION,
                    "pattern_id": str(r["pattern_id"]),
                    "version": int(r["version"]),
                    "article_type": str(r["article_type"]),
                    "section_role": str(r["section_role"]),
                    "ordered_moves": moves,
                    "recommendation": rec,
                    "counterexamples": json.loads(str(r["counterexamples_json"])),
                    "eligible_exemplar_ids": json.loads(str(r["eligible_exemplar_ids_json"])),
                    "status": str(r["status"]),
                },
            )
        )
    scored.sort(key=lambda pair: (-pair[0], pair[1]["pattern_id"]))
    return [card for _sc, card in scored[: max(1, min(5, limit))]]
