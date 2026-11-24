# AETHER v4.1 reference / chapter 30

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 30. Revision pipeline — improve existing work, never start blindly

### 30.1 Controlled revision workflow

A user may request local editing (tone, clarity, paragraph structure), scientific changes (new evidence, changed interpretation, missing methodology), new experiments, reviewer-response changes or global refinement. Provide direct user feedback in UI and optionally upload a review letter. Extract reviewer comments as untrusted input; an external reviewer does not have authority to bypass evidence or experimental checks.

```mermaid
flowchart TD
    A[Select exact base snapshot and submit revision request] --> B[Recall graph history and evidence]
    B --> C[Classify change and compute dependency closure]
    C --> D[Validate revision plan]
    D --> E{New evidence or experiment required?}
    E -->|Yes| F[Reuse bounded discovery/analysis stages]
    E -->|No| G[Create candidate branch and revise targeted sections]
    F --> G
    G --> H[Diff, claim extraction and independent review]
    H --> I{All current hard gates pass?}
    I -->|No, budget remains| G
    I -->|No, budget exhausted| J[Blocked; human decision]
    I -->|Yes| K[Human review of exact candidate]
    K -->|Approve| L[Compare-and-swap branch head; export approval separate]
    K -->|Reject| M[Preserve prior accepted version]
    L --> N[Persist outcomes; propose evaluated lessons]
    M --> N
```

Always use a new run/thread ID for a new revision request, linked to original run and snapshot; resume the same thread only for interrupted execution. Initial stage-graph state gains `run_kind`, `base_snapshot_id`, `revision_request_id`, `revision_plan_id`, `memory_recall_id`, `policy_version_id`, `candidate_snapshot_id`, `changed_dependency_ids` and bounded iteration counts. Do not store graph contents in LangGraph state. Apply the same checkpointing and quota rules as before. Pin the exact policy for the lifetime of each run; later activation never silently changes an in-progress run.

Revision plan contract: base snapshot/hash, requested changes, immutable user requirements, target section/claim IDs, relevant memory/evidence IDs, affected figures/results/citations/abstract/conclusion, unchanged sections, required rerun stage IDs, validation steps, expected outcome, risk and resource budget. Server determines dependency closure, not the LLM. Pure presentation edits may reuse unchanged analysis artifacts when input fingerprints match, but any changed section is rechecked for claim changes, citation validity, coherence and formatting. New science invalidates affected claims and downstream approvals. If new experiments are necessary and unavailable, produce explicit task/blocker; never manufacture data. Direct export API rejects stale approvals. Show candidate side-by-side and retain originals; accept a candidate only against its exact hash, target branch head and current verification bundle. Concurrent base/head change returns conflict and requires replan. User may reject or cancel without losing accepted work.

### 30.2 Example: CSI research (illustrative, not verified experimental conclusion)

Previous draft says a motion score establishes reliable stationary occupancy detection. A reviewer flags the claim because motionless occupied intervals may look like an empty room. Store this reviewer concern, underlying experiment IDs, dataset provenance, old section revision and verification outcome. On a request to strengthen the methodology, the master retrieves that issue and the evidence chain, not just semantically similar text. It inspects original recordings through approved analysis tools, checks ground-truth intervals and calibration/test separation, retrieves relevant literature and revises the claim only to the extent supported. If stationary occupancy cannot be validated, report a limitation and propose a new controlled experiment. The new version links to the old one and records whether the issue was actually resolved; the abstract and conclusion are revalidated because they may repeat the claim. No invented metrics and no guarantee that commodity-router CSI demonstrates monostatic sensing without confirming topology.

If the review reveals repeated overgeneralization from movement to occupancy, propose a lesson scoped to detection studies: distinguish observable motion, occupancy labels and sensor inference; require verified ground truth before an occupancy-performance claim. This should be evaluated against positive and negative examples, not treated as a new scientific result.
