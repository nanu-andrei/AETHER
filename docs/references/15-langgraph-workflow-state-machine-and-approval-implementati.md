# AETHER v4.1 reference / chapter 15

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 15. LangGraph workflow, state machine and approval implementation

### 15.1 Graph topology

```mermaid
flowchart TD
  START([Start or resume]) --> S01[01 Workspace]
  S01 --> S02[02 Original research ingestion]
  S02 --> S03[03 Research plan]
  S03 --> S04[04 Search strategy]
  S04 --> S05[05 Discovery]
  S05 --> S06[06 Screening]
  S06 --> S07[07 Acquisition]
  S07 --> S08[08 Parsing]
  S08 --> S09[09 Indexing]
  S09 --> S10[10 Evidence extraction]
  S10 --> S11[11 Literature synthesis]
  S11 --> S12[12 Experiment analysis]
  S12 --> S13[13 Contributions]
  S13 --> G1{Contribution and scope approval}
  G1 -->|approved| S14[14 Outline]
  G1 -->|changes requested| S13
  S14 --> S15[15 Writing]
  S15 --> S16[16 Figures and references]
  S16 --> S17[17 Review]
  S17 --> S18[18 Verification]
  S18 --> S19[19 Revision decision]
  S19 -->|revise bounded| S15
  S19 -->|missing literature| S04
  S19 -->|missing experiment analysis| S12
  S19 -->|blocked or exhausted| BLOCKED[Human resolution or draft report]
  S19 -->|all hard gates pass| G2{Final approval}
  G2 -->|approved current hash| S20[20 Export]
  G2 -->|changes requested| S15
  S20 --> END([Complete])
```

Additional generic gates (not extra skills): preflight external-data consent before any external LLM use; selected-paper missing/ambiguity review after discovery/acquisition; extraction quality review before indexing; analysis approval before running recipes on sensitive/uncertain data; final approval only if verification passes. Each stage can route through a generic `hold` node on quota, cancellation, invalid input, transient exhausted, stale data or blocked dependency; hold records durable reason and either interrupts for user action or terminates current attempt as resumable. Graph must not proceed from a blocked/failed stage into downstream work. Any jump backward invalidates dependent artifacts. Keep independent budget counters for retrieval attempts, stage attempts, revision cycles, discovery expansions and total stage transitions. User-driven changes are bounded per run too; when exhausted, create a new run/revision, do not reset counters invisibly.

### 15.2 Reference graph implementation

The following demonstrates the **control pattern**, not all twenty handlers. Implement all named services, stage-specific routes and gates above before acceptance. Use ordinary synchronous stage nodes inside a worker process; the API event loop never performs heavy work. A node that invokes a Deep Agent returns validated artifact refs; deterministic nodes use the same adapter.

```python
# src/aether/workflow/graph.py
from typing import Literal, TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt, Command
from langgraph.checkpoint.sqlite import SqliteSaver

class GraphState(TypedDict):
    project_id: str
    run_id: str
    current_stage: str
    outcome: str
    artifact_ids: dict[str, str]
    transition_count: int
    next_route: str
    revision_count: int
    approval_request_id: str | None

# Illustrative four-node slice; extend via an explicit, tested stage registry.
def compile_slice(services, saver):
    def parse(s: GraphState):
        result = services.run_stage('document-parsing', s)
        return services.state_patch(s, result)  # merges artifact IDs; no side effects in router

    def index(s: GraphState):
        return services.state_patch(s, services.run_stage('rag-indexing', s))

    def verify(s: GraphState):
        return services.state_patch(s, services.run_stage('citation-verification', s))

    def approval(s: GraphState) -> Command[Literal['export', 'hold']]:
        # The approval request must have been created idempotently in the prior node.
        req = services.get_approval(s['approval_request_id'])
        decision = interrupt({'approval_id': req.id, 'target_hash': req.target_hash,
                              'kind': req.kind})
        # Node starts again after resume. Validation is read-only/idempotent.
        # Resume payload is only a decision ID; fetch committed server-side record.
        ok = services.validate_committed_decision(req, decision, s)
        return Command(goto='export' if ok else 'hold')

    def export(s: GraphState):
        # Repeat all hard gates at actual export, not merely on entering this node.
        return services.state_patch(s, services.run_stage('paper-export', s))

    def hold(s: GraphState):
        # Pure gate: no non-idempotent effects before interrupt.
        response = interrupt(services.public_blocker(s))
        # Implementation validates server-side resolution, increments bounded attempt
        # counters and routes to the failed/stale stage. Slice ends safely instead.
        return {'outcome': 'needs_resolution'}

    builder = StateGraph(GraphState)
    for name, fn in [('parse', parse), ('index', index), ('verify', verify),
                     ('approval', approval), ('export', export), ('hold', hold)]:
        builder.add_node(name, fn)
    builder.add_edge(START, 'parse')
    for source, target in [('parse', 'index'), ('index', 'verify'), ('verify', 'approval')]:
        builder.add_conditional_edges(source,
            lambda s: 'ok' if s['outcome'] == 'succeeded' else 'blocked',
            {'ok': target, 'blocked': 'hold'})
    builder.add_edge('hold', END)
    builder.add_edge('export', END)
    return builder.compile(checkpointer=saver)

# Worker entry, stable thread per run, keep checkpointer context alive for invocation.
def execute_slice(db_path, initial_state, services, resume_payload=None, retry_checkpoint=False):
    cfg = {'configurable': {'thread_id': initial_state['run_id']}, 'recursion_limit': 200}
    with SqliteSaver.from_conn_string(str(db_path)) as saver:
        graph = compile_slice(services, saver)
        payload = (Command(resume=resume_payload) if resume_payload is not None else
                   None if retry_checkpoint else initial_state)
        return graph.invoke(payload, config=cfg)
```

Production graph includes all stages. Store checkpoint metadata and graph version; do not change topology for a running checkpoint without migration or explicit restart. `Command(resume=...)` answers an interrupt; `invoke(None, config=...)` resumes a persisted failed/pending execution without inventing a new user message. Check pinned LangGraph behavior with tests. A stage runner's returned failure must lead to a hold/retry route (including export failure); do not mark completed on reaching END alone. Use explicit transition map, not dynamic arbitrary string from LLM. Map route reason to authorized destination. Conditional edges must be pure. Any side effects before `interrupt` can repeat when it resumes; put writes in prior committed node or use idempotent keys. Never catch `GraphInterrupt` in a broad exception handler. Stream state updates to event translator, but durable events arise from committed application transitions.

### 15.3 Stage executor algorithm and approvals

`run_stage(stage, state)`:

- Obtain immutable inputs and `fingerprint`. Acquire worker/project lock, check budget/cancellation, consent and required previous stage state. If a validated successful attempt with exact fingerprint exists and artifacts are intact, return its outputs (and record `reused` event).
- Create attempt and `stage.started` event in one transaction. Read skill version. Run bounded deterministic handler or scoped agent; catch classified exceptions, never leak raw key/PII. Save candidate artifact(s) into scratch/content store. Validate schema, references, source hashes, and stage-specific acceptance tests. A `needs_review` result is not success.
- Commit artifact manifest, dependencies, domain changes, stage outcome and event in one transaction. Update state with IDs only. Checkpoint graph. If graph checkpoint is missing after DB commit, replay same fingerprint and reuse committed outcome. Checkpoint can never cause duplicate publication.
- On quota, provider outage, missing input or invalid artifact, preserve completed work, record blocker and safe resume target. Mark unsuccessful attempt, not upstream artifacts. On cancellation, stop at boundary; don't loop retry. Stage retries and invalidation must be persisted and visible.

Approval kinds: `external_data_scope`, `missing_selected_paper_waiver`, `extraction_quality`, `analysis_plan`, `contribution_statement`, `final_manuscript`. Requests store title, rationale, evidence/source/section IDs, exact hash, required human actions, unresolved warning IDs and status. UI sends `{approval_id, decision, expected_target_hash, note}`. Server verifies current target hash and pending status in a transaction. Stale request → HTTP 409 with new current hash, no approval applied. Rejection → safe edit/replan or pause. Approval cannot waive fabricated citations or non-existent metrics; may waive unavailable selected paper only if clearly disclosed and not cited as full text. Final export service re-evaluates hard gates and fresh hash every time, including CLI path and user-triggered re-export. User can export an **unverified draft** with issues report and clear DRAFT labeling, but not bypass final gates.
