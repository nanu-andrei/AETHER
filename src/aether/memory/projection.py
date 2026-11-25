"""Crash-safe outbox projector and staged rebuildable graph generation manager (Ch. 28.6)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from aether.domain.errors import ConflictError, ValidationError
from aether.domain.ids import new_uuid, sha256_json, utc_now, utc_now_iso
from aether.domain.schemas import ArtifactRecord
from aether.memory.graph_store import (
    is_ladybug_available,
    open_project_graph_store,
)
from aether.memory.models import EdgeType, GraphEdgeRecord, GraphNodeRecord, NodeType
from aether.storage.blobs import put_blob_bytes
from aether.storage.db import db_session
from aether.storage.paths import safe_resolve_under
from aether.storage.repositories import ProjectRepository

PROJECTOR_VERSION = "mnemosyne.v1"
GRAPH_SCHEMA_VERSION = 1


def emit_memory_event(
    *,
    project_root: Path,
    repo: ProjectRepository,
    aggregate_type: str,
    aggregate_id: str,
    operation: str,
    nodes: list[GraphNodeRecord],
    edges: list[GraphEdgeRecord],
    canonical_version: int = 1,
) -> int:
    """Persist an ordered memory_outbox delta payload deterministically in canonical SQLite."""
    payload = {
        "nodes": [n.model_dump(mode="json") for n in nodes],
        "edges": [e.model_dump(mode="json") for e in edges],
    }
    raw = json.dumps(payload, sort_keys=True).encode("utf-8")
    blobs_root = project_root / "sources" / "blobs"
    sha, _ = put_blob_bytes(blobs_root, raw)
    art_id = new_uuid()
    repo.register_artifact(
        ArtifactRecord(
            artifact_id=art_id,
            kind="memory_outbox_payload",
            relative_path=f"sources/blobs/{sha[:2]}/{sha}",
            sha256=sha,
            bytes=len(raw),
            schema_version=1,
            producer_stage="AUX-01",
            created_at=utc_now(),
        )
    )
    event_id = new_uuid()
    now_iso = utc_now_iso()
    with db_session(repo.db_path, immediate=True) as conn:
        cur = conn.execute(
            """
            INSERT INTO memory_outbox(
                event_id, aggregate_type, aggregate_id, operation, canonical_version, payload_artifact_id, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (event_id, aggregate_type, aggregate_id, operation, canonical_version, art_id, now_iso),
        )
        return int(cur.lastrowid or 0)


def _get_active_generation(repo: ProjectRepository) -> dict[str, Any] | None:
    with db_session(repo.db_path) as conn:
        row = conn.execute(
            "SELECT * FROM memory_generations WHERE status = 'active' ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    return dict(row) if row is not None else None


def _quarantine_generation(repo: ProjectRepository, generation_id: str, project_root: Path) -> None:
    with db_session(repo.db_path, immediate=True) as conn:
        conn.execute(
            "UPDATE memory_generations SET status = 'quarantined' WHERE generation_id = ?",
            (generation_id,),
        )
    gen_dir = safe_resolve_under(project_root, f"memory/graph/{generation_id}")
    if gen_dir.exists():
        q_dir = safe_resolve_under(project_root, f"memory/graph/quarantine-{generation_id[:8]}")
        if not q_dir.exists():
            gen_dir.rename(q_dir)


def _snapshot_canonical_graph_data(repo: ProjectRepository) -> tuple[list[GraphNodeRecord], list[GraphEdgeRecord]]:
    """Build complete canonical nodes & edges directly from authoritative SQLite tables."""
    pid = repo.project_id
    nodes: dict[str, GraphNodeRecord] = {}
    edges: dict[str, GraphEdgeRecord] = {}

    def add_node(node: GraphNodeRecord) -> None:
        nodes[node.node_id] = node

    def add_edge(
        edge_type: EdgeType,
        from_id: str,
        from_type: NodeType,
        to_id: str,
        to_type: NodeType,
        disc: str = "",
        status: str = "active",
    ) -> None:
        if from_id not in nodes or to_id not in nodes:
            return
        eid = f"{edge_type}:{from_id}:{to_id}:{disc}".rstrip(":")
        edges[eid] = GraphEdgeRecord(
            edge_id=eid,
            edge_type=edge_type,
            from_id=from_id,
            from_type=from_type,
            to_id=to_id,
            to_type=to_type,
            status=status,
        )

    with db_session(repo.db_path) as conn:
        # 1. Section revisions + claims + evidence + results
        for sec in conn.execute(
            """
            SELECT sr.revision_id, sr.section_id, sr.parent_revision_id, sr.content_hash, sr.author_kind, s.current_revision_id
            FROM section_revisions sr
            LEFT JOIN sections s ON s.section_id = sr.section_id
            ORDER BY sr.created_at ASC
            """
        ).fetchall():
            is_cur = str(sec["revision_id"]) == str(sec["current_revision_id"])
            add_node(
                GraphNodeRecord(
                    node_id=str(sec["revision_id"]),
                    node_type="SectionRevision",
                    project_id=pid,
                    label=f"Section:{sec['section_id']} ({str(sec['content_hash'])[:8]})",
                    status="current" if is_cur else "historical",
                    summary={"section_id": str(sec["section_id"]), "content_hash": str(sec["content_hash"])},
                )
            )
            if sec["parent_revision_id"]:
                add_edge(
                    "PARENT_OF",
                    str(sec["parent_revision_id"]),
                    "SectionRevision",
                    str(sec["revision_id"]),
                    "SectionRevision",
                )

        # Evidence spans
        for ev in conn.execute("SELECT evidence_id, source_id, source_hash, exact_text, relation, status FROM evidence").fetchall():
            add_node(
                GraphNodeRecord(
                    node_id=str(ev["evidence_id"]),
                    node_type="EvidenceSpan",
                    project_id=pid,
                    label=str(ev["exact_text"])[:80],
                    status=str(ev["status"]),
                    summary={"source_id": str(ev["source_id"]), "source_hash": str(ev["source_hash"]), "relation": str(ev["relation"])},
                )
            )

        # Experiment results
        for res in conn.execute(
            "SELECT r.result_id, r.metric, r.value_json, r.units FROM results r"
        ).fetchall():
            add_node(
                GraphNodeRecord(
                    node_id=str(res["result_id"]),
                    node_type="Result",
                    project_id=pid,
                    label=f"{res['metric']}={res['value_json']} {res['units']}",
                    status="verified",
                    summary={"metric": str(res["metric"]), "value": json.loads(str(res["value_json"]))},
                )
            )

        # Claims & links
        for cl in conn.execute("SELECT claim_id, revision_id, section_id, text, type, verification_state FROM claims").fetchall():
            cid = str(cl["claim_id"])
            add_node(
                GraphNodeRecord(
                    node_id=cid,
                    node_type="Claim",
                    project_id=pid,
                    label=str(cl["text"])[:80],
                    status=str(cl["verification_state"]),
                    summary={"section_id": str(cl["section_id"]), "type": str(cl["type"])},
                )
            )
            add_edge("ASSERTS", str(cl["revision_id"]), "SectionRevision", cid, "Claim")

        for ce in conn.execute("SELECT claim_id, evidence_id, relation FROM claim_evidence").fetchall():
            rel = "CONTRADICTED_BY" if str(ce["relation"]) == "contradicts" else "SUPPORTED_BY"
            add_edge(rel, str(ce["claim_id"]), "Claim", str(ce["evidence_id"]), "EvidenceSpan")  # type: ignore[arg-type]

        for cr in conn.execute("SELECT claim_id, result_id FROM claim_results").fetchall():
            add_edge("USES_RESULT", str(cr["claim_id"]), "Claim", str(cr["result_id"]), "Result")

        # Review issues
        for ri in conn.execute("SELECT issue_id, section_revision_id, claim_id, severity, category, status FROM review_issues").fetchall():
            iid = str(ri["issue_id"])
            add_node(
                GraphNodeRecord(
                    node_id=iid,
                    node_type="ReviewIssue",
                    project_id=pid,
                    label=f"[{ri['severity']}] {ri['category']}",
                    status=str(ri["status"]),
                    summary={"severity": str(ri["severity"]), "category": str(ri["category"])},
                )
            )
            if ri["claim_id"]:
                add_edge("FLAGS", iid, "ReviewIssue", str(ri["claim_id"]), "Claim")
            else:
                add_edge("FLAGS", iid, "ReviewIssue", str(ri["section_revision_id"]), "SectionRevision")
            if str(ri["status"]) == "resolved":
                add_edge("RESOLVED_IN", iid, "ReviewIssue", str(ri["section_revision_id"]), "SectionRevision")

        # Snapshots
        for sn in conn.execute(
            "SELECT snapshot_id, parent_snapshot_id, branch_id, snapshot_hash, author_kind FROM manuscript_snapshots ORDER BY created_at ASC"
        ).fetchall():
            sid = str(sn["snapshot_id"])
            add_node(
                GraphNodeRecord(
                    node_id=sid,
                    node_type="ManuscriptSnapshot",
                    project_id=pid,
                    label=f"Snapshot:{str(sn['snapshot_hash'])[:10]} ({sn['branch_id']})",
                    status="active",
                    summary={"snapshot_hash": str(sn["snapshot_hash"]), "branch_id": str(sn["branch_id"])},
                )
            )
            if sn["parent_snapshot_id"]:
                add_edge("PARENT_OF", str(sn["parent_snapshot_id"]), "ManuscriptSnapshot", sid, "ManuscriptSnapshot")

        # Revision requests & plans
        for rq in conn.execute("SELECT request_id, base_snapshot_id, status FROM revision_requests").fetchall():
            add_node(
                GraphNodeRecord(
                    node_id=str(rq["request_id"]),
                    node_type="RevisionRequest",
                    project_id=pid,
                    label=f"RevRequest:{str(rq['request_id'])[:8]}",
                    status=str(rq["status"]),
                )
            )
        for rp in conn.execute("SELECT plan_id, request_id, base_hash, status FROM revision_plans").fetchall():
            add_node(
                GraphNodeRecord(
                    node_id=str(rp["plan_id"]),
                    node_type="RevisionPlan",
                    project_id=pid,
                    label=f"Plan:{str(rp['base_hash'])[:8]}",
                    status=str(rp["status"]),
                )
            )

        # Policies, Lessons, Evaluations, Approvals, Feedback
        for pv in conn.execute("SELECT policy_version_id, parent_id, policy_hash, state FROM policy_versions ORDER BY created_at ASC").fetchall():
            pvid = str(pv["policy_version_id"])
            add_node(
                GraphNodeRecord(
                    node_id=pvid,
                    node_type="PolicyVersion",
                    project_id=pid,
                    label=f"Policy:{pvid[:12]} ({pv['state']})",
                    status=str(pv["state"]),
                    summary={"policy_hash": str(pv["policy_hash"])},
                )
            )
            if pv["parent_id"]:
                add_edge("PARENT_OF", str(pv["parent_id"]), "PolicyVersion", pvid, "PolicyVersion")

        for lv in conn.execute("SELECT lesson_version_id, lesson_id, parent_id, status, risk FROM lesson_versions").fetchall():
            lvid = str(lv["lesson_version_id"])
            add_node(
                GraphNodeRecord(
                    node_id=lvid,
                    node_type="LessonVersion",
                    project_id=pid,
                    label=f"Lesson:{lvid[:10]} ({lv['status']})",
                    status=str(lv["status"]),
                    summary={"lesson_id": str(lv["lesson_id"]), "risk": str(lv["risk"])},
                )
            )
            if lv["parent_id"]:
                add_edge("PARENT_OF", str(lv["parent_id"]), "LessonVersion", lvid, "LessonVersion")

        for evl in conn.execute("SELECT evaluation_id, baseline_policy_id, candidate_policy_id, verdict FROM improvement_evaluations").fetchall():
            evlid = str(evl["evaluation_id"])
            add_node(
                GraphNodeRecord(
                    node_id=evlid,
                    node_type="Evaluation",
                    project_id=pid,
                    label=f"Eval:{evlid[:8]} ({evl['verdict']})",
                    status=str(evl["verdict"]),
                )
            )
            add_edge("EVALUATES", evlid, "Evaluation", str(evl["baseline_policy_id"]), "PolicyVersion", "baseline")
            add_edge("EVALUATES", evlid, "Evaluation", str(evl["candidate_policy_id"]), "PolicyVersion", "candidate")

        for fb in conn.execute("SELECT feedback_id, target_kind, target_id, category, decision FROM feedback_records").fetchall():
            fbid = str(fb["feedback_id"])
            add_node(
                GraphNodeRecord(
                    node_id=fbid,
                    node_type="Feedback",
                    project_id=pid,
                    label=f"Feedback:{fb['category']} ({fb['decision']})",
                    status=str(fb["decision"]),
                )
            )
            tk = str(fb["target_kind"])
            if tk in {"ManuscriptSnapshot", "SectionRevision", "ReviewIssue", "Decision"}:
                add_edge("FEEDBACK_ON", fbid, "Feedback", str(fb["target_id"]), tk)  # type: ignore[arg-type]

        for ap in conn.execute("SELECT approval_id, kind, target_hash, status FROM approvals").fetchall():
            add_node(
                GraphNodeRecord(
                    node_id=str(ap["approval_id"]),
                    node_type="Approval",
                    project_id=pid,
                    label=f"Approval:{ap['kind']} ({ap['status']})",
                    status=str(ap["status"]),
                    summary={"target_hash": str(ap["target_hash"])},
                )
            )

    return list(nodes.values()), list(edges.values())


def rebuild_graph_generation(
    *,
    project_root: Path,
    repo: ProjectRepository,
) -> dict[str, Any]:
    """Build a fresh isolated graph generation strictly from canonical SQLite state and activate atomically."""
    generation_id = f"gen-{new_uuid()[:12]}"
    gen_dir = safe_resolve_under(project_root, f"memory/graph/{generation_id}")
    store = open_project_graph_store(gen_dir, project_id=repo.project_id)
    try:
        nodes, edges = _snapshot_canonical_graph_data(repo)
        store.begin_transaction()
        try:
            for n in nodes:
                store.upsert_node(n)
            for e in edges:
                store.upsert_edge(e)
            with db_session(repo.db_path) as conn:
                outbox_rows = conn.execute(
                    "SELECT event_seq, event_id FROM memory_outbox ORDER BY event_seq ASC"
                ).fetchall()
                max_seq = 0
                for ob in outbox_rows:
                    seq = int(ob["event_seq"])
                    max_seq = max(max_seq, seq)
                    store.record_applied(str(ob["event_id"]), seq)
            store.commit()
        except Exception:
            store.rollback_if_active()
            raise

        stats = store.stats()
    finally:
        store.close()

    manifest_hash = sha256_json(
        {
            "generation_id": generation_id,
            "node_count": stats["node_count"],
            "edge_count": stats["edge_count"],
            "highwater_seq": stats["max_event_seq"],
        }
    )
    now_iso = utc_now_iso()
    with db_session(repo.db_path, immediate=True) as conn:
        conn.execute(
            "UPDATE memory_generations SET status = 'retired' WHERE status = 'active'"
        )
        conn.execute(
            """
            INSERT INTO memory_generations(
                generation_id, schema_version, projector_version, highwater_seq, manifest_hash, status, created_at
            )
            VALUES (?, ?, ?, ?, ?, 'active', ?)
            """,
            (
                generation_id,
                GRAPH_SCHEMA_VERSION,
                PROJECTOR_VERSION,
                stats["max_event_seq"],
                manifest_hash,
                now_iso,
            ),
        )
    return {
        "generation_id": generation_id,
        "backend_kind": store.backend_kind,
        "ladybug_native_loaded": is_ladybug_available(),
        "highwater_seq": stats["max_event_seq"],
        "node_count": stats["node_count"],
        "edge_count": stats["edge_count"],
        "manifest_hash": manifest_hash,
        "rebuilt": True,
    }


def reconcile_outbox(
    *,
    project_root: Path,
    repo: ProjectRepository,
    force_rebuild: bool = False,
) -> dict[str, Any]:
    """Idempotently replay unapplied memory_outbox events onto active graph generation or rebuild cleanly."""
    if force_rebuild:
        return rebuild_graph_generation(project_root=project_root, repo=repo)

    active = _get_active_generation(repo)
    if active is None:
        return rebuild_graph_generation(project_root=project_root, repo=repo)

    gen_id = str(active["generation_id"])
    gen_dir = safe_resolve_under(project_root, f"memory/graph/{gen_id}")
    db_file = gen_dir / "mnemosyne.sqlite"
    if not db_file.is_file():
        _quarantine_generation(repo, gen_id, project_root)
        return rebuild_graph_generation(project_root=project_root, repo=repo)

    try:
        store = open_project_graph_store(gen_dir, project_id=repo.project_id)
    except (sqlite3.DatabaseError, OSError):
        _quarantine_generation(repo, gen_id, project_root)
        return rebuild_graph_generation(project_root=project_root, repo=repo)

    replayed = 0
    try:
        # Check quick corruption
        try:
            _ = store.stats()
        except sqlite3.DatabaseError:
            store.close()
            _quarantine_generation(repo, gen_id, project_root)
            return rebuild_graph_generation(project_root=project_root, repo=repo)

        highwater = int(active["highwater_seq"])
        with db_session(repo.db_path) as conn:
            pending = conn.execute(
                """
                SELECT o.event_seq, o.event_id, a.relative_path
                FROM memory_outbox o
                JOIN artifacts a ON a.artifact_id = o.payload_artifact_id
                WHERE o.event_seq > ?
                ORDER BY o.event_seq ASC
                """,
                (highwater,),
            ).fetchall()

        new_highwater = highwater
        for row in pending:
            seq = int(row["event_seq"])
            ev_id = str(row["event_id"])
            if seq != new_highwater + 1:
                raise ConflictError(
                    f"Non-contiguous outbox sequence detected ({seq} after {new_highwater}); rebuild required.",
                    code="non_contiguous_outbox",
                )
            payload_path = safe_resolve_under(project_root, str(row["relative_path"]))
            delta = json.loads(payload_path.read_text(encoding="utf-8"))

            store.begin_transaction()
            try:
                if not store.has_applied(ev_id):
                    for n_raw in delta.get("nodes", []):
                        store.upsert_node(GraphNodeRecord.model_validate(n_raw))
                    for e_raw in delta.get("edges", []):
                        e_obj = GraphEdgeRecord.model_validate(e_raw)
                        store.upsert_edge(e_obj.model_copy(update={"event_seq": seq}))
                    store.record_applied(ev_id, seq)
                store.commit()
            except Exception as exc:
                store.rollback_if_active()
                raise ValidationError(
                    f"Graph delta projection failed at seq {seq}: {exc}",
                    code="projection_event_failed",
                ) from exc

            new_highwater = seq
            replayed += 1
            with db_session(repo.db_path, immediate=True) as conn:
                conn.execute(
                    "UPDATE memory_generations SET highwater_seq = ? WHERE generation_id = ? AND highwater_seq < ?",
                    (new_highwater, gen_id, new_highwater),
                )

        stats = store.stats()
        return {
            "generation_id": gen_id,
            "backend_kind": store.backend_kind,
            "ladybug_native_loaded": is_ladybug_available(),
            "highwater_seq": new_highwater,
            "replayed_events": replayed,
            "node_count": stats["node_count"],
            "edge_count": stats["edge_count"],
            "rebuilt": False,
        }
    finally:
        store.close()
