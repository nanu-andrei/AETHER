"""Claim verification, contradiction detection, literature matrix synthesis, and contribution gates (STG-10..13)."""

from __future__ import annotations

import json
import re
from typing import Any

from aether.domain.errors import ValidationError
from aether.domain.ids import new_uuid, sha256_json, utc_now_iso
from aether.domain.schemas import ClaimProposal, StrictRecord
from aether.domain.statuses import ApprovalKind
from aether.storage.db import db_session
from aether.storage.repositories import ProjectRepository

_OVERCLAIM_RE = re.compile(
    r"\b(?:first ever|world['’]?s first|proves conclusively|guarantees|universal superiority|state[- ]of[- ]the[- ]art)\b",
    re.IGNORECASE,
)


class StagedClaimResult(StrictRecord):
    claim_id: str
    text: str
    claim_type: str
    verification_state: str
    evidence_ids: tuple[str, ...] = ()
    result_ids: tuple[str, ...] = ()
    contradicting_evidence_ids: tuple[str, ...] = ()
    uncertainty: str | None = None
    rationale: str


class LiteratureMatrixRow(StrictRecord):
    paper_id: str
    title: str
    doi: str | None = None
    year: int | None = None
    venue: str | None = None
    retraction_status: str
    supporting_evidence_ids: tuple[str, ...] = ()
    contradicting_evidence_ids: tuple[str, ...] = ()
    reported_findings: tuple[str, ...] = ()
    limitations_or_gaps: str


class ContributionResult(StrictRecord):
    contribution_id: str
    statement: str
    kind: str
    evidence_ids: tuple[str, ...] = ()
    result_ids: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    confidence: str
    target_hash: str
    approval_id: str | None = None
    status: str


def verify_and_stage_claim(
    *,
    repo: ProjectRepository,
    proposal: ClaimProposal,
) -> StagedClaimResult:
    """Validate span/result provenance and contradiction coverage before registering staged claim."""
    ev_rows = {str(r["evidence_id"]): r for r in repo.list_evidence(limit=500)}
    res_rows = {str(r["result_id"]): r for r in repo.list_experiment_results(limit=500)}

    missing_ev = [eid for eid in proposal.evidence_ids if eid not in ev_rows]
    if missing_ev:
        raise ValidationError(f"Unknown evidence_id(s): {missing_ev}", code="unknown_evidence_id")
    missing_res = [rid for rid in proposal.result_ids if rid not in res_rows]
    if missing_res:
        raise ValidationError(f"Unknown result_id(s): {missing_res}", code="unknown_result_id")

    # Enforce verified span status & check for retracted underlying papers
    for eid in proposal.evidence_ids:
        ev = ev_rows[eid]
        if ev["status"] != "span_verified":
            raise ValidationError(
                f"Evidence '{eid}' has status '{ev['status']}', not 'span_verified'.",
                code="unverified_evidence_span",
            )

    with db_session(repo.db_path) as conn:
        retracted_blocks = conn.execute(
            """
            SELECT e.evidence_id
            FROM evidence e
            JOIN sources s ON s.source_id = e.source_id
            JOIN papers p ON p.paper_id = s.paper_id
            WHERE p.retraction_status = 'retracted' AND p.status = 'retracted_excluded'
            """
        ).fetchall()
    blocked_ev_ids = {str(r["evidence_id"]) for r in retracted_blocks}
    if any(eid in blocked_ev_ids for eid in proposal.evidence_ids):
        raise ValidationError(
            "Claim cites evidence from an excluded retracted paper.",
            code="retracted_evidence_citation",
        )

    # Identify all contradicting evidence in project DB for surfacing/coverage
    all_contradicting = [
        str(eid)
        for eid, row in ev_rows.items()
        if row["relation"] == "contradicts" and row["status"] == "span_verified"
    ]
    unaddressed_contra = [eid for eid in all_contradicting if eid not in proposal.evidence_ids]

    state = "verified"
    reasons: list[str] = []

    if proposal.kind == "literature" and not proposal.evidence_ids:
        state = "unsupported"
        reasons.append("Literature claim lacks verified evidence_id anchors.")
    elif proposal.kind == "original" and not proposal.result_ids:
        state = "unsupported"
        reasons.append("Original claim lacks registered deterministic result_id anchors.")
    elif proposal.kind == "inference" and not (proposal.uncertainty and proposal.uncertainty.strip()):
        state = "qualified"
        reasons.append("Inference claim requires explicit uncertainty/scope qualifier.")

    # Verify synthetic result claims disclose synthetic qualifier or remain qualified
    for rid in proposal.result_ids:
        lims = json.loads(str(res_rows[rid]["limitations_json"]))
        if any("synthetic" in str(lim).lower() for lim in lims) and "synthetic" not in proposal.text.lower():
            if state == "verified":
                state = "qualified"
            reasons.append("Cited experiment result is synthetic; claim flagged for synthetic-scope qualification.")

    if _OVERCLAIM_RE.search(proposal.text):
        state = "rejected"
        reasons.append("Rejected sweeping unverified superlative/causal overclaim.")
    elif state == "verified" and unaddressed_contra:
        state = "contradicted"
        reasons.append(
            f"Project contains {len(unaddressed_contra)} span-verified contradicting evidence item(s) not cited by this claim."
        )

    if not reasons:
        reasons.append("Grounded in span-verified evidence and/or deterministic experiment results.")

    claim_id = new_uuid()
    with db_session(repo.db_path, immediate=True) as conn:
        conn.execute(
            """
            INSERT INTO staged_claims(
                claim_id, text, claim_type, verification_state,
                evidence_ids_json, result_ids_json, contradicting_evidence_ids_json,
                uncertainty, rationale, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                claim_id,
                proposal.text.strip(),
                proposal.kind,
                state,
                json.dumps(list(proposal.evidence_ids)),
                json.dumps(list(proposal.result_ids)),
                json.dumps(all_contradicting),
                proposal.uncertainty,
                " ".join(reasons),
                utc_now_iso(),
            ),
        )

    return StagedClaimResult(
        claim_id=claim_id,
        text=proposal.text.strip(),
        claim_type=proposal.kind,
        verification_state=state,
        evidence_ids=tuple(proposal.evidence_ids),
        result_ids=tuple(proposal.result_ids),
        contradicting_evidence_ids=tuple(all_contradicting),
        uncertainty=proposal.uncertainty,
        rationale=" ".join(reasons),
    )


def build_literature_comparison_matrix(repo: ProjectRepository) -> list[LiteratureMatrixRow]:
    """Build an honest paper comparison matrix marking absent details as 'not_reported'."""
    papers, _ = repo.list_papers(limit=200, offset=0)
    ev_rows = repo.list_evidence(limit=500)
    ev_by_source: dict[str, list[dict[str, Any]]] = {}
    for ev in ev_rows:
        ev_by_source.setdefault(str(ev["source_id"]), []).append(ev)

    matrix: list[LiteratureMatrixRow] = []
    for p in papers:
        if p.status in {"excluded", "retracted_excluded"}:
            continue
        sup_ids: list[str] = []
        con_ids: list[str] = []
        findings: list[str] = []
        for s in p.sources:
            for ev in ev_by_source.get(s.source_id, ()):
                eid = str(ev["evidence_id"])
                if ev["relation"] == "contradicts":
                    con_ids.append(eid)
                else:
                    sup_ids.append(eid)
                findings.append(str(ev["exact_text"])[:220])
        gap = (
            "Full text not yet acquired (abstract/metadata only)"
            if not p.sources
            else ("not_reported" if not findings else f"{len(con_ids)} conflicting span(s) recorded")
        )
        matrix.append(
            LiteratureMatrixRow(
                paper_id=p.paper_id,
                title=p.display_title,
                doi=p.normalized_doi,
                year=p.year,
                venue=p.venue or "not_reported",
                retraction_status=p.retraction_status,
                supporting_evidence_ids=tuple(sup_ids),
                contradicting_evidence_ids=tuple(con_ids),
                reported_findings=tuple(findings[:5]),
                limitations_or_gaps=gap,
            )
        )
    return matrix


def propose_contribution_statement(
    *,
    repo: ProjectRepository,
    statement: str,
    kind: str,
    evidence_ids: list[str],
    result_ids: list[str],
    limitations: list[str],
    confidence: str = "moderate",
    run_id: str | None = None,
) -> ContributionResult:
    """Enforce scientific novelty wording guard and bind human approval to exact contribution hash (STG-13)."""
    cleaned = statement.strip()
    if len(cleaned) < 10:
        raise ValidationError("Contribution statement must be at least 10 characters", code="invalid_contribution")
    if _OVERCLAIM_RE.search(cleaned):
        raise ValidationError(
            "Contribution statement contains prohibited unverified superlative/overclaim language.",
            code="prohibited_novelty_overclaim",
        )
    clean_lims = [lim.strip() for lim in limitations if lim.strip()]
    if not clean_lims:
        raise ValidationError(
            "Contribution statement requires at least one explicit limitation/scope caveat.",
            code="missing_contribution_limitations",
        )
    if not evidence_ids and not result_ids:
        raise ValidationError(
            "Contribution statement must link to verified evidence_ids or deterministic result_ids.",
            code="ungrounded_contribution",
        )

    target_hash = sha256_json(
        {
            "statement": cleaned,
            "kind": kind,
            "evidence_ids": sorted(evidence_ids),
            "result_ids": sorted(result_ids),
            "limitations": clean_lims,
            "confidence": confidence,
        }
    )
    approval_id: str | None = None
    if run_id:
        app_rec = repo.create_or_get_pending_approval(
            run_id=run_id,
            kind=ApprovalKind.CONTRIBUTION_STATEMENT,
            target_hash=target_hash,
        )
        approval_id = app_rec.approval_id

    contrib_id = new_uuid()
    with db_session(repo.db_path, immediate=True) as conn:
        conn.execute(
            """
            INSERT INTO contributions(
                contribution_id, statement, kind, evidence_ids_json, result_ids_json,
                limitations_json, confidence, target_hash, approval_id, status, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'proposed', ?)
            """,
            (
                contrib_id,
                cleaned,
                kind,
                json.dumps(list(evidence_ids)),
                json.dumps(list(result_ids)),
                json.dumps(clean_lims),
                confidence,
                target_hash,
                approval_id,
                utc_now_iso(),
            ),
        )

    return ContributionResult(
        contribution_id=contrib_id,
        statement=cleaned,
        kind=kind,
        evidence_ids=tuple(evidence_ids),
        result_ids=tuple(result_ids),
        limitations=tuple(clean_lims),
        confidence=confidence,
        target_hash=target_hash,
        approval_id=approval_id,
        status="proposed",
    )
