"""Safe bounded SQLite FTS5 lexical search."""

from __future__ import annotations

import re
import sqlite3

_TOKEN_RE = re.compile(r"[^\W_]+")
_STOPWORDS: frozenset[str] = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "how",
        "in", "is", "it", "of", "on", "or", "that", "the", "this", "to", "via",
        "was", "were", "what", "when", "where", "which", "with",
    }
)


def fts_expression(query: str) -> str | None:
    """Build a safe literal OR MATCH query from casefolded query tokens."""
    raw_terms = list(dict.fromkeys(_TOKEN_RE.findall(query.casefold())))
    filtered = [t for t in raw_terms if t not in _STOPWORDS]
    terms = (filtered or raw_terms)[:24]
    if not terms:
        return None
    return " OR ".join('"' + term.replace('"', '""') + '"' for term in terms)


def lexical_ids(
    conn: sqlite3.Connection,
    *,
    query: str,
    generation: str,
    source_type: str,
    limit: int = 30,
    paper_id: str | None = None,
    include_suspect: bool = False,
) -> list[str]:
    """Return FTS5 BM25-ranked chunk IDs strictly filtered by generation, source_type, and eligibility."""
    expression = fts_expression(query)
    if expression is None:
        return []

    source_types = ("literature", "pdf") if source_type == "literature" else (source_type,)
    type_placeholders = ",".join("?" for _ in source_types)
    sql = f"""
        SELECT f.chunk_id
        FROM chunks_fts AS f
        JOIN chunks c ON c.chunk_id = f.chunk_id
        JOIN sources s ON s.source_id = c.source_id
        WHERE chunks_fts MATCH ?
          AND c.generation = ?
          AND s.source_type IN ({type_placeholders})
    """
    params: list[object] = [expression, generation, *source_types]
    if not include_suspect:
        sql += """
          AND json_extract(c.flags_json, '$.page_quality') = 'good'
          AND COALESCE(json_extract(c.flags_json, '$.abstract_only'), 0) = 0
        """
    if paper_id is not None:
        sql += " AND s.paper_id = ?"
        params.append(paper_id)
    sql += " ORDER BY bm25(chunks_fts), f.chunk_id LIMIT ?"
    params.append(limit)
    rows = conn.execute(sql, params).fetchall()
    return [str(row[0]) for row in rows]
