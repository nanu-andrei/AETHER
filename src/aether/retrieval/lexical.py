"""Safe bounded SQLite FTS5 lexical search."""

from __future__ import annotations

import re
import sqlite3

_TOKEN_RE = re.compile(r"[^\W_]+")


def fts_expression(query: str) -> str | None:
    """Build a safe literal OR MATCH query from casefolded query tokens."""
    terms = list(dict.fromkeys(_TOKEN_RE.findall(query.casefold())))[:24]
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
) -> list[str]:
    """Return FTS5 BM25-ranked chunk IDs strictly filtered by generation, source_type, and eligible=1."""
    expression = fts_expression(query)
    if expression is None:
        return []

    sql = """
        SELECT f.chunk_id
        FROM chunks_fts AS f
        JOIN chunks c ON c.chunk_id = f.chunk_id
        JOIN sources s ON s.source_id = c.source_id
        WHERE chunks_fts MATCH ?
          AND c.generation = ?
          AND s.source_type = ?
          AND json_extract(c.flags_json, '$.page_quality') = 'good'
          AND COALESCE(json_extract(c.flags_json, '$.abstract_only'), 0) = 0
    """
    params: list[object] = [expression, generation, source_type]
    if paper_id is not None:
        sql += " AND s.paper_id = ?"
        params.append(paper_id)
    sql += " ORDER BY bm25(chunks_fts), f.chunk_id LIMIT ?"
    params.append(limit)
    rows = conn.execute(sql, params).fetchall()
    return [str(row[0]) for row in rows]
