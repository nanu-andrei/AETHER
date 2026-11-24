# AETHER v4.1 reference / chapter 13

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 13. Persistence, state and artifact model

### 13.1 Canonical database and ownership

Use a global local catalog database for project IDs, job leases and UI sessions; each project has its own research SQLite database and `checkpoints.sqlite`. Enable WAL, `foreign_keys=ON`, `busy_timeout=5000` on each connection, transactions for updates. Do not share a raw SQLite connection across arbitrary threads; create one per operation/thread or use a dedicated repository executor. Store UTC timestamps in ISO-8601; render local time in UI. Use UUIDs for project/run/source IDs and stable UUIDv5 or content-derived IDs for chunks; never trust a filename as an ID. Keep paths relative to resolved project root. Never put LLM messages, raw PDFs or large arrays in graph state. Maintain a schema version and forward migrations; backup before incompatible migration. Use SQL parameters, no SQL interpolation from agents.

Minimum tables (implement explicit foreign keys, unique constraints and useful indexes):

| Table | Required columns/relations |
|---|---|
| projects (catalog) | project_id, slug UNIQUE, root, display_name, created_at, archived_at |
| jobs (catalog) | job_id, project_id, run_id, kind, payload_json, state, lease_owner, lease_until, attempts, cancel_requested, created_at |
| runs | run_id, thread_id UNIQUE, project_id, config_hash, workflow_version, status, active_stage, created_at, updated_at, error_code |
| stage_attempts | attempt_id, run_id, stage_id, input_fingerprint, attempt_no, status, started_at, ended_at, output_manifest_id, error_json |
| artifacts | artifact_id, kind, relative_path, sha256, bytes, schema_version, producer_stage, producer_attempt_id, created_at |
| artifact_dependencies | artifact_id, upstream_artifact_id, PRIMARY KEY pair |
| papers | paper_id, normalized_doi nullable UNIQUE, normalized_title, year, authors_json, venue, publication_type, metadata_json, status |
| paper_versions | version_id, paper_id, provider_id, version_type, metadata_hash, source_url, retraction_status, checked_at |
| sources | source_id, paper_id nullable, version_id nullable, artifact_id, source_type, sha256, access_status, origin, license, UNIQUE(source_type,sha256) within project |
| chunks | chunk_id, source_id, source_hash, parent_id, text, section_path, page_index, locator_json, flags_json, generation |
| chunks_fts | FTS5 virtual table with chunk_id UNINDEXED, text, section, tokenize configuration |
| index_generations | generation_id, model_revision, dimension, config_hash, source_manifest_hash, state, created_at |
| evidence | evidence_id, chunk_id, source_id, source_hash, start_offset, end_offset, exact_text, relation, locator_json, status |
| claims | claim_id, revision_id, section_id, text, type, verification_state, rationale, created_at |
| claim_evidence | claim_id, evidence_id, relation, PRIMARY KEY pair |
| claim_results | claim_id, result_id, PRIMARY KEY pair |
| experiments | experiment_id, recipe_id, dataset_manifest_hash, recipe_hash, params_json, environment_json, created_at |
| results | result_id, experiment_id, metric, value_json, units, uncertainty_json, limitations_json |
| sections | section_id, kind, current_revision_id, display_order, status |
| section_revisions | revision_id, section_id, parent_revision_id, ast_artifact_id, content_hash, author_kind, created_at |
| review_issues | issue_id, run_id, section_revision_id, claim_id nullable, severity, category, status, details_json |
| approvals | approval_id, run_id, kind, target_hash, status, decision_json, created_at, decided_at |
| events | seq INTEGER PRIMARY KEY AUTOINCREMENT, run_id, type, stage_id, payload_json, created_at, dedupe_key UNIQUE |
| provider_usage | call_id, provider, model, started_at, finished_at, reserved_tokens, actual_tokens, status, request_hash |
| provider_cache | cache_key PRIMARY KEY, provider, expires_at, artifact_id, metadata_json |

Keep a separate `search_requests` table for interactive retrieval jobs with query, scoped filters, state and result artifact. Define exact migration SQL rather than using ad-hoc `CREATE TABLE` from agents. Add indexes on `events(run_id,seq)`, `chunks(source_id,generation)`, `claims(section_id,revision_id)`, `stage_attempts(run_id,stage_id)`, `review_issues(run_id,status,severity)`, `jobs(state,lease_until)`. Deduplication on DOI must allow NULLs. Never merge titles alone if authors/year materially differ. Source versions and separate files are not interchangeable.

Example canonical storage patterns (adapt to repository abstraction):

```python
import sqlite3
from contextlib import contextmanager
from pathlib import Path

@contextmanager
def db_session(path: Path):
    conn = sqlite3.connect(path, timeout=5)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('PRAGMA busy_timeout=5000')
        with conn:
            yield conn
    finally:
        conn.close()

# Enable WAL once during database bootstrap; do not toggle journal mode per request.
# A write transaction records a stage outcome, its domain mutations AND its UI event.
```

```python
# src/aether/storage/blobs.py — content-addressed write, crash-safe publication
import hashlib
import os
import tempfile
from pathlib import Path

def put_blob(root: Path, data: bytes) -> tuple[str, Path]:
    digest = hashlib.sha256(data).hexdigest()
    folder = root / digest[:2]
    folder.mkdir(parents=True, exist_ok=True)
    dst = folder / digest
    if dst.exists():
        if hashlib.sha256(dst.read_bytes()).hexdigest() != digest:
            raise RuntimeError('Corrupt existing blob')
        return digest, dst
    fd, name = tempfile.mkstemp(dir=folder, prefix='.pending-')
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, dst)
    finally:
        Path(name).unlink(missing_ok=True)
    return digest, dst
```

For large PDFs use streaming hash/write instead of `read_bytes()`. Filesystem and database cannot share a transaction: publish content-addressed blob first, commit manifest/domain/event transaction second. Unreferenced blobs may exist after a crash; reconcile on startup and garbage collect only after retention period and explicit safe policy. If database references missing/corrupt blob, mark artifact invalid and invalidate downstream work. Never claim atomicity across DB, Qdrant and filesystem; use manifest and reconciliation. Index generations use `building → validated → active → retired`; switch the active pointer transactionally only after count/hash/model checks. Retrieval never sees a half-built generation.

### 13.2 Domain contracts (representative Pydantic models)

```python
from enum import StrEnum
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

class StrictRecord(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)

class Locator(StrictRecord):
    source_id: str
    source_hash: str = Field(pattern=r'^[a-f0-9]{64}$')
    page_index: int | None = Field(default=None, ge=0) # PDF physical zero-based page
    printed_page: str | None = None
    section_path: tuple[str, ...] = ()
    bbox: tuple[float, float, float, float] | None = None
    # bbox coordinate origin and page geometry stored alongside extraction artifact
    coordinate_system: Literal['pdf-top-left', 'docling-bottom-left'] | None = None
    block_id: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)

    @model_validator(mode='after')
    def check_span(self):
        if self.end <= self.start:
            raise ValueError('Invalid half-open span')
        return self

class EvidenceCandidate(StrictRecord):
    chunk_id: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    relation: Literal['supports', 'contradicts', 'context']
    rationale: str

class EvidenceRecord(StrictRecord):
    evidence_id: str
    chunk_id: str
    locator: Locator
    exact_text: str
    relation: Literal['supports', 'contradicts', 'context']
    status: Literal['span_verified', 'needs_review', 'rejected']

class ClaimType(StrEnum):
    LITERATURE = 'literature'
    ORIGINAL = 'original'
    INFERENCE = 'inference'

class ClaimProposal(StrictRecord):
    text: str = Field(min_length=1, max_length=2500)
    kind: ClaimType
    evidence_ids: tuple[str, ...] = ()
    result_ids: tuple[str, ...] = ()
    uncertainty: str | None = None

class StageResult(StrictRecord):
    stage_id: str
    status: Literal['succeeded', 'blocked', 'failed', 'needs_review', 'retryable']
    artifact_ids: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    error_code: str | None = None
```

Agent returns candidates, not authoritative DB records. Application creates IDs and timestamps, confirms source relationships, validates spans, and only then commits. Validate cross-references in repositories (Pydantic alone cannot check the DB). On every resume, compare stage input fingerprint based on upstream artifact hashes, non-secret config, code/skill/schema versions, model version and stage-specific parameters. Preserve older revisions; mark stale rather than delete. Approvals target a canonical hash of the exact evidence/draft/review/consent bundle. User editing one section invalidates dependent claim verification and export approval. Upstream source changes invalidate chunks, evidence, claims, synthesis, manuscript and approvals that depend on them.

### 13.3 State transitions, jobs, events and recovery

Run statuses: `queued`, `running`, `waiting_approval`, `waiting_quota`, `paused`, `cancelled`, `failed`, `completed_draft`, `completed_verified`. Stage statuses: `pending`, `running`, `succeeded`, `skipped_by_policy` (only deterministic authorized optional stages), `blocked`, `retryable`, `failed`, `stale`, `cancelled`. Never conflate a stopped run with a failed one. A completed run can be stale after edits; expose `freshness` separately. Define permitted transitions and validate every transition centrally; the API/UI cannot directly set `completed_verified`.

Worker claims a queued job atomically (`BEGIN IMMEDIATE`, select candidate, update lease if still eligible, commit). Maintain heartbeat on a separate thread/connection so long PDF parsing doesn't expire a live lease. On Windows enforce a cross-process lock/mutex via a tested library such as `filelock` with crash-release semantics, **in addition** to the DB lease; never start overlapping workers merely because a TTL expired. One active run/worker initially. A startup reconciliation checks lease, actual ownership, LangGraph state, stage manifests, active index, and incomplete temporary files. Interrupted side effects must be idempotent via fingerprint/dedupe key. Cancellation is cooperative: check flags before each stage, tool, HTTP retry, batch, and bounded long subprocess. Never interrupt a DB commit halfway. Pause stops at a safe boundary; the UI says `pause_requested` until it reaches that boundary. Resume uses original thread ID and frozen config; changed config starts a new revision/run or explicit invalidation route. Cancel preserves all committed artifacts; destructive deletion is a separate confirmed action.

Events are a durable append-only domain stream, not raw LangChain token logs. Store events in the same transaction as domain state changes. Do not emit a `stage.succeeded` event before artifacts commit. Event ordering uses `seq`, not client clocks. Emit small progress events at max ~5 Hz per stage, aggregate token/provider statistics, and redact sensitive excerpts. Avoid exposing chain-of-thought; show stage goal, current tool/action, arguments summary (redacted), input/output artifact counts and succinct decisions. The UI is a projection of events plus authoritative snapshots, never the source of workflow state.
