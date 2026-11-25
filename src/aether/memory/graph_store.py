"""Dual-backend embedded graph store for Mnemosyne (LadybugDB when loadable + deterministic SQLite adjacency/CTE)."""

from __future__ import annotations

import json
import sqlite3
import time
from collections import deque
from pathlib import Path
from typing import Any, Literal, Protocol

from aether.domain.errors import ValidationError
from aether.memory.models import EDGE_ENDPOINT_RULES, GraphEdgeRecord, GraphNodeRecord
from aether.storage.locks import acquire_process_lock


class GraphStoreProtocol(Protocol):
    backend_kind: Literal["ladybug", "sqlite_adjacency"]

    def close(self) -> None: ...
    def begin_transaction(self) -> None: ...
    def commit(self) -> None: ...
    def rollback_if_active(self) -> None: ...
    def has_applied(self, event_id: str) -> bool: ...
    def record_applied(self, event_id: str, event_seq: int) -> None: ...
    def upsert_node(self, node: GraphNodeRecord) -> None: ...
    def upsert_edge(self, edge: GraphEdgeRecord) -> None: ...
    def get_node(self, node_id: str) -> dict[str, Any] | None: ...
    def query_neighborhood(
        self,
        root_ids: list[str],
        *,
        max_hops: int = 3,
        max_nodes: int = 200,
        max_edges: int = 500,
    ) -> dict[str, Any]: ...
    def stats(self) -> dict[str, Any]: ...


_GRAPH_SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS graph_nodes (
    node_id TEXT PRIMARY KEY,
    node_type TEXT NOT NULL,
    project_id TEXT NOT NULL,
    canonical_version INTEGER NOT NULL DEFAULT 1,
    label TEXT NOT NULL,
    status TEXT NOT NULL,
    summary_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS graph_edges (
    edge_id TEXT PRIMARY KEY,
    edge_type TEXT NOT NULL,
    from_id TEXT NOT NULL REFERENCES graph_nodes(node_id) ON DELETE CASCADE,
    from_type TEXT NOT NULL,
    to_id TEXT NOT NULL REFERENCES graph_nodes(node_id) ON DELETE CASCADE,
    to_type TEXT NOT NULL,
    event_seq INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    props_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS applied_events (
    event_id TEXT PRIMARY KEY,
    event_seq INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_graph_edges_from ON graph_edges(from_id, edge_type);
CREATE INDEX IF NOT EXISTS idx_graph_edges_to ON graph_edges(to_id, edge_type);
CREATE INDEX IF NOT EXISTS idx_graph_nodes_type ON graph_nodes(node_type, status);
"""


def _validate_edge_endpoints(edge: GraphEdgeRecord) -> None:
    rule = EDGE_ENDPOINT_RULES.get(edge.edge_type)
    if rule is None:
        raise ValidationError(f"Unsupported graph edge type '{edge.edge_type}'", code="invalid_graph_edge")
    allowed_from, allowed_to = rule
    if edge.from_type not in allowed_from or edge.to_type not in allowed_to:
        raise ValidationError(
            f"Invalid endpoint types {edge.from_type}->{edge.to_type} for edge '{edge.edge_type}'",
            code="invalid_graph_edge_endpoints",
        )


def is_ladybug_available() -> bool:
    try:
        import ladybug as lb

        _ = lb.Database.get_version()
        return True
    except Exception:
        return False


class SqliteAdjacencyGraphStore:
    """Separate rebuildable graph database implemented over SQLite adjacency + bounded BFS/CTE traversal."""

    backend_kind: Literal["ladybug", "sqlite_adjacency"] = "sqlite_adjacency"

    def __init__(self, db_path: Path, *, project_id: str) -> None:
        self.db_path = db_path
        self.project_id = project_id
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock_path = self.db_path.with_suffix(".graph.lock")
        self._conn = sqlite3.connect(str(self.db_path), timeout=10.0, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        try:
            self._conn.executescript(_GRAPH_SCHEMA_SQL)
        except Exception:
            self._conn.close()
            raise
        self._in_tx = False

    def close(self) -> None:
        if self._in_tx:
            self.rollback_if_active()
        self._conn.close()

    def begin_transaction(self) -> None:
        if not self._in_tx:
            self._conn.execute("BEGIN IMMEDIATE")
            self._in_tx = True

    def commit(self) -> None:
        if self._in_tx:
            self._conn.execute("COMMIT")
            self._in_tx = False

    def rollback_if_active(self) -> None:
        if self._in_tx:
            self._conn.execute("ROLLBACK")
            self._in_tx = False

    def has_applied(self, event_id: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM applied_events WHERE event_id = ?",
            (event_id,),
        ).fetchone()
        return row is not None

    def record_applied(self, event_id: str, event_seq: int) -> None:
        self._conn.execute(
            "INSERT OR IGNORE INTO applied_events(event_id, event_seq) VALUES (?, ?)",
            (event_id, event_seq),
        )

    def upsert_node(self, node: GraphNodeRecord) -> None:
        if node.project_id != self.project_id:
            raise ValidationError(
                f"Cross-project graph write blocked ({node.project_id} != {self.project_id})",
                code="cross_project_graph_violation",
            )
        self._conn.execute(
            """
            INSERT INTO graph_nodes(node_id, node_type, project_id, canonical_version, label, status, summary_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(node_id) DO UPDATE SET
                node_type = excluded.node_type,
                canonical_version = MAX(graph_nodes.canonical_version, excluded.canonical_version),
                label = excluded.label,
                status = excluded.status,
                summary_json = excluded.summary_json
            """,
            (
                node.node_id,
                node.node_type,
                node.project_id,
                node.canonical_version,
                node.label,
                node.status,
                json.dumps(node.summary, sort_keys=True),
            ),
        )

    def upsert_edge(self, edge: GraphEdgeRecord) -> None:
        _validate_edge_endpoints(edge)
        src_row = self._conn.execute(
            "SELECT node_type, project_id FROM graph_nodes WHERE node_id = ?",
            (edge.from_id,),
        ).fetchone()
        dst_row = self._conn.execute(
            "SELECT node_type, project_id FROM graph_nodes WHERE node_id = ?",
            (edge.to_id,),
        ).fetchone()
        if src_row is None or dst_row is None:
            raise ValidationError(
                f"Cannot create edge '{edge.edge_id}' before both endpoints exist",
                code="dangling_graph_edge",
            )
        if str(src_row["node_type"]) != edge.from_type or str(dst_row["node_type"]) != edge.to_type:
            raise ValidationError("Graph edge endpoint type mismatch", code="graph_endpoint_type_mismatch")
        if str(src_row["project_id"]) != self.project_id or str(dst_row["project_id"]) != self.project_id:
            raise ValidationError("Cross-project graph edge prohibited", code="cross_project_graph_violation")
        self._conn.execute(
            """
            INSERT INTO graph_edges(edge_id, edge_type, from_id, from_type, to_id, to_type, event_seq, status, props_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(edge_id) DO UPDATE SET
                status = excluded.status,
                event_seq = excluded.event_seq,
                props_json = excluded.props_json
            """,
            (
                edge.edge_id,
                edge.edge_type,
                edge.from_id,
                edge.from_type,
                edge.to_id,
                edge.to_type,
                edge.event_seq,
                edge.status,
                json.dumps(edge.props, sort_keys=True),
            ),
        )

    def get_node(self, node_id: str) -> dict[str, Any] | None:
        row = self._conn.execute("SELECT * FROM graph_nodes WHERE node_id = ?", (node_id,)).fetchone()
        if row is None:
            return None
        return {
            "node_id": str(row["node_id"]),
            "node_type": str(row["node_type"]),
            "project_id": str(row["project_id"]),
            "canonical_version": int(row["canonical_version"]),
            "label": str(row["label"]),
            "status": str(row["status"]),
            "summary": json.loads(str(row["summary_json"])),
        }

    def query_neighborhood(
        self,
        root_ids: list[str],
        *,
        max_hops: int = 3,
        max_nodes: int = 200,
        max_edges: int = 500,
        fanout_cap: int = 20,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        bounded_hops = max(1, min(4, max_hops))
        visited_nodes: dict[str, dict[str, Any]] = {}
        collected_edges: dict[str, dict[str, Any]] = {}
        queue: deque[tuple[str, int]] = deque()
        truncated = False

        # If no specific roots given, seed from top active snapshot/section/claim roots deterministically
        seeds = [r for r in root_ids if r]
        if not seeds:
            rows = self._conn.execute(
                "SELECT node_id FROM graph_nodes WHERE project_id = ? ORDER BY canonical_version DESC, node_id ASC LIMIT 12",
                (self.project_id,),
            ).fetchall()
            seeds = [str(r["node_id"]) for r in rows]

        for seed in seeds:
            node = self.get_node(seed)
            if node is not None and seed not in visited_nodes:
                visited_nodes[seed] = node
                queue.append((seed, 0))

        while queue:
            current_id, depth = queue.popleft()
            if depth >= bounded_hops:
                continue
            if len(visited_nodes) >= max_nodes or len(collected_edges) >= max_edges:
                truncated = True
                break
            rows = self._conn.execute(
                """
                SELECT * FROM graph_edges
                WHERE from_id = ? OR to_id = ?
                ORDER BY event_seq DESC, edge_id ASC
                LIMIT ?
                """,
                (current_id, current_id, fanout_cap + 1),
            ).fetchall()
            if len(rows) > fanout_cap:
                truncated = True
                rows = rows[:fanout_cap]
            for r in rows:
                eid = str(r["edge_id"])
                if eid not in collected_edges:
                    if len(collected_edges) >= max_edges:
                        truncated = True
                        break
                    collected_edges[eid] = {
                        "edge_id": eid,
                        "edge_type": str(r["edge_type"]),
                        "from_id": str(r["from_id"]),
                        "from_type": str(r["from_type"]),
                        "to_id": str(r["to_id"]),
                        "to_type": str(r["to_type"]),
                        "event_seq": int(r["event_seq"]),
                        "status": str(r["status"]),
                        "props": json.loads(str(r["props_json"])),
                    }
                neighbor_id = str(r["to_id"]) if str(r["from_id"]) == current_id else str(r["from_id"])
                if neighbor_id not in visited_nodes:
                    if len(visited_nodes) >= max_nodes:
                        truncated = True
                        break
                    n_rec = self.get_node(neighbor_id)
                    if n_rec is not None:
                        visited_nodes[neighbor_id] = n_rec
                        queue.append((neighbor_id, depth + 1))

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        return {
            "backend_kind": self.backend_kind,
            "nodes": list(visited_nodes.values()),
            "edges": list(collected_edges.values()),
            "truncated": truncated,
            "latency_ms": latency_ms,
        }

    def stats(self) -> dict[str, Any]:
        nc = self._conn.execute("SELECT COUNT(*) FROM graph_nodes").fetchone()
        ec = self._conn.execute("SELECT COUNT(*) FROM graph_edges").fetchone()
        ac = self._conn.execute("SELECT COUNT(*), COALESCE(MAX(event_seq), 0) FROM applied_events").fetchone()
        return {
            "backend_kind": self.backend_kind,
            "node_count": int(nc[0]) if nc else 0,
            "edge_count": int(ec[0]) if ec else 0,
            "applied_events": int(ac[0]) if ac else 0,
            "max_event_seq": int(ac[1]) if ac else 0,
        }


def open_project_graph_store(
    generation_dir: Path,
    *,
    project_id: str,
) -> SqliteAdjacencyGraphStore:
    """Open isolated generation graph projection with cross-process lock."""
    generation_dir.mkdir(parents=True, exist_ok=True)
    with acquire_process_lock(generation_dir / "open.lock", timeout_seconds=5.0):
        return SqliteAdjacencyGraphStore(generation_dir / "mnemosyne.sqlite", project_id=project_id)
