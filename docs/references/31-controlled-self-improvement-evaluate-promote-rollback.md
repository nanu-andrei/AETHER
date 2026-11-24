# AETHER v4.1 reference / chapter 31

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 31. Controlled self-improvement — evaluate, promote, rollback

### 31.1 Learning model and non-negotiable guardrails

AETHER must improve its workflow judgment through experience without autonomous code rewriting. The application may propose changes to search strategy, routing choices among already permitted routes, bounded retrieval counts, query decomposition, prompt addenda, stage-specific review checklists, prioritization of known error categories and model selection among user-approved free models. No LLM-generated arbitrary executable code, new permissions, new external destinations, network scope, modified validation thresholds, bypassed human review, altered source eligibility, relaxed citation rules, modified release tests, edited immutable stage instructions or automatic paid fallback. Base guardrails and evaluation fixtures are protected application assets. The master can read and propose, not approve its own policies.

Store typed feedback as scientific correction, unsupported claim, citation problem, retrieval miss, experimental issue, writing preference, tool failure, cost/quota, usability or policy issue. A stylistic preference cannot become a scientific constraint. A single reviewer or model score is a signal, not a fact. Distinguish verified outcome, explicit author preference, anecdotal observation, unresolved criticism and rejected candidate. Supersede old lessons with new version IDs; do not overwrite history.

```mermaid
flowchart LR
    A[Run and review outcomes] --> B[Candidate lesson]
    B --> C[Scope and provenance check]
    C --> D[Candidate policy diff]
    D --> E[Replay frozen baseline vs candidate]
    E --> F{Hard gates + measured benefit?}
    F -->|No / inconclusive| G[Reject or keep pending]
    F -->|Yes| H[Human approval]
    H --> I[Versioned active policy]
    I --> J[Future run pinned to version]
    J --> A
    I --> K[Rollback to prior safe version]
```

Lesson lifecycle: `proposed → validated → evaluating → eligible → approved → active → superseded/revoked/expired`, with explicit `rejected` and `blocked` transitions. Only human-approved exact version with successful current evaluation can activate; decisions append an activation event. Feedback provenance and applicability must be present. No silent learning from a rejected draft or malicious source. Human may revoke a lesson, expire it or edit a candidate; a change creates a new version and invalidates old evaluation and approval. Existing runs pinned to revoked unsafe policy must pause at next safe checkpoint and require explicit migration/replan; do not silently continue a known-unsafe configuration.

### 31.2 Safe policy example

```yaml
policy_version: pv-example-002
parent: pv-example-001
scope: project
# illustrative candidate; not an active or measured policy
retrieval:
  dense_candidates: 40
  lexical_candidates: 30
  final_chunks: 10
  query_expansion: decompose_by_method_and_limitations
review:
  additional_checklists:
    - distinguish_motion_from_occupancy
routing:
  repeated_retrieval_miss: expand_query_then_search_more
provenance:
  lesson_versions: [lv-example-001]
  evaluation_id: null
  approval_id: null
```

Use strict Pydantic models (`extra='forbid'`) with finite enum choices and bounds, e.g. dense and lexical counts 10–60, final chunks 5–12, max three retrieval rounds, approved routes only. Treat prompt addenda as data-limited procedural suggestions with length and content checks and human review, subordinate to immutable instructions; prefer allowlisted checklist IDs and strategy enums. No arbitrary YAML keys, file paths, scripts or model-created tool permission changes. Server diff policy against immutable baseline and reject any forbidden field before evaluation. Version activation uses optimistic locking against current parent policy; rollback is explicit, audited and must target a previously validated compatible version with current immutable guardrails. Policy changes do not rewrite existing manuscript, approvals or experiments.

### 31.3 Evaluation protocol (mandatory before promotion)

Create a versioned fixture suite from manually labeled retrieval questions, claim/evidence pairs (including contradictions, wrong-source and withdrawn papers), past revision failures, numeric result checks, known legitimate changes, feedback ambiguity and injected instructions. Separate development examples from held-out evaluation; freeze fixture hashes, expected outcomes, hard-gate tests and scoring before comparing candidate. Do not let candidate see holdout labels in prompts. Run baseline and candidate on identical input artifacts, model configuration, seed where supported, quotas and resource budgets; record model exact version, retrieval index generation, skill hash and request cache provenance. LLM outputs are nondeterministic; repeat paired trials (initially three when quota permits), report dispersion, sample count, confidence/uncertainty and blocked tests. No assumption that a higher self-rating means improvement.

| Metric | Promotion requirement |
|---|---|
| Critical scientific/security guardrails | All pass, zero unresolved critical errors, zero unauthorized actions; absolute gate |
| Citation and source lineage | No regression; every cited span resolvable, no fabricated references |
| Numeric fidelity and reproducibility | No regression; all reported metrics match actual analysis outputs |
| Retrieval quality | Recall@10 and precision/evidence relevance on held-out data; compare baseline and candidate |
| Revision quality | Issue resolution recall, repeat issue rate, new critical issues, preservation of accepted facts |
| Planning quality | Correct route/impact decisions against labeled fixtures, unnecessary reruns, missed dependencies |
| Operational reliability | Successful resume/replay, no duplicate events or unsafe quota handling |
| Resource impact | Record requests, tokens, runtime, peak RAM; bounded overhead under configured budget |
| Human judgment | Inspect representative before/after examples and explicitly approve exact candidate hash |

Predeclare improvement criterion per lesson: for initial retrieval experiment, candidate Recall@10 improves by at least 5 percentage points on held-out questions with no material drop in precision or other mandatory metrics; require at least 30 labeled questions and report paired uncertainty. For revision routing, use at least 20 labeled scenarios and a predeclared meaningful gain with no missed required dependency. If too little evidence, quota is exhausted, results are noisy or baseline is already at ceiling, mark inconclusive and retain current policy. Different task families may require distinct metric sets. Never lower earlier release thresholds based on learning. Avoid repeatedly tuning to the same holdout; refresh evaluation suite under human control. Do not treat user approval alone as evidence of factual accuracy. Use deterministic test providers for fixture mechanics, and authorized real Gemini replay for live claims; distinguish reports.

```python
# Pure decision core; validate actual metric artifacts, signatures/hashes, sample sizes,
# held-out independence and approval scope outside this function before activation.
from dataclasses import dataclass

@dataclass(frozen=True)
class CandidateAssessment:
    hard_gates_pass: bool
    paired_cases: int
    minimum_cases: int
    required_metrics_non_regressed: bool
    predeclared_gain_met: bool
    uncertainty_acceptable: bool
    within_resource_budget: bool
    live_checks_pass: bool

def eligible(a: CandidateAssessment) -> bool:
    return (a.hard_gates_pass and a.paired_cases >= a.minimum_cases > 0
            and a.required_metrics_non_regressed and a.predeclared_gain_met
            and a.uncertainty_acceptable and a.within_resource_budget
            and a.live_checks_pass)
```

After eligibility, separate approval and policy activation service revalidates candidate hash, parent/current policy, evidence freshness and permission. Do not use `eligible()` alone to activate. Reevaluate active policies when relevant model, index, source corpus, guardrail version or benchmark changes materially. Track observed performance across later runs; if regressions appear, flag candidate for human review and pause unsafe use. Support safe rollback to a previous evaluated version. No unlimited autonomous trial loops: one candidate per retrospective by default, max three evaluations per explicit tuning request, shared Gemini free-tier quota and cancellation. Learning may be deferred if not enough evidence, but revision provenance must still persist. A revision can succeed without a policy promotion.
