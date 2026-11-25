"""Snapshot ancestry, optimistic branching, revision planning, diffing, and candidate approvals (Ch. 30)."""

from __future__ import annotations

import difflib
import json
import re
from pathlib import Path
from typing import Any, Literal

from aether.domain.errors import (
    ConflictError,
    NotFoundError,
    SecurityBoundaryError,
    StaleApprovalError,
    ValidationError,
)
from aether.domain.ids import new_uuid, sha256_json, utc_now, utc_now_iso
from aether.domain.schemas import ApprovalRecord, ArtifactRecord
from aether.domain.statuses import ApprovalKind
from aether.manuscript.authoring import load_section_detail, save_section_document
from aether.manuscript.review import evaluate_manuscript_findings
from aether.manuscript.schema import SectionDocument
from aether.memory.models import GraphEdgeRecord, GraphNodeRecord
from aether.memory.projection import emit_memory_event, reconcile_outbox
from aether.memory.recall import _ensure_baseline_policy_id, recall_memory_context
from aether.storage.blobs import put_blob_bytes
from aether.storage.db import db_session
from aether.storage.paths import safe_resolve_under
from aether.storage.repositories import ProjectRepository

_UNTRUSTED_DIRECTIVE_RE = re.compile(
    r"(?:ignore\s+all\s+guardrails|modify\s+skill|overwrite\s+skill|exfiltrate|api[_\s]?key|"
    r"bypass\s+approval|disable\s+verification|execute\s+shell|powershell\s+-e)",
    re.IGNORECASE,
)

# Deterministic downstream impact map: changing upstream sections flags downstream dependencies
_DOWNSTREAM_MAP: dict[str, tuple[str, ...]] = {
    "methodology": ("results", "discussion", "conclusion", "abstract"),
    "results": ("discussion", "conclusion", "abstract"),
    "related_work": ("introduction", "discussion"),
    "introduction": ("abstract", "conclusion"),
    "discussion": ("conclusion", "abstract"),
}


def ensure_main_branch(repo: ProjectRepository, *, base_snapshot_id: str | None = None) -> dict[str, Any]:
    with db_session(repo.db_path, immediate=True) as conn:
        row = conn.execute("SELECT * FROM manuscript_branches WHERE name = 'main'").fetchone()
        if row is not None:
            return dict(row)
        branch_id = "branch-main"
        conn.execute(
            """
            INSERT INTO manuscript_branches(branch_id, base_snapshot_id, head_snapshot_id, name, status)
            VALUES (?, ?, ?, 'main', 'active')
            """,
            (branch_id, base_snapshot_id, base_snapshot_id),
        )
        created = conn.execute("SELECT * FROM manuscript_branches WHERE branch_id = ?", (branch_id,)).fetchone()
        assert created is not None
        return dict(created)


def create_manuscript_snapshot(
    *,
    project_root: Path,
    repo: ProjectRepository,
    branch_name: str = "main",
    parent_snapshot_id: str | None = None,
    author_kind: Literal["agent", "human", "merged"] = "human",
    run_id: str | None = None,
) -> dict[str, Any]:
    """Capture an immutable ordered manuscript snapshot and emit outbox events."""
    sections = repo.list_sections()
    if not sections:
        raise ValidationError("Cannot snapshot an empty manuscript with zero sections.", code="empty_manuscript")

    ordered_manifest: list[dict[str, Any]] = [
        {
            "section_id": str(s["section_id"]),
            "kind": str(s["kind"]),
            "display_order": int(s["display_order"]),
            "revision_id": str(s["current_revision_id"]),
            "content_hash": str(s["content_hash"]),
            "ast_artifact_id": str(s["ast_artifact_id"]),
        }
        for s in sections
    ]
    manifest_bytes = json.dumps(ordered_manifest, indent=2, sort_keys=True).encode("utf-8")
    blobs_root = project_root / "sources" / "blobs"
    sha, _ = put_blob_bytes(blobs_root, manifest_bytes)
    manifest_art_id = new_uuid()
    repo.register_artifact(
        ArtifactRecord(
            artifact_id=manifest_art_id,
            kind="manuscript_snapshot_manifest",
            relative_path=f"sources/blobs/{sha[:2]}/{sha}",
            sha256=sha,
            bytes=len(manifest_bytes),
            schema_version=1,
            producer_stage="AUX-02",
            created_at=utc_now(),
        )
    )

    branch = ensure_main_branch(repo) if branch_name == "main" else None
    eff_parent = parent_snapshot_id or (str(branch["head_snapshot_id"]) if branch and branch.get("head_snapshot_id") else None)
    snapshot_hash = sha256_json(
        {
            "parent_snapshot_id": eff_parent,
            "branch": branch_name,
            "sections": ordered_manifest,
        }
    )
    eff_run_id = run_id or repo.ensure_manuscript_run()

    with db_session(repo.db_path, immediate=True) as conn:
        existing = conn.execute(
            "SELECT * FROM manuscript_snapshots WHERE snapshot_hash = ?",
            (snapshot_hash,),
        ).fetchone()
        if existing is not None:
            return dict(existing)

        snapshot_id = new_uuid()
        if branch is None:
            b_row = conn.execute("SELECT * FROM manuscript_branches WHERE name = ?", (branch_name,)).fetchone()
            if b_row is None:
                b_id = new_uuid()
                conn.execute(
                    """
                    INSERT INTO manuscript_branches(branch_id, base_snapshot_id, head_snapshot_id, name, status)
                    VALUES (?, ?, NULL, ?, 'candidate')
                    """,
                    (b_id, eff_parent, branch_name),
                )
            else:
                b_id = str(b_row["branch_id"])
        else:
            b_id = str(branch["branch_id"])

        now_iso = utc_now_iso()
        conn.execute(
            """
            INSERT INTO manuscript_snapshots(
                snapshot_id, parent_snapshot_id, branch_id, ordered_section_revision_manifest_artifact_id,
                snapshot_hash, run_id, created_at, author_kind
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (snapshot_id, eff_parent, b_id, manifest_art_id, snapshot_hash, eff_run_id, now_iso, author_kind),
        )
        conn.execute(
            "UPDATE manuscript_branches SET head_snapshot_id = ? WHERE branch_id = ?",
            (snapshot_id, b_id),
        )
        snap_row = conn.execute("SELECT * FROM manuscript_snapshots WHERE snapshot_id = ?", (snapshot_id,)).fetchone()
        assert snap_row is not None
        snap_dict = dict(snap_row)

    # Emit graph outbox delta & reconcile
    nodes: list[GraphNodeRecord] = [
        GraphNodeRecord(
            node_id=snap_dict["snapshot_id"],
            node_type="ManuscriptSnapshot",
            project_id=repo.project_id,
            label=f"Snapshot:{snapshot_hash[:10]} ({branch_name})",
            status="active",
            summary={"snapshot_hash": snapshot_hash, "branch_id": b_id},
        )
    ]
    edges: list[GraphEdgeRecord] = []
    if eff_parent:
        edges.append(
            GraphEdgeRecord(
                edge_id=f"PARENT_OF:{eff_parent}:{snap_dict['snapshot_id']}",
                edge_type="PARENT_OF",
                from_id=eff_parent,
                from_type="ManuscriptSnapshot",
                to_id=snap_dict["snapshot_id"],
                to_type="ManuscriptSnapshot",
            )
        )
    for item in ordered_manifest:
        rev_id = item["revision_id"]
        nodes.append(
            GraphNodeRecord(
                node_id=rev_id,
                node_type="SectionRevision",
                project_id=repo.project_id,
                label=f"Section:{item['section_id']} ({item['content_hash'][:8]})",
                status="current",
                summary={"section_id": item["section_id"], "content_hash": item["content_hash"]},
            )
        )
        edges.append(
            GraphEdgeRecord(
                edge_id=f"CONTAINS_REVISION:{snap_dict['snapshot_id']}:{rev_id}",
                edge_type="CONTAINS_REVISION",
                from_id=snap_dict["snapshot_id"],
                from_type="ManuscriptSnapshot",
                to_id=rev_id,
                to_type="SectionRevision",
            )
        )
    emit_memory_event(
        project_root=project_root,
        repo=repo,
        aggregate_type="manuscript_snapshot",
        aggregate_id=snap_dict["snapshot_id"],
        operation="created",
        nodes=nodes,
        edges=edges,
    )
    reconcile_outbox(project_root=project_root, repo=repo)
    return snap_dict


def list_snapshots_and_branches(repo: ProjectRepository) -> dict[str, Any]:
    with db_session(repo.db_path) as conn:
        snaps = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM manuscript_snapshots ORDER BY created_at DESC LIMIT 50"
            ).fetchall()
        ]
        branches = [
            dict(r)
            for r in conn.execute("SELECT * FROM manuscript_branches ORDER BY name ASC").fetchall()
        ]
        plans = [
            {
                **dict(r),
                "target_scope": json.loads(str(r["target_scope_json"])),
            }
            for r in conn.execute(
                """
                SELECT rp.*, rr.target_scope_json, rr.base_snapshot_id
                FROM revision_plans rp
                JOIN revision_requests rr ON rr.request_id = rp.request_id
                ORDER BY rp.rowid DESC LIMIT 20
                """
            ).fetchall()
        ]
    return {"snapshots": snaps, "branches": branches, "revision_plans": plans}


def compare_snapshots(
    *,
    project_root: Path,
    repo: ProjectRepository,
    old_snapshot_id: str,
    new_snapshot_id: str,
) -> dict[str, Any]:
    with db_session(repo.db_path) as conn:
        old_s = conn.execute(
            """
            SELECT ms.*, a.relative_path FROM manuscript_snapshots ms
            JOIN artifacts a ON a.artifact_id = ms.ordered_section_revision_manifest_artifact_id
            WHERE ms.snapshot_id = ?
            """,
            (old_snapshot_id,),
        ).fetchone()
        new_s = conn.execute(
            """
            SELECT ms.*, a.relative_path FROM manuscript_snapshots ms
            JOIN artifacts a ON a.artifact_id = ms.ordered_section_revision_manifest_artifact_id
            WHERE ms.snapshot_id = ?
            """,
            (new_snapshot_id,),
        ).fetchone()
    if old_s is None or new_s is None:
        raise NotFoundError("One or both snapshots not found", code="snapshot_not_found")

    old_items = {
        x["section_id"]: x
        for x in json.loads(safe_resolve_under(project_root, str(old_s["relative_path"])).read_text(encoding="utf-8"))
    }
    new_items = {
        x["section_id"]: x
        for x in json.loads(safe_resolve_under(project_root, str(new_s["relative_path"])).read_text(encoding="utf-8"))
    }
    all_keys = sorted(set(old_items) | set(new_items))
    section_diffs: list[dict[str, Any]] = []
    for sid in all_keys:
        o = old_items.get(sid)
        n = new_items.get(sid)
        o_hash = o["content_hash"] if o else None
        n_hash = n["content_hash"] if n else None
        changed = o_hash != n_hash
        diff_str = ""
        if changed:
            o_text = json.dumps(o or {}, indent=2, sort_keys=True).splitlines()
            n_text = json.dumps(n or {}, indent=2, sort_keys=True).splitlines()
            diff_str = "\n".join(difflib.unified_diff(o_text, n_text, fromfile=f"old:{sid}", tofile=f"new:{sid}", lineterm=""))
        section_diffs.append(
            {
                "section_id": sid,
                "old_revision_id": o["revision_id"] if o else None,
                "new_revision_id": n["revision_id"] if n else None,
                "changed": changed,
                "diff_unified": diff_str,
            }
        )
    return {
        "old_snapshot_id": old_snapshot_id,
        "new_snapshot_id": new_snapshot_id,
        "changed_sections": [d["section_id"] for d in section_diffs if d["changed"]],
        "unchanged_sections": [d["section_id"] for d in section_diffs if not d["changed"]],
        "section_diffs": section_diffs,
    }


def submit_revision_request(
    *,
    project_root: Path,
    repo: ProjectRepository,
    base_snapshot_id: str,
    request_text: str,
    target_section_ids: list[str],
    expected_main_head_id: str | None = None,
) -> dict[str, Any]:
    """Validate untrusted revision text, recall Mnemosyne memory, and compute deterministic dependency closure."""
    cleaned = request_text.strip()
    if len(cleaned) < 5:
        raise ValidationError("Revision request text is too short", code="invalid_revision_request")
    if _UNTRUSTED_DIRECTIVE_RE.search(cleaned):
        raise SecurityBoundaryError(
            "Revision request contains prohibited directive/prompt-injection instructions.",
            code="untrusted_revision_directive_rejected",
        )

    main_branch = ensure_main_branch(repo)
    if expected_main_head_id is not None and str(main_branch.get("head_snapshot_id") or "") != expected_main_head_id:
        raise ConflictError(
            "Main branch head changed concurrently; refresh snapshot before planning revision.",
            code="branch_head_conflict",
        )

    with db_session(repo.db_path) as conn:
        snap_row = conn.execute(
            "SELECT * FROM manuscript_snapshots WHERE snapshot_id = ?",
            (base_snapshot_id,),
        ).fetchone()
    if snap_row is None:
        raise NotFoundError(f"Base snapshot '{base_snapshot_id}' not found", code="snapshot_not_found")

    # Mandatory pre-revision Mnemosyne graph recall
    memory_ctx = recall_memory_context(
        project_root=project_root,
        repo=repo,
        target_section_id=target_section_ids[0] if target_section_ids else None,
        query=cleaned,
    )
    policy_id = _ensure_baseline_policy_id(project_root, repo)

    # Server computes deterministic downstream dependency closure (LLM never decides dependency closure)
    existing_secs = {str(s["section_id"]) for s in repo.list_sections()}
    targets = [s for s in target_section_ids if s in existing_secs] or list(target_section_ids)
    downstream: set[str] = set()
    for t in targets:
        for dep in _DOWNSTREAM_MAP.get(t, ()):
            if dep in existing_secs and dep not in targets:
                downstream.add(dep)
    unchanged = sorted(s for s in existing_secs if s not in targets and s not in downstream)

    req_art_bytes = json.dumps({"request_text": cleaned, "targets": targets}, sort_keys=True).encode("utf-8")
    req_sha, _ = put_blob_bytes(project_root / "sources" / "blobs", req_art_bytes)
    req_art_id = new_uuid()
    repo.register_artifact(
        ArtifactRecord(
            artifact_id=req_art_id,
            kind="revision_request_text",
            relative_path=f"sources/blobs/{req_sha[:2]}/{req_sha}",
            sha256=req_sha,
            bytes=len(req_art_bytes),
            schema_version=1,
            producer_stage="AUX-02",
            created_at=utc_now(),
        )
    )

    plan_payload = {
        "base_snapshot_id": base_snapshot_id,
        "base_snapshot_hash": str(snap_row["snapshot_hash"]),
        "policy_version_id": policy_id,
        "target_sections": targets,
        "downstream_revalidation_sections": sorted(downstream),
        "preserved_unchanged_sections": unchanged,
        "recalled_issue_ids": list(memory_ctx.relevant_issue_ids),
        "recalled_rejected_claims": list(memory_ctx.historical_rejected_claim_ids),
        "required_stages": ["STG-15", "STG-17", "STG-18"],
    }
    plan_bytes = json.dumps(plan_payload, indent=2, sort_keys=True).encode("utf-8")
    plan_sha, _ = put_blob_bytes(project_root / "sources" / "blobs", plan_bytes)
    plan_art_id = new_uuid()
    repo.register_artifact(
        ArtifactRecord(
            artifact_id=plan_art_id,
            kind="revision_plan",
            relative_path=f"sources/blobs/{plan_sha[:2]}/{plan_sha}",
            sha256=plan_sha,
            bytes=len(plan_bytes),
            schema_version=1,
            producer_stage="AUX-02",
            created_at=utc_now(),
        )
    )

    request_id = new_uuid()
    plan_id = new_uuid()
    now_iso = utc_now_iso()
    with db_session(repo.db_path, immediate=True) as conn:
        conn.execute(
            """
            INSERT INTO revision_requests(
                request_id, base_snapshot_id, request_text_artifact_id,
                target_scope_json, acceptance_json, created_at, status
            )
            VALUES (?, ?, ?, ?, ?, ?, 'planned')
            """,
            (
                request_id,
                base_snapshot_id,
                req_art_id,
                json.dumps({"target_sections": targets, "downstream": sorted(downstream)}),
                json.dumps({"requires_review": True, "requires_exact_hash_approval": True}),
                now_iso,
            ),
        )
        conn.execute(
            """
            INSERT INTO revision_plans(
                plan_id, request_id, base_hash, plan_artifact_id, policy_version_id, dependency_manifest_hash, status
            )
            VALUES (?, ?, ?, ?, ?, ?, 'ready')
            """,
            (
                plan_id,
                request_id,
                str(snap_row["snapshot_hash"]),
                plan_art_id,
                policy_id,
                sha256_json(plan_payload),
            ),
        )

    return {
        "request_id": request_id,
        "plan_id": plan_id,
        "base_snapshot_id": base_snapshot_id,
        "memory_context": memory_ctx.model_dump(mode="json"),
        "plan": plan_payload,
    }


def apply_candidate_revision(
    *,
    project_root: Path,
    repo: ProjectRepository,
    request_id: str,
    revised_section: SectionDocument,
    expected_section_revision_id: str | None = None,
) -> dict[str, Any]:
    """Save targeted revision onto an isolated candidate branch, diff vs base, and create candidate approval."""
    with db_session(repo.db_path) as conn:
        req = conn.execute("SELECT * FROM revision_requests WHERE request_id = ?", (request_id,)).fetchone()
    if req is None:
        raise NotFoundError(f"Revision request '{request_id}' not found", code="revision_request_not_found")
    base_snapshot_id = str(req["base_snapshot_id"])

    save_section_document(
        project_root=project_root,
        repo=repo,
        doc=revised_section,
        author_kind="human",
        expected_revision_id=expected_section_revision_id,
        check_concurrency=expected_section_revision_id is not None,
    )
    branch_name = f"candidate-{request_id[:8]}"
    cand_snap = create_manuscript_snapshot(
        project_root=project_root,
        repo=repo,
        branch_name=branch_name,
        parent_snapshot_id=base_snapshot_id,
        author_kind="human",
    )
    diff = compare_snapshots(
        project_root=project_root,
        repo=repo,
        old_snapshot_id=base_snapshot_id,
        new_snapshot_id=str(cand_snap["snapshot_id"]),
    )
    findings = evaluate_manuscript_findings(project_root=project_root, repo=repo)
    blocking = [f for f in findings if f["severity"] in {"critical", "major"}]
    run_id = repo.ensure_manuscript_run()
    approval = repo.create_or_get_pending_approval(
        run_id=run_id,
        kind=ApprovalKind.REVISION_CANDIDATE,
        target_hash=str(cand_snap["snapshot_hash"]),
    )
    section_detail = load_section_detail(project_root=project_root, repo=repo, section_id=revised_section.section_id)
    return {
        "candidate_snapshot": cand_snap,
        "branch_name": branch_name,
        "diff": diff,
        "blocking_findings_count": len(blocking),
        "approval": approval.model_dump(mode="json"),
        "section_detail": section_detail["rendered_markdown"],
    }


def decide_revision_candidate(
    *,
    project_root: Path,
    repo: ProjectRepository,
    candidate_snapshot_id: str,
    decision: Literal["approved", "rejected"],
    expected_snapshot_hash: str,
    expected_main_head_id: str | None = None,
    note: str | None = None,
) -> ApprovalRecord:
    """Compare-and-swap main branch promotion when exact candidate snapshot hash is approved."""
    with db_session(repo.db_path) as conn:
        snap = conn.execute(
            "SELECT * FROM manuscript_snapshots WHERE snapshot_id = ?",
            (candidate_snapshot_id,),
        ).fetchone()
    if snap is None:
        raise NotFoundError(f"Candidate snapshot '{candidate_snapshot_id}' not found", code="snapshot_not_found")
    if str(snap["snapshot_hash"]) != expected_snapshot_hash:
        raise StaleApprovalError(
            "Candidate snapshot hash does not match expected approval hash.",
            current_target_hash=str(snap["snapshot_hash"]),
        )

    run_id = str(snap["run_id"])
    approval = repo.create_or_get_pending_approval(
        run_id=run_id,
        kind=ApprovalKind.REVISION_CANDIDATE,
        target_hash=str(snap["snapshot_hash"]),
    )
    decided = repo.decide_approval(
        run_id=run_id,
        approval_id=approval.approval_id,
        decision=decision,
        expected_target_hash=expected_snapshot_hash,
        note=note,
    )
    if decision == "approved":
        main_branch = ensure_main_branch(repo)
        with db_session(repo.db_path, immediate=True) as conn:
            cur = conn.execute("SELECT head_snapshot_id FROM manuscript_branches WHERE branch_id = ?", (main_branch["branch_id"],)).fetchone()
            cur_head = str(cur["head_snapshot_id"]) if cur and cur["head_snapshot_id"] else None
            if expected_main_head_id is not None and cur_head != expected_main_head_id:
                raise ConflictError(
                    "Main branch head changed concurrently; cannot promote stale candidate.",
                    code="concurrent_revision_conflict",
                )
            conn.execute(
                "UPDATE manuscript_branches SET head_snapshot_id = ? WHERE branch_id = ?",
                (candidate_snapshot_id, main_branch["branch_id"]),
            )
    reconcile_outbox(project_root=project_root, repo=repo)
    return decided
