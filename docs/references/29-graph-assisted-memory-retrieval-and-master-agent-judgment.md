# AETHER v4.1 reference / chapter 29

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 29. Graph-assisted memory retrieval and master-agent judgment

### 29.1 Memory classes and retrieval algorithm

- Semantic memory: vetted research concepts, evidence, verified experimental results and explicit author preferences. Scientific facts always resolve to canonical source spans or results.
- Episodic memory: previous requests, draft revisions, tool failures, review findings, applied fixes, outcomes and user decisions. A historical decision may be wrong.
- Procedural memory: approved, scoped lessons about how to execute tasks (e.g. which retrieval route improved recall). Never elevate retrieved text to a system instruction. Only compiled, validated policy settings can affect runtime behavior.
- Negative memory: rejected claims, invalid sources, unsuccessful hypotheses and prior failed fixes, with reasons. Use to avoid repeats and surface relevant counterevidence, not to universally suppress new evidence.

For each research run and every revision start, build a `MemoryContext` before the supervisor proposes a plan. Mandatory triggers: run initialization, revision request, planning/search strategy, writing, review, post-verification retrospective and any repeated failure category. Stage adapters can request targeted recall, but cannot disable mandatory recall. First run with empty graph is valid; persist `no_prior_history`, not a fabricated memory.

1. Resolve project, branch, base snapshot hash, stage, task category, user authorization and active pinned policy version. Construct exact lookup IDs from targeted sections/claims/issues.
2. Traverse exact ancestry and relevant dependencies first: current claims, unresolved issues, conflicting sources, prior changes, approval status and relevant reviewer decisions. This path cannot be outranked by semantic similarity.
3. Search project-only memory summaries via existing dense/lexical retrieval. Create a dedicated `memory_summaries` logical Qdrant collection/FTS table (same worker, same model cache, new generation metadata). Candidate records include entity type, canonical ID/hash, snapshot/run, lifecycle, source type, expiry, approval state. Exclude unauthorized cross-project and revoked content.
4. Fuse semantic and lexical candidates using existing RRF. Expand relevant candidates through graph relationships, rerank, remove duplicates by canonical identity, preserve both supporting and conflicting evidence. Use bounded context budgets and diversity by source/issue, not graph centrality as truth.
5. Hydrate candidates from authoritative SQLite/artifacts. Recheck source integrity, exact span, freshness, consent and validity. Retrieve up-to-date RAG evidence if history is stale, incomplete or contradicted. Lessons apply only when explicitly approved, active, in scope and not expired.
6. Return typed evidence, historical issues and active lessons separately. Include selected IDs, excluded candidates/reasons, source citations/locators, graph paths, truncation, data generation and policy version. Store exact recall manifest for reproducibility; do not persist secrets or hidden reasoning.
7. If memory cannot be read/reconciled, show precise blocker and retry/repair; do not silently make a fresh revision based on incomplete history. User may create a separate fresh research run, not bypass required historical revision checks.

```python
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

class MemoryContext(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    project_id: str
    base_snapshot_hash: str | None
    policy_version_id: str
    graph_generation_id: str
    projected_through: int = Field(ge=0)
    status: Literal["ready", "no_prior_history", "blocked"]
    verified_evidence_ids: tuple[str, ...] = ()
    relevant_issue_ids: tuple[str, ...] = ()
    conflicting_evidence_ids: tuple[str, ...] = ()
    prior_decision_ids: tuple[str, ...] = ()
    approved_lesson_version_ids: tuple[str, ...] = ()
    historical_rejected_claim_ids: tuple[str, ...] = ()
    excluded_ids_and_reasons: tuple[tuple[str, str], ...] = ()
    truncated: bool = False
```

Default retrieval limits: 20 semantic + 20 lexical candidates, top 10 memory summaries after fusion/rerank, all relevant critical unresolved issue IDs (paginate, never truncate away a blocking issue), maximum 8k memory-context tokens per ordinary stage, separate source-evidence budget. Larger critical issue sets split into tasks. The supervisor receives a compact structured package and can inspect exact graph paths via bounded tools. Track memory hit rates, evidence recall, irrelevant memories, stale exclusions, latency and usefulness. Store no arbitrary generated rationale as authoritative truth.

### 29.2 New scoped tools (append to section 6 registry and implementation/test mapping)

| Tool | Caller / contract |
|---|---|
| get_memory_context | Supervisor/planner/writer/reviewer; validated recall by project/run/base/stage |
| find_prior_revisions | Supervisor/revision planner; exact ancestry and branch metadata |
| search_research_memory | Scoped read-only hybrid search, canonical IDs + status + locators |
| traverse_claim_lineage | Read-only bounded query, claim → evidence → source + prior review |
| get_revision_diff | Read immutable snapshot comparison and changed dependency IDs |
| find_recurring_issues | Retrieve scoped historical issues with severity, outcome, count and denominator |
| trace_revision_impact | Deterministic downstream dependency closure and affected approvals |
| get_applicable_lessons | Return active approved scoped lessons only, with provenance |
| propose_revision_plan | Structured candidate; server validates targets, base hash and route |
| propose_lesson | Structured candidate, never active automatically |
| propose_policy_candidate | Allowlisted parameter changes, never system/guardrail edits |
| compare_policy_evaluation | Read baseline/candidate actual results and guardrail outcomes |
| request_memory_review | Queue human feedback/approval request bound to exact hash |

Graph persistence, rebuilding, activation, approval, credential handling and policy rollback are privileged application operations, not unrestricted agent tools. Each tool must have Pydantic inputs/outputs, scope enforcement in code, timeouts, audit events, typed errors, happy/failure/isolation tests. Master agent sees relevant tool descriptions but cannot write Cypher or invoke arbitrary tools.
