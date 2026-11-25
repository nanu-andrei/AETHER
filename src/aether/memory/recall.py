"""Graph-assisted Mnemosyne memory recall with canonical SQLite hydration (Ch. 29)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from aether.domain.ids import new_uuid, sha256_json, utc_now, utc_now_iso
from aether.domain.schemas import ArtifactRecord
from aether.memory.graph_store import open_project_graph_store
from aether.memory.models import MemoryContext
from aether.memory.projection import reconcile_outbox
from aether.storage.blobs import put_blob_bytes
from aether.storage.db import db_session
from aether.storage.paths import safe_resolve_under
from aether.storage.repositories import ProjectRepository


def _ensure_baseline_policy_id(project_root: Path, repo: ProjectRepository) -> str:
    active = repo.get_active_policy_version_id()
    if active:
        return active
    cfg_obj = {
        "dense_candidates": 25,
        "lexical_candidates": 25,
        "final_chunks": 8,
        "max_retrieval_rounds": 2,
        "query_expansion": "none",
        "review_checklists": ["verify_synthetic_disclosure", "require_limitation_block"],
        "prompt_addendum": None,
    }
    raw = json.dumps(cfg_obj, sort_keys=True).encode("utf-8")
    sha, _ = put_blob_bytes(project_root / "sources" / "blobs", raw)
    art_id = new_uuid()
    repo.register_artifact(
        ArtifactRecord(
            artifact_id=art_id,
            kind="policy_config",
            relative_path=f"sources/blobs/{sha[:2]}/{sha}",
            sha256=sha,
            bytes=len(raw),
            schema_version=1,
            producer_stage="AUX-03",
            created_at=utc_now(),
        )
    )
    pv_id = "pv-baseline-v1"
    with db_session(repo.db_path, immediate=True) as conn:
        existing = conn.execute(
            "SELECT policy_version_id FROM policy_versions WHERE policy_version_id = ?",
            (pv_id,),
        ).fetchone()
        if existing is None:
            conn.execute(
                """
                INSERT INTO policy_versions(
                    policy_version_id, parent_id, config_artifact_id, skill_manifest_hash,
                    policy_hash, approval_id, state, created_at
                )
                VALUES (?, NULL, ?, ?, ?, NULL, 'active', ?)
                """,
                (pv_id, art_id, sha, sha256_json(cfg_obj), utc_now_iso()),
            )
    return pv_id


def recall_memory_context(
    *,
    project_root: Path,
    repo: ProjectRepository,
    target_section_id: str | None = None,
    query: str | None = None,
    run_id: str | None = None,
    request_id: str | None = None,
    max_hops: int = 3,
) -> MemoryContext:
    """Perform mandatory graph-assisted recall and canonical SQLite revalidation."""
    recon = reconcile_outbox(project_root=project_root, repo=repo)
    gen_id = str(recon["generation_id"])
    highwater = int(recon["highwater_seq"])
    backend_kind = recon["backend_kind"]
    policy_id = _ensure_baseline_policy_id(project_root, repo)

    sections = repo.list_sections()
    snapshots: list[dict[str, Any]] = []
    with db_session(repo.db_path) as conn:
        snapshots = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM manuscript_snapshots ORDER BY created_at DESC LIMIT 10"
            ).fetchall()
        ]
    base_snapshot_hash = str(snapshots[0]["snapshot_hash"]) if snapshots else repo.compute_current_manuscript_hash()

    # Empty research history (no sections, snapshots, evidence, or review issues) returns honest 'no_prior_history'
    if (
        not sections
        and not snapshots
        and not repo.list_evidence(limit=1)
        and not repo.list_review_issues(include_stale=True)
    ):
        return MemoryContext(
            project_id=repo.project_id,
            base_snapshot_hash=None,
            policy_version_id=policy_id,
            graph_generation_id=gen_id,
            projected_through=highwater,
            backend_kind=backend_kind,
            status="no_prior_history",
        )

    # Identify graph roots from requested section/snapshot or latest sections
    root_ids: list[str] = []
    for s in sections:
        if target_section_id and str(s["section_id"]) != target_section_id:
            continue
        if s.get("current_revision_id"):
            root_ids.append(str(s["current_revision_id"]))
    if snapshots:
        root_ids.append(str(snapshots[0]["snapshot_id"]))

    gen_dir = safe_resolve_under(project_root, f"memory/graph/{gen_id}")
    store = open_project_graph_store(gen_dir, project_id=repo.project_id)
    try:
        neighborhood = store.query_neighborhood(root_ids, max_hops=max_hops, max_nodes=200, max_edges=500)
    finally:
        store.close()

    # Hydrate and validate strictly against canonical SQLite state (graph edges never certify facts)
    ev_rows = {str(r["evidence_id"]): r for r in repo.list_evidence(limit=500)}
    src_rows = {str(r["source_id"]): r for r in repo.list_sources()}
    papers, _ = repo.list_papers(limit=500, offset=0)
    papers_by_id = {p.paper_id: p for p in papers}

    verified_ev: list[str] = []
    conflicting_ev: list[str] = []
    excluded: list[tuple[str, str]] = []

    q_terms = [t.lower() for t in (query or "").split() if len(t) >= 3]
    for eid, ev in ev_rows.items():
        src = src_rows.get(str(ev["source_id"]))
        pid = str(src["paper_id"]) if src and src.get("paper_id") else None
        retracted = False
        if pid and pid in papers_by_id:
            p = papers_by_id[pid]
            if p.status == "retracted_excluded" and not p.retraction_override_reason:
                retracted = True
        if retracted:
            excluded.append((eid, "retracted_excluded_source"))
            continue
        if str(ev["status"]) != "span_verified":
            excluded.append((eid, f"evidence_status:{ev['status']}"))
            continue
        if q_terms and not any(t in str(ev["exact_text"]).lower() for t in q_terms):
            # Include only if directly linked in graph neighborhood or query unspecified
            graph_ev_ids = {n["node_id"] for n in neighborhood["nodes"] if n["node_type"] == "EvidenceSpan"}
            if eid not in graph_ev_ids:
                continue
        if str(ev["relation"]) == "contradicts":
            conflicting_ev.append(eid)
        else:
            verified_ev.append(eid)

    # All critical/major open or recurring review issues (never truncated away!)
    relevant_issues = [
        str(i["issue_id"])
        for i in repo.list_review_issues(include_stale=True)
        if i["status"] in {"open", "stale"} or i["severity"] in {"critical", "major"}
    ]

    with db_session(repo.db_path) as conn:
        rejected_claims = [
            str(r["claim_id"])
            for r in conn.execute(
                "SELECT claim_id FROM claims WHERE verification_state IN ('rejected','contradicted','unsupported','stale')"
            ).fetchall()
        ]
        rejected_staged = [
            str(r["claim_id"])
            for r in conn.execute(
                "SELECT claim_id FROM staged_claims WHERE verification_state IN ('rejected','contradicted','unsupported')"
            ).fetchall()
        ]
        approved_lessons = [
            str(r["lesson_version_id"])
            for r in conn.execute(
                """
                SELECT lv.lesson_version_id FROM lesson_versions lv
                JOIN lessons l ON l.lesson_id = lv.lesson_id
                WHERE lv.status IN ('approved', 'active')
                  AND l.scope = 'project'
                  AND (lv.expiry_at IS NULL OR lv.expiry_at > ?)
                """,
                (utc_now_iso(),),
            ).fetchall()
        ]
        decision_ids = [
            str(r["decision_id"])
            for r in conn.execute(
                "SELECT decision_id FROM decision_records ORDER BY rowid DESC LIMIT 20"
            ).fetchall()
        ]

    graph_paths = [
        {
            "edge_id": e["edge_id"],
            "edge_type": e["edge_type"],
            "from_id": e["from_id"],
            "from_type": e["from_type"],
            "to_id": e["to_id"],
            "to_type": e["to_type"],
        }
        for e in neighborhood["edges"][:80]
    ]

    ctx = MemoryContext(
        project_id=repo.project_id,
        base_snapshot_hash=base_snapshot_hash,
        policy_version_id=policy_id,
        graph_generation_id=gen_id,
        projected_through=highwater,
        backend_kind=backend_kind,
        status="ready",
        verified_evidence_ids=tuple(verified_ev[:40]),
        relevant_issue_ids=tuple(relevant_issues),
        conflicting_evidence_ids=tuple(conflicting_ev[:40]),
        prior_decision_ids=tuple(decision_ids),
        approved_lesson_version_ids=tuple(approved_lessons),
        historical_rejected_claim_ids=tuple(rejected_claims + rejected_staged),
        excluded_ids_and_reasons=tuple(excluded[:40]),
        graph_paths=tuple(graph_paths),
        truncated=bool(neighborhood["truncated"]),
    )

    # Record recall manifest cleanly in SQLite memory_recalls
    eff_run_id = run_id or repo.ensure_manuscript_run()
    manifest_bytes = json.dumps(ctx.model_dump(mode="json"), sort_keys=True).encode("utf-8")
    sha, _ = put_blob_bytes(project_root / "sources" / "blobs", manifest_bytes)
    art_id = new_uuid()
    repo.register_artifact(
        ArtifactRecord(
            artifact_id=art_id,
            kind="memory_recall_manifest",
            relative_path=f"sources/blobs/{sha[:2]}/{sha}",
            sha256=sha,
            bytes=len(manifest_bytes),
            schema_version=1,
            producer_stage="AUX-01",
            created_at=utc_now(),
        )
    )
    recall_id = new_uuid()
    with db_session(repo.db_path, immediate=True) as conn:
        conn.execute(
            """
            INSERT INTO memory_recalls(
                recall_id, run_id, request_id, snapshot_hash, generation_id,
                highwater_seq, policy_version_id, query_hash, result_manifest_id, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                recall_id,
                eff_run_id,
                request_id,
                base_snapshot_hash,
                gen_id,
                highwater,
                policy_id,
                sha256_json({"query": query or "", "section": target_section_id or ""}),
                art_id,
                utc_now_iso(),
            ),
        )
    return ctx
