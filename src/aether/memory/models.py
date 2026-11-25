"""Strict Pydantic v2 contracts for Mnemosyne graph memory, revisions, lessons, and policy evolution."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from aether.domain.schemas import StrictRecord

NodeType = Literal[
    "ManuscriptSnapshot",
    "SectionRevision",
    "Claim",
    "RevisionRequest",
    "RevisionPlan",
    "Paper",
    "SourceVersion",
    "EvidenceSpan",
    "Result",
    "Figure",
    "ReviewIssue",
    "Feedback",
    "Decision",
    "Approval",
    "LessonVersion",
    "PolicyVersion",
    "Evaluation",
]

EdgeType = Literal[
    "PARENT_OF",
    "CONTAINS_REVISION",
    "ASSERTS",
    "SUPPORTED_BY",
    "CONTRADICTED_BY",
    "USES_RESULT",
    "AFFECTS",
    "FLAGS",
    "RESOLVED_IN",
    "FEEDBACK_ON",
    "LEARNED_FROM",
    "PROPOSES",
    "EVALUATES",
    "AUTHORIZES",
]

EDGE_ENDPOINT_RULES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "PARENT_OF": (
        ("ManuscriptSnapshot", "SectionRevision", "PolicyVersion", "LessonVersion"),
        ("ManuscriptSnapshot", "SectionRevision", "PolicyVersion", "LessonVersion"),
    ),
    "CONTAINS_REVISION": (("ManuscriptSnapshot",), ("SectionRevision",)),
    "ASSERTS": (("SectionRevision",), ("Claim",)),
    "SUPPORTED_BY": (("Claim",), ("EvidenceSpan",)),
    "CONTRADICTED_BY": (("Claim",), ("EvidenceSpan",)),
    "USES_RESULT": (("Claim",), ("Result",)),
    "AFFECTS": (("RevisionPlan",), ("SectionRevision", "Claim")),
    "FLAGS": (("ReviewIssue",), ("Claim", "SectionRevision")),
    "RESOLVED_IN": (("ReviewIssue",), ("SectionRevision",)),
    "FEEDBACK_ON": (("Feedback",), ("ManuscriptSnapshot", "SectionRevision", "ReviewIssue", "Decision")),
    "LEARNED_FROM": (("LessonVersion",), ("Feedback", "ReviewIssue", "Decision", "Evaluation")),
    "PROPOSES": (("LessonVersion",), ("PolicyVersion",)),
    "EVALUATES": (("Evaluation",), ("PolicyVersion",)),
    "AUTHORIZES": (("Approval",), ("ManuscriptSnapshot", "PolicyVersion", "LessonVersion")),
}


class GraphNodeRecord(StrictRecord):
    node_id: str
    node_type: NodeType
    project_id: str
    canonical_version: int = Field(ge=1, default=1)
    label: str
    status: str = "active"
    summary: dict[str, Any] = Field(default_factory=dict)


class GraphEdgeRecord(StrictRecord):
    edge_id: str
    edge_type: EdgeType
    from_id: str
    from_type: NodeType
    to_id: str
    to_type: NodeType
    event_seq: int = Field(ge=0, default=0)
    status: str = "active"
    props: dict[str, Any] = Field(default_factory=dict)


class MemoryContext(StrictRecord):
    project_id: str
    base_snapshot_hash: str | None = None
    policy_version_id: str
    graph_generation_id: str
    projected_through: int = Field(ge=0)
    backend_kind: Literal["ladybug", "sqlite_adjacency"]
    status: Literal["ready", "no_prior_history", "blocked"]
    verified_evidence_ids: tuple[str, ...] = ()
    relevant_issue_ids: tuple[str, ...] = ()
    conflicting_evidence_ids: tuple[str, ...] = ()
    prior_decision_ids: tuple[str, ...] = ()
    approved_lesson_version_ids: tuple[str, ...] = ()
    historical_rejected_claim_ids: tuple[str, ...] = ()
    excluded_ids_and_reasons: tuple[tuple[str, str], ...] = ()
    graph_paths: tuple[dict[str, Any], ...] = ()
    truncated: bool = False


class PolicyConfigSpec(BaseModel):
    """Strictly bounded procedural configuration (never allows arbitrary code, URLs, or threshold weakening)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    dense_candidates: int = Field(default=25, ge=10, le=60)
    lexical_candidates: int = Field(default=25, ge=10, le=60)
    final_chunks: int = Field(default=8, ge=5, le=12)
    max_retrieval_rounds: int = Field(default=2, ge=1, le=3)
    query_expansion: Literal["none", "decompose_by_method_and_limitations"] = "none"
    review_checklists: tuple[
        Literal[
            "distinguish_motion_from_occupancy",
            "verify_synthetic_disclosure",
            "require_limitation_block",
        ],
        ...,
    ] = ("verify_synthetic_disclosure", "require_limitation_block")
    prompt_addendum: str | None = Field(default=None, max_length=400)


class CandidateAssessment(StrictRecord):
    hard_gates_pass: bool
    paired_cases: int = Field(ge=0)
    minimum_cases: int = Field(ge=1)
    required_metrics_non_regressed: bool
    predeclared_gain_met: bool
    uncertainty_acceptable: bool
    within_resource_budget: bool
    live_checks_pass: bool = True

    def is_eligible(self) -> bool:
        return (
            self.hard_gates_pass
            and self.paired_cases >= self.minimum_cases > 0
            and self.required_metrics_non_regressed
            and self.predeclared_gain_met
            and self.uncertainty_acceptable
            and self.within_resource_budget
            and self.live_checks_pass
        )
