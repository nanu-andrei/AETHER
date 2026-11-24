# AETHER v4.1 reference / chapter 28

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 28. AETHER Mnemosyne — longitudinal knowledge graph (mandatory)

**Revision 4.0 extension.** The research pipeline must remember what it did, why it did it, what failed, what the user corrected, what evidence justified each manuscript claim, and what subsequently improved. A new revision must not be treated as a blank research project. Chapters 28–35 are normative and extend all earlier stage contracts, APIs, release checks and UI requirements. The twenty original scientific stages retain their stable IDs; add three mandatory auxiliary runtime skills (memory recall, revision planning, and improvement learning), alongside the existing release-verification skill. Total: 20 scientific stage skills + 3 longitudinal-memory skills + 1 development release skill = 24. Memory operations are mandatory hooks and revision subgraphs, not optional tools a supervisor may forget to call. The earlier eight screens remain; add a ninth screen, Mnemosyne, and integrate memory into the existing screens. The original scientific guardrails are never relaxed by memory or feedback.

### 28.1 Architectural decision

Use **LadybugDB (embedded Cypher property graph)** as the machine-queryable graph engine. Use SQLite as the authoritative transactional event/domain store, existing Qdrant as the semantic index, and an optional Obsidian-compatible Markdown vault as a transparent human-readable projection. This is not an Obsidian plugin, not a cloud knowledge graph, and not a second autonomous source of truth. Obsidian installation, sync, paid services, Neo4j server and Docker are not required. The graph feature must work without Obsidian installed.

LadybugDB supports local on-disk databases and a Python client. Install the `ladybug` distribution, use `import ladybug as lb`, pin a tested stable release with a Windows x64 CPython 3.12 wheel and record the binary/version/license in dependency and release manifests. Do not use an untested nightly. Validate the wheel in the clean-install profile before declaring release ready. If the library is unavailable, report a capability blocker, keep canonical data intact, and allow read-only history/ordinary project browsing; do not pretend a missing graph is a healthy graph. A separately implemented SQLite adjacency/recursive-CTE backend is an acceptable explicit fallback only if it passes the same graph traversal, provenance, revision, fault recovery and performance contracts; never silently substitute a dummy implementation. The preferred delivery remains the real embedded engine.

| Layer | Authority | Responsibility |
|---|---|---|
| SQLite + immutable artifacts | Canonical | Draft versions, claims, evidence, review decisions, run history, feedback, policy versions, evaluation reports, event outbox |
| LadybugDB | Rebuildable graph projection | Relationship traversal, impact analysis, revision ancestry, evidence lineage, recurring failure patterns |
| Qdrant / SQLite FTS | Rebuildable semantic/lexical projections | Find related passages, previous corrections, experiments, decisions and relevant lessons by meaning |
| LangGraph checkpoint | Execution control | Resume a specific run; not the long-term research memory |
| Obsidian vault | Optional generated view | Readable notes, backlinks, links to versioned sources and review history |
| Gemini | Reasoning only | Propose evidence-grounded revisions and improvement candidates, never silently rewrite canonical history |

```mermaid
flowchart TD
    U[User revision request] --> O[Master agent / LangGraph revision subgraph]
    O --> R[Mandatory graph-assisted memory recall]
    R --> Q[Qdrant and FTS candidate search]
    R --> G[LadybugDB bounded relationship traversal]
    Q --> E[Canonical hydration and evidence validation]
    G --> E
    E --> P[Revision plan and impact analysis]
    P --> W[Scoped draft revision]
    W --> V[Independent verification and human approval]
    V --> S[SQLite domain transaction and outbox]
    S --> G
    S --> Q
    S --> B[Optional Obsidian vault]
    V --> L[Learning candidate and regression evaluation]
    L --> H[Human-approved versioned policy activation]
    H --> O
```

Memory is explicit external state, not retraining Gemini, fine-tuning, hidden chain-of-thought storage, or a guarantee of continual improvement. Persist concise decision summaries with inputs, alternatives, reasons, cited evidence, confidence and outcomes; do not request or store hidden reasoning traces. Improvement means measured, reversible changes to retrieval, planning and approved procedural policies. If a revision is worse, reject it; if an evaluation is inconclusive, preserve the current policy.

### 28.2 Storage and module additions

```text
src/aether/memory/
  models.py                 # typed graph records, recall and policy contracts
  repository.py             # canonical SQLite memory writes
  graph_store.py            # protocol; Ladybug implementation
  graph_schema.py           # versioned DDL + relationship allowlist
  projection.py             # idempotent outbox consumer and generation builds
  queries.py                # fixed parameterized Cypher templates
  recall.py                 # graph + dense + lexical retrieval and hydration
  revision_plan.py          # impact analysis, immutable revision plan
  lineage.py                # snapshot ancestry, comparison and branching
  lessons.py                # feedback classification and scoped lesson proposals
  evaluation.py             # baseline/candidate replay and safety checks
  policy_registry.py        # approved versions, activation, rollback
  vault.py                  # optional Markdown export, no runtime plugin dependency
  diagnostics.py            # graph integrity, projection lag and repair
skills/
  research-memory-recall/SKILL.md
  revision-planning/SKILL.md
  iterative-improvement/SKILL.md
projects/<project_id>/
  memory/
    graph/                  # active and staging graph generations
    snapshots/              # immutable manifest/diff artifacts by ID
    evaluations/            # frozen evaluation results and policy diffs
    vault/                  # generated Markdown (opt-in)
    user_notes/             # preserved author notes, never overwritten
```

Store a separate graph for each project, physically isolated like the existing retrieval index. Do not rely solely on a project property filter. Shared cross-project memory is disabled by default; the only possible global learning is opt-in, human-reviewed, sanitized procedural lessons with no research text, unpublished results, source excerpts, user identity, raw paths or project identifiers. Never automatically retrieve another project's graph or vector collection. Cross-project import uses an explicit preview, user approval, scope and provenance. No raw research or review notes may be sent to Gemini without the existing consent check; redact before any allowed transmission and retain data locally otherwise.

### 28.3 Canonical event and memory schema

Extend section 13 SQLite migrations; enforce foreign keys, uniqueness, state transition validation, transactional writes and immutable versions. Existing `section_revisions`, `claims`, `evidence`, `results`, `review_issues`, `approvals`, `runs`, `stage_attempts` and `artifacts` are reused, not duplicated into competing canonical tables.

| New table | Essential columns and invariants |
|---|---|
| manuscript_snapshots | snapshot_id PK, parent_snapshot_id FK nullable, branch_id, ordered_section_revision_manifest_artifact_id FK, snapshot_hash UNIQUE, run_id FK, created_at, author_kind; immutable |
| manuscript_branches | branch_id PK, base_snapshot_id FK, head_snapshot_id FK, name, status; head update via compare-and-swap |
| revision_requests | request_id PK, base_snapshot_id FK, request_text_artifact_id, target_scope_json, acceptance_json, created_at, status; user text treated as untrusted instructions subject to guards |
| revision_plans | plan_id PK, request_id FK, base_hash, plan_artifact_id, policy_version_id FK, dependency_manifest_hash, status |
| revision_diffs | diff_id PK, old_snapshot_id FK, new_snapshot_id FK, artifact_id FK, changed_claim_ids_json, resolved_issue_ids_json, new_issue_ids_json |
| feedback_records | feedback_id PK, target_kind, target_id, author_kind, feedback_artifact_id, category, decision, timestamp, source_hash; typed target validator, no anonymous authority elevation |
| decision_records | decision_id PK, run_id FK, attempt_id FK nullable, policy_version_id FK, input_manifest_hash, decision_artifact_id, outcome_artifact_id nullable |
| lessons | lesson_id PK, scope, task_family, category, provenance_manifest_id, created_at; stable identity |
| lesson_versions | lesson_version_id PK, lesson_id FK, parent_id FK nullable, content_artifact_id, status, applicability_json, risk, expiry_at nullable, evaluation_id nullable; immutable content |
| policy_versions | policy_version_id PK, parent_id FK nullable, config_artifact_id, skill_manifest_hash, policy_hash UNIQUE, approval_id nullable, state, created_at; immutable content |
| policy_activations | activation_id PK, scope, previous_version_id, new_version_id, approval_id, evaluation_id, actor, timestamp; append only |
| improvement_evaluations | evaluation_id PK, baseline_policy_id, candidate_policy_id, fixture_manifest_hash, metrics_artifact_id, hard_gate_report_id, verdict, environment_hash |
| memory_outbox | event_seq INTEGER PRIMARY KEY AUTOINCREMENT, event_id UNIQUE, aggregate_type, aggregate_id, operation, canonical_version, payload_artifact_id, created_at |
| memory_generations | generation_id PK, schema_version, projector_version, highwater_seq, manifest_hash, status, created_at |
| memory_recalls | recall_id PK, run_id FK, request_id nullable, snapshot_hash, generation_id, highwater_seq, policy_version_id, query_hash, result_manifest_id, created_at |

A manuscript snapshot references the exact ordered set of section revision hashes plus citation registry, figure/table manifests and relevant verification versions. Its immutable hash uses canonical JSON with sorted keys, explicit order for sections, stable UTF-8 and no non-finite numbers. The current branch head and publication approval are distinct: creating a candidate must never overwrite the published/approved version. Branching from a historical draft is supported. Merging is optional but if implemented must require explicit conflict resolution and full dependency revalidation; never silently merge divergent scientific claims.

### 28.4 Graph model: typed nodes and relationships

Use explicit typed node tables with primary keys. Every node has a canonical ID, project ID, canonical hash/version or event sequence, display label and current validity/status where relevant. Store full texts and numeric values in SQLite/artifacts; graph may contain compact safe summaries and IDs but cannot certify scientific evidence. Each edge has a deterministic identity from relationship type, endpoint IDs and semantic discriminator (e.g. evidence relation/issue ID), source record ID, source version, creation event sequence and validity. Historical edges remain traceable; revoked/invalid facts are excluded from active evidence recall but may appear in history labeled as such. Enforce relationship endpoint types; unknown endpoints quarantine the projection event and block fresh recall until repaired.

| Node family | Required types |
|---|---|
| Manuscript | ManuscriptSnapshot, SectionRevision, Claim, RevisionRequest, RevisionPlan |
| Evidence | Paper, SourceVersion, Chunk, EvidenceSpan, Dataset, Experiment, Result, Figure, Artifact |
| Workflow | Run, StageAttempt, Decision, ReviewIssue, Feedback, Approval |
| Learning | LessonVersion, PolicyVersion, Evaluation |

| Relationship | Direction / meaning |
|---|---|
| PARENT_OF / SUPERSEDES | older snapshot or revision → newer / newer → older; choose a single stored direction per relationship and document it |
| CONTAINS_REVISION | ManuscriptSnapshot → SectionRevision |
| ASSERTS | SectionRevision → Claim |
| SUPPORTED_BY / CONTRADICTED_BY / CONTEXT_FROM | Claim → EvidenceSpan; preserve contradictory evidence separately |
| LOCATED_IN | EvidenceSpan → Chunk → SourceVersion (use typed relationship variants) |
| VERSION_OF | SourceVersion → Paper |
| DERIVED_FROM | Result → Experiment / Experiment → Dataset, Figure → Result, derived Artifact → upstream Artifact; typed variants |
| USES_RESULT | Claim → Result |
| REQUESTS_CHANGE_TO | RevisionRequest → ManuscriptSnapshot |
| HAS_PLAN | RevisionRequest → RevisionPlan |
| AFFECTS | RevisionPlan → SectionRevision or Claim |
| FLAGS | ReviewIssue → Claim or SectionRevision; typed variants |
| RESOLVED_IN | ReviewIssue → SectionRevision; only verifier-confirmed resolution |
| FEEDBACK_ON | Feedback → snapshot, decision or review issue; typed variants |
| PRODUCED | Run/StageAttempt → immutable revision, artifact or decision |
| APPLIES_POLICY | Run/Decision → PolicyVersion |
| LEARNED_FROM | LessonVersion → Feedback, ReviewIssue, Decision or Evaluation |
| PROPOSES | LessonVersion → PolicyVersion |
| EVALUATES | Evaluation → PolicyVersion; edge role baseline/candidate |
| AUTHORIZES | Approval → exact snapshot/policy version and approval target hash |

Preserve a distinction between `SUPPORTED_BY` and verified support; graph connectivity alone proves nothing. Hydrate canonical evidence and check exact span, source hash, active/retracted status, source authorization, claim revision and verification status every time a claim is reused. If a historical claim was rejected, display the rejection and why, not merely the text as a fact. Prevent cycles in revision parent ancestry and artifact dependency graph using bounded cycle checks on canonical writes; knowledge relationships may contain cycles, so traversal must track visited IDs and cap fan-out.

### 28.5 Concrete graph adapter examples (original adaptations)

See the official Python/Cypher docs linked in section 35. The snippets demonstrate actual public APIs but are not a tested AETHER repository. Implement the remaining DDL, migration machinery, validation, transaction cleanup, query timeout and tests. Pin the verified version before delivery.

```powershell
# Development only: select and lock a tested stable Windows wheel, not nightly.
.venv\Scripts\python.exe -m pip install ladybug
.venv\Scripts\python.exe -c "import ladybug as lb; print(lb.__file__)"
```

```python
# src/aether/memory/graph_store.py — minimal schema/query slice
from pathlib import Path
import ladybug as lb

# Only called by the single graph-owning worker; path comes from trusted workspace service.
def open_graph(path: Path):
    db = lb.Database(str(path))
    return db, lb.Connection(db)  # retain database for connection lifetime

# Fresh generation migration only; track DDL version outside of LLM control.
DDL_V1_EXCERPT = (
    "CREATE NODE TABLE SectionRevision(id STRING PRIMARY KEY, section_id STRING, content_hash STRING)",
    "CREATE NODE TABLE Claim(id STRING PRIMARY KEY, text STRING, state STRING)",
    "CREATE NODE TABLE EvidenceSpan(id STRING PRIMARY KEY, source_hash STRING, state STRING)",
    "CREATE NODE TABLE ReviewIssue(id STRING PRIMARY KEY, category STRING, severity STRING, state STRING)",
    "CREATE REL TABLE ASSERTS(FROM SectionRevision TO Claim)",
    "CREATE REL TABLE SUPPORTED_BY(FROM Claim TO EvidenceSpan, edge_id STRING)",
    "CREATE REL TABLE FLAGS_CLAIM(FROM ReviewIssue TO Claim, edge_id STRING)",
)

# All user/agent values passed as parameters. The query itself is application-owned.
CLAIM_HISTORY = """
MATCH (r:SectionRevision)-[:ASSERTS]->(c:Claim)
WHERE r.id = $revision_id
RETURN c.id AS claim_id, c.state AS state
ORDER BY c.id LIMIT 100
"""

ISSUE_HISTORY = """
MATCH (i:ReviewIssue)-[:FLAGS_CLAIM]->(c:Claim)
WHERE c.id = $claim_id
RETURN i.id AS issue_id, i.category AS category, i.severity AS severity, i.state AS state
ORDER BY i.id LIMIT 100
"""

def claim_history(conn, revision_id: str) -> list[dict]:
    result = conn.execute(CLAIM_HISTORY, parameters={"revision_id": revision_id})
    # Materialize within owned connection lifetime; hydrate all IDs in SQLite afterward.
    return list(result.rows_as_dict())
```

Graph tools must accept typed IDs/filters, not arbitrary model-generated Cypher, SQL, shell, graph DDL, plugins or file paths. Use fixed query templates or a strictly validated declarative query enum. Limit traversal to 2–3 hops by default, at most 4 after bounded plan authorization, fan-out 20 per node, 200 nodes/500 edges per recall, query deadline 2 seconds initially (measure and tune) and explicit truncation metadata. Never fetch the entire graph into the prompt. Implement per-project path validation, authorization and OS lock; the graph is opened only by the single durable worker. API/browser uses the job queue for graph retrieval and reads persisted results in SQLite. No second process opens the writable database, even for graph exploration. Release graph handles before generation swap/Windows rename, serialize all graph writes and cleanly close connections. Check actual installed API for timeout/interruption; if unsupported isolate the graph owner operation with a bounded recoverable process architecture that preserves single ownership. Do not confuse a caller timeout with successful cancellation.

### 28.6 Crash-safe graph projection and reconciliation

SQLite remains authoritative. For every successful stage write canonical domain changes and outbox record in the same SQLite transaction. The graph and Qdrant are never assumed to share a transaction. Projection events are immutable, ordered and contain artifact IDs/hashes, no secrets. Store `AppliedEvent` markers in the graph transaction alongside nodes/edges, and canonical progress separately. On restart detect already applied events by marker, replay idempotently, update canonical checkpoint only after verification. Use versioned upsert / deduplicated edges with stable IDs; reject out-of-order aggregates or stale version updates. A graph relationship update cannot precede its endpoints. A failing event stops that generation; do not skip to a higher sequence.

```python
# Algorithmic pseudocode — all repo/graph helpers must be implemented and tested.
def project_event(sqlite_repo, graph, event):
    payload = sqlite_repo.load_and_verify_artifact(event.payload_artifact_id)
    graph.begin_transaction()
    try:
        if not graph.has_applied(event.event_id):
            graph.apply_validated_delta(payload, event.canonical_version)
            graph.record_applied(event.event_id, event.event_seq)
        graph.commit()
    except Exception:
        graph.rollback_if_active()
        raise
    # Safe to crash here: the next replay observes the committed marker.
    sqlite_repo.advance_projection_cursor_if_contiguous(event.event_seq)
```

Use documented `BEGIN TRANSACTION`, `COMMIT`, `ROLLBACK` with a single owner connection. Graph rebuild: create a new generation from a consistent canonical snapshot, replay subsequent outbox events, verify node/edge counts, known IDs/hashes, sampled and exact critical path checks, verify no dangling refs, then atomically activate the generation pointer in SQLite. Never expose partial builds. Preserve the old generation until leases drain. On recall require the generation/cursor covering the requested snapshot plus current invalidation events; stale graph may be shown in UI labeled stale but cannot authorize reuse. Capture generation and canonical highwater sequence in recall manifest. On corruption quarantine the derived database, preserve SQLite/checkpoints/immutable files, rebuild and rerun integrity checks; never delete the project to repair a graph. Backup canonical store, policy manifests, checkpoints, blobs and generation metadata consistently while quiesced; derived indexes may be rebuilt. Add `aether memory status`, `verify`, `rebuild`, `export-vault` and `aether policy rollback` to CLI with project-scoped arguments, dry-run and confirmation for destructive operations. Export and graph repair are not publication approval.
