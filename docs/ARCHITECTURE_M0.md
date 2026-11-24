# AETHER M0 Architecture & Module Contracts

Status: Approved baseline for M0 implementation (reconciles Ch. 03, 04, 05, 06, 12, 13, 14, 15, 20, 24, 28, 32, 36, 37, 38).
Canonical engineering specs remain in `docs/references/01..39` and `AGENTS.md`.

---

## 1. Repository & `src/aether/` Layout and Module Boundaries

```text
AETHER/
├── pyproject.toml                 # Python 3.12+, `aether` console entrypoint, Ruff/mypy/pytest config
├── .env.example                   # Blank GEMINI_API_KEY, AETHER_GEMINI_MODEL, optional academic keys
├── Launch-AETHER.cmd              # Convenience Windows launcher invoking scripts/start.ps1 safely
├── skills/                        # 25 trusted runtime SKILL.md seeds (20 STG + 5 AUX); read-only to agents
├── templates/                     # Trusted IEEE / ACM / generic LaTeX templates
├── config/                        # style_sources.yaml, venue ranking snapshots (SHA-256 verified)
├── scripts/                       # setup.ps1, build.ps1, start.ps1, stop.ps1, test.ps1, verify-release.ps1
├── tests/
│   ├── fixtures/                  # Licensed PDFs, synthetic CSVs, gold retrieval queries, negative fixtures
│   ├── unit/
│   ├── integration/
│   ├── security/
│   └── e2e/
├── web/                           # Static Next.js (`output: 'export'`, trailingSlash: true)
│   ├── app/                       # Static routes: /, /workspace/, /library/, /evidence/, /experiments/, /manuscript/, /review/, /settings/, /memory/
│   ├── components/                # Accessible UI primitives + inspected effects/ (with plain CSS fallback)
│   ├── features/                  # Typed feature slices per screen
│   ├── lib/                       # OpenAPI-generated client, Zod SSE event parser, TanStack Query keys
│   ├── styles/                    # tokens.css (dark obsidian default + light reading theme + reduced-motion)
│   └── docs/component-sources.json
├── projects/                      # Gitignored per-project isolated user workspaces
└── src/aether/
    ├── __init__.py
    ├── cli.py                     # Typer + Rich CLI (`doctor`, `init`, `serve`, `worker`, `dev`, `run`, `status`, `resume`, `approve`, `verify`, `export`, `memory ...`, `policy ...`)
    ├── config/                    # Settings (pydantic-settings), ProjectConfig (strict YAML), `${VAR}` resolver, config hash, `doctor` diagnostics
    ├── domain/                    # Pure Pydantic v2 contracts (`StrictRecord`), enums, errors, ID/hash utilities (no DB/IO)
    ├── storage/                   # `catalog.sqlite` + per-project `research.sqlite` migrations, repositories, `put_blob` CAS, `filelock` OS locks, leases, outbox
    ├── llm/                       # `ModelGateway`, `ChatGoogleGenerativeAI` factory (`vertexai=False`), shared RPM/TPM/RPD limiter, quota ledger, project-scoped cache
    ├── agents/                    # `build_stage_agent` (`StateBackend` virtual `/skills/`), `ToolRegistry`, `ToolGuard`, `ToolContext`, prompt templates
    ├── workflow/                  # LangGraph state machine (`SqliteSaver` in `checkpoints.sqlite`), 20-stage registry, stage executor, fingerprint/invalidation, approval gates, hold/resume
    ├── academic/                  # OpenAlex, Semantic Scholar, arXiv, Crossref, Unpaywall adapters, DOI/title matcher, SSRF-hardened download broker, retraction checker
    ├── parsing/                   # Docling primary parser, PyMuPDF fallback/page render, OCR gating, quality flags, offset-preserving chunking
    ├── retrieval/                 # `BAAI/bge-m3` embeddings, SQLite FTS5 BM25, single-owner Qdrant local mode, RRF fusion, local CrossEncoder reranker, recall benchmark
    ├── evidence/                  # Exact half-open span verification, claim registry, literature comparison matrix, contradictory-evidence preservation
    ├── experiments/               # Read-only dataset scanner/data dictionary, leakage/split checks, whitelisted deterministic NumPy/SciPy/sklearn recipes, Matplotlib figures
    ├── manuscript/                # Outline, consistency record, TipTap/AST section drafts, BibTeX/LaTeX compiler (no shell escape), verification, hard export gates
    ├── memory/                    # Mnemosyne (`models.py`, `repository.py`, `graph_store.py`, `graph_schema.py`, `projection.py`, `queries.py`, `recall.py`, `revision_plan.py`, `lineage.py`, `lessons.py`, `evaluation.py`, `policy_registry.py`, `vault.py`, `diagnostics.py`)
    ├── writing_style/             # Scriptorium (`ranking.py`, `selection.py`, `profiles.py`, `retrieval.py`, `validation.py`, `similarity.py`)
    ├── release/                   # Machine-readable release evaluator (`requirements.yaml` + `requirements.json` + JUnit/artifact hash checks -> `release-report.json`)
    ├── services/                  # Application services shared identically by CLI, API, and Worker (no duplicate business logic)
    ├── api/                       # FastAPI app (`127.0.0.1`), auth bootstrap/session middleware, CSRF/Origin/Host checks, `ProblemDetails` handler, routers, SSE `/events`, static `web/out/` hosting
    └── worker/                    # Single durable background worker, Windows `filelock` + DB lease claim/heartbeat thread, Qdrant + LadybugDB exclusive owner, cooperative cancellation
```

### Strict Dependency Direction Rules
- `domain/` imports only Python stdlib + `pydantic`. Zero IO, DB, LangChain, or HTTP dependencies.
- `config/` imports `domain/` and `pydantic_settings`.
- `storage/` imports `domain/` and `config/`. Owns all SQLite transactions; never leaks raw connections across threads.
- `llm/`, `academic/`, `parsing/`, `retrieval/`, `evidence/`, `experiments/`, `manuscript/`, `memory/`, `writing_style/` depend on `domain/`, `config/`, `storage/` (via repository interfaces), never on `api/` or `cli.py`.
- `agents/` depends on `domain/`, `llm/`, and `ToolRegistry`. Agents return **candidates/proposals**, never direct DB commits.
- `workflow/` orchestrates stage execution and owns transitions, fingerprints, invalidation, and `interrupt()` approval/hold points.
- `services/` is the **single entry point** for mutations and queries used by `api/`, `worker/`, and `cli.py`.
- `api/` never opens embedded Qdrant or LadybugDB directly; interactive retrieval and graph queries enqueue jobs in `catalog.sqlite:jobs` and read persisted results from `research.sqlite`.

---

## 2. Canonical SQLite Schemas & Indexes

All SQLite connections enable `PRAGMA foreign_keys=ON` and `PRAGMA busy_timeout=5000`. `PRAGMA journal_mode=WAL` is enabled once during database bootstrap. Timestamps are UTC ISO-8601 strings (`TEXT`). All queries use parameterized SQL only.

### 2.1 Global `catalog.sqlite` (`<data_root>/catalog.sqlite`)

```sql
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS instance_metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS projects (
    project_id TEXT PRIMARY KEY,
    slug TEXT NOT NULL UNIQUE,
    root TEXT NOT NULL,
    display_name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    archived_at TEXT
);

CREATE TABLE IF NOT EXISTS jobs (
    job_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    run_id TEXT,
    kind TEXT NOT NULL,                  -- pipeline_run | search_request | graph_query | graph_rebuild | export_job | policy_eval
    payload_json TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('queued','claimed','running','completed','failed','cancelled')),
    lease_owner TEXT,
    lease_until TEXT,
    attempts INTEGER NOT NULL DEFAULT 0,
    cancel_requested INTEGER NOT NULL DEFAULT 0 CHECK (cancel_requested IN (0,1)),
    idempotency_key TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (project_id, kind, idempotency_key)
);

CREATE TABLE IF NOT EXISTS ui_sessions (
    session_id TEXT PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE,     -- SHA-256 of opaque session secret; never raw secret
    csrf_token_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    revoked_at TEXT
);

CREATE TABLE IF NOT EXISTS venue_ranking_snapshots (
    ranking_snapshot_id TEXT PRIMARY KEY,
    ranking_system TEXT NOT NULL,
    snapshot_year INTEGER NOT NULL,
    source_url TEXT NOT NULL,
    source_sha256 TEXT NOT NULL,
    checked_at TEXT NOT NULL,
    artifact_path TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS venue_rankings (
    venue_record_id TEXT PRIMARY KEY,
    ranking_snapshot_id TEXT NOT NULL REFERENCES venue_ranking_snapshots(ranking_snapshot_id) ON DELETE CASCADE,
    canonical_venue_id TEXT NOT NULL,
    acronym TEXT,
    venue_name TEXT NOT NULL,
    rank TEXT NOT NULL CHECK (rank IN ('A*','A','B','OTHER','UNKNOWN')),
    source_url TEXT NOT NULL,
    UNIQUE (ranking_snapshot_id, canonical_venue_id)
);

CREATE INDEX IF NOT EXISTS idx_jobs_state_lease ON jobs(state, lease_until);
CREATE INDEX IF NOT EXISTS idx_jobs_project_run ON jobs(project_id, run_id);
CREATE INDEX IF NOT EXISTS idx_ui_sessions_expires ON ui_sessions(expires_at);
CREATE INDEX IF NOT EXISTS idx_venue_rankings_acronym ON venue_rankings(ranking_snapshot_id, acronym);
```

### 2.2 Per-Project `research.sqlite` (`projects/<project_id>/database/research.sqlite`)

*(LangGraph execution checkpoints live separately in `projects/<project_id>/database/checkpoints.sqlite` via `SqliteSaver`.)*

```sql
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    thread_id TEXT NOT NULL UNIQUE,
    project_id TEXT NOT NULL,
    run_kind TEXT NOT NULL DEFAULT 'initial' CHECK (run_kind IN ('initial','revision')),
    base_snapshot_id TEXT,
    revision_request_id TEXT,
    policy_version_id TEXT,
    config_hash TEXT NOT NULL,
    workflow_version TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN (
        'queued','running','waiting_approval','waiting_quota',
        'paused','cancelled','failed','completed_draft','completed_verified'
    )),
    freshness TEXT NOT NULL DEFAULT 'fresh' CHECK (freshness IN ('fresh','stale','invalidated','unknown')),
    active_stage TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    error_code TEXT
);

CREATE TABLE IF NOT EXISTS artifacts (
    artifact_id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    relative_path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    bytes INTEGER NOT NULL CHECK (bytes >= 0),
    schema_version INTEGER NOT NULL,
    producer_stage TEXT NOT NULL,
    producer_attempt_id TEXT,
    valid INTEGER NOT NULL DEFAULT 1 CHECK (valid IN (0,1)),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS stage_attempts (
    attempt_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    stage_id TEXT NOT NULL,
    input_fingerprint TEXT NOT NULL,
    attempt_no INTEGER NOT NULL CHECK (attempt_no >= 1),
    status TEXT NOT NULL CHECK (status IN (
        'pending','running','succeeded','skipped_by_policy',
        'blocked','retryable','failed','stale','cancelled'
    )),
    started_at TEXT NOT NULL,
    ended_at TEXT,
    output_manifest_id TEXT REFERENCES artifacts(artifact_id),
    error_json TEXT,
    UNIQUE (run_id, stage_id, attempt_no)
);

CREATE TABLE IF NOT EXISTS artifact_dependencies (
    artifact_id TEXT NOT NULL REFERENCES artifacts(artifact_id) ON DELETE CASCADE,
    upstream_artifact_id TEXT NOT NULL REFERENCES artifacts(artifact_id) ON DELETE CASCADE,
    PRIMARY KEY (artifact_id, upstream_artifact_id),
    CHECK (artifact_id <> upstream_artifact_id)
);

CREATE TABLE IF NOT EXISTS papers (
    paper_id TEXT PRIMARY KEY,
    normalized_doi TEXT UNIQUE,
    normalized_title TEXT NOT NULL,
    year INTEGER,
    authors_json TEXT NOT NULL,
    venue TEXT,
    publication_type TEXT,
    metadata_json TEXT NOT NULL,
    status TEXT NOT NULL,
    user_selected INTEGER NOT NULL DEFAULT 0 CHECK (user_selected IN (0,1))
);

CREATE TABLE IF NOT EXISTS paper_versions (
    version_id TEXT PRIMARY KEY,
    paper_id TEXT NOT NULL REFERENCES papers(paper_id) ON DELETE CASCADE,
    provider_id TEXT NOT NULL,
    version_type TEXT NOT NULL,
    metadata_hash TEXT NOT NULL,
    source_url TEXT,
    retraction_status TEXT NOT NULL DEFAULT 'unknown',
    checked_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sources (
    source_id TEXT PRIMARY KEY,
    paper_id TEXT REFERENCES papers(paper_id) ON DELETE SET NULL,
    version_id TEXT REFERENCES paper_versions(version_id) ON DELETE SET NULL,
    artifact_id TEXT NOT NULL REFERENCES artifacts(artifact_id),
    source_type TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    access_status TEXT NOT NULL,
    origin TEXT NOT NULL,
    license TEXT,
    UNIQUE (source_type, sha256)
);

CREATE TABLE IF NOT EXISTS index_generations (
    generation_id TEXT PRIMARY KEY,
    collection_name TEXT NOT NULL DEFAULT 'evidence',
    model_revision TEXT NOT NULL,
    dimension INTEGER NOT NULL CHECK (dimension > 0),
    config_hash TEXT NOT NULL,
    source_manifest_hash TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('building','validated','active','retired','failed')),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chunks (
    chunk_id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES sources(source_id) ON DELETE CASCADE,
    source_hash TEXT NOT NULL,
    parent_id TEXT,
    text TEXT NOT NULL,
    section_path TEXT NOT NULL,
    page_index INTEGER CHECK (page_index >= 0),
    locator_json TEXT NOT NULL,
    flags_json TEXT NOT NULL,
    generation TEXT NOT NULL REFERENCES index_generations(generation_id)
);

CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    chunk_id UNINDEXED,
    text,
    section,
    tokenize = 'unicode61 remove_diacritics 2'
);

CREATE TABLE IF NOT EXISTS search_requests (
    search_id TEXT PRIMARY KEY,
    query TEXT NOT NULL,
    collection_name TEXT NOT NULL,
    filters_json TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('queued','running','completed','failed','cancelled')),
    result_artifact_id TEXT REFERENCES artifacts(artifact_id),
    error_json TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evidence (
    evidence_id TEXT PRIMARY KEY,
    chunk_id TEXT NOT NULL REFERENCES chunks(chunk_id),
    source_id TEXT NOT NULL REFERENCES sources(source_id),
    source_hash TEXT NOT NULL,
    start_offset INTEGER NOT NULL CHECK (start_offset >= 0),
    end_offset INTEGER NOT NULL CHECK (end_offset > start_offset),
    exact_text TEXT NOT NULL,
    relation TEXT NOT NULL CHECK (relation IN ('supports','contradicts','context')),
    locator_json TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('span_verified','needs_review','rejected'))
);

CREATE TABLE IF NOT EXISTS experiments (
    experiment_id TEXT PRIMARY KEY,
    recipe_id TEXT NOT NULL,
    dataset_manifest_hash TEXT NOT NULL,
    recipe_hash TEXT NOT NULL,
    params_json TEXT NOT NULL,
    environment_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS results (
    result_id TEXT PRIMARY KEY,
    experiment_id TEXT NOT NULL REFERENCES experiments(experiment_id) ON DELETE CASCADE,
    metric TEXT NOT NULL,
    value_json TEXT NOT NULL,
    units TEXT NOT NULL,
    uncertainty_json TEXT,
    limitations_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sections (
    section_id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    current_revision_id TEXT,
    display_order INTEGER NOT NULL,
    status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS section_revisions (
    revision_id TEXT PRIMARY KEY,
    section_id TEXT NOT NULL REFERENCES sections(section_id) ON DELETE CASCADE,
    parent_revision_id TEXT REFERENCES section_revisions(revision_id),
    ast_artifact_id TEXT NOT NULL REFERENCES artifacts(artifact_id),
    content_hash TEXT NOT NULL,
    author_kind TEXT NOT NULL CHECK (author_kind IN ('agent','human','merged')),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS claims (
    claim_id TEXT PRIMARY KEY,
    revision_id TEXT NOT NULL REFERENCES section_revisions(revision_id) ON DELETE CASCADE,
    section_id TEXT NOT NULL REFERENCES sections(section_id) ON DELETE CASCADE,
    text TEXT NOT NULL,
    type TEXT NOT NULL CHECK (type IN ('literature','original','inference')),
    verification_state TEXT NOT NULL CHECK (verification_state IN (
        'pending','verified','qualified','unsupported','contradicted','rejected','stale'
    )),
    rationale TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS claim_evidence (
    claim_id TEXT NOT NULL REFERENCES claims(claim_id) ON DELETE CASCADE,
    evidence_id TEXT NOT NULL REFERENCES evidence(evidence_id) ON DELETE CASCADE,
    relation TEXT NOT NULL CHECK (relation IN ('supports','contradicts','context')),
    PRIMARY KEY (claim_id, evidence_id)
);

CREATE TABLE IF NOT EXISTS claim_results (
    claim_id TEXT NOT NULL REFERENCES claims(claim_id) ON DELETE CASCADE,
    result_id TEXT NOT NULL REFERENCES results(result_id) ON DELETE CASCADE,
    PRIMARY KEY (claim_id, result_id)
);

CREATE TABLE IF NOT EXISTS review_issues (
    issue_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    section_revision_id TEXT NOT NULL REFERENCES section_revisions(revision_id),
    claim_id TEXT REFERENCES claims(claim_id),
    severity TEXT NOT NULL CHECK (severity IN ('critical','major','minor','info')),
    category TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('open','resolved','wont_fix','stale')),
    details_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS approvals (
    approval_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN (
        'external_data_scope','missing_selected_paper_waiver','extraction_quality',
        'analysis_plan','contribution_statement','final_manuscript',
        'revision_candidate','policy_activation','style_profile'
    )),
    target_hash TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending','approved','rejected','stale','superseded')),
    decision_json TEXT,
    created_at TEXT NOT NULL,
    decided_at TEXT
);

CREATE TABLE IF NOT EXISTS events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    type TEXT NOT NULL,
    stage_id TEXT,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    dedupe_key TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS provider_usage (
    call_id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    reserved_tokens INTEGER NOT NULL CHECK (reserved_tokens >= 0),
    actual_tokens INTEGER CHECK (actual_tokens >= 0),
    status TEXT NOT NULL,
    request_hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS provider_cache (
    cache_key TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    expires_at TEXT,
    artifact_id TEXT NOT NULL REFERENCES artifacts(artifact_id),
    metadata_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS manuscript_snapshots (
    snapshot_id TEXT PRIMARY KEY,
    parent_snapshot_id TEXT REFERENCES manuscript_snapshots(snapshot_id),
    branch_id TEXT NOT NULL,
    ordered_section_revision_manifest_artifact_id TEXT NOT NULL REFERENCES artifacts(artifact_id),
    snapshot_hash TEXT NOT NULL UNIQUE,
    run_id TEXT NOT NULL REFERENCES runs(run_id),
    created_at TEXT NOT NULL,
    author_kind TEXT NOT NULL CHECK (author_kind IN ('agent','human','merged'))
);

CREATE TABLE IF NOT EXISTS manuscript_branches (
    branch_id TEXT PRIMARY KEY,
    base_snapshot_id TEXT REFERENCES manuscript_snapshots(snapshot_id),
    head_snapshot_id TEXT REFERENCES manuscript_snapshots(snapshot_id),
    name TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL CHECK (status IN ('active','candidate','merged','archived'))
);

CREATE TABLE IF NOT EXISTS policy_versions (
    policy_version_id TEXT PRIMARY KEY,
    parent_id TEXT REFERENCES policy_versions(policy_version_id),
    config_artifact_id TEXT NOT NULL REFERENCES artifacts(artifact_id),
    skill_manifest_hash TEXT NOT NULL,
    policy_hash TEXT NOT NULL UNIQUE,
    approval_id TEXT REFERENCES approvals(approval_id),
    state TEXT NOT NULL CHECK (state IN (
        'proposed','validated','evaluating','eligible','approved',
        'active','superseded','revoked','expired','rejected','blocked'
    )),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS revision_requests (
    request_id TEXT PRIMARY KEY,
    base_snapshot_id TEXT NOT NULL REFERENCES manuscript_snapshots(snapshot_id),
    request_text_artifact_id TEXT NOT NULL REFERENCES artifacts(artifact_id),
    target_scope_json TEXT NOT NULL,
    acceptance_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS revision_plans (
    plan_id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL REFERENCES revision_requests(request_id) ON DELETE CASCADE,
    base_hash TEXT NOT NULL,
    plan_artifact_id TEXT NOT NULL REFERENCES artifacts(artifact_id),
    policy_version_id TEXT NOT NULL REFERENCES policy_versions(policy_version_id),
    dependency_manifest_hash TEXT NOT NULL,
    status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS revision_diffs (
    diff_id TEXT PRIMARY KEY,
    old_snapshot_id TEXT NOT NULL REFERENCES manuscript_snapshots(snapshot_id),
    new_snapshot_id TEXT NOT NULL REFERENCES manuscript_snapshots(snapshot_id),
    artifact_id TEXT NOT NULL REFERENCES artifacts(artifact_id),
    changed_claim_ids_json TEXT NOT NULL,
    resolved_issue_ids_json TEXT NOT NULL,
    new_issue_ids_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS feedback_records (
    feedback_id TEXT PRIMARY KEY,
    target_kind TEXT NOT NULL,
    target_id TEXT NOT NULL,
    author_kind TEXT NOT NULL CHECK (author_kind IN ('human','reviewer','system')),
    feedback_artifact_id TEXT NOT NULL REFERENCES artifacts(artifact_id),
    category TEXT NOT NULL,
    decision TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    source_hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS decision_records (
    decision_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    attempt_id TEXT REFERENCES stage_attempts(attempt_id),
    policy_version_id TEXT NOT NULL REFERENCES policy_versions(policy_version_id),
    input_manifest_hash TEXT NOT NULL,
    decision_artifact_id TEXT NOT NULL REFERENCES artifacts(artifact_id),
    outcome_artifact_id TEXT REFERENCES artifacts(artifact_id)
);

CREATE TABLE IF NOT EXISTS lessons (
    lesson_id TEXT PRIMARY KEY,
    scope TEXT NOT NULL CHECK (scope IN ('project','shared_sanitized')),
    task_family TEXT NOT NULL,
    category TEXT NOT NULL,
    provenance_manifest_id TEXT NOT NULL REFERENCES artifacts(artifact_id),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS improvement_evaluations (
    evaluation_id TEXT PRIMARY KEY,
    baseline_policy_id TEXT NOT NULL REFERENCES policy_versions(policy_version_id),
    candidate_policy_id TEXT NOT NULL REFERENCES policy_versions(policy_version_id),
    fixture_manifest_hash TEXT NOT NULL,
    metrics_artifact_id TEXT NOT NULL REFERENCES artifacts(artifact_id),
    hard_gate_report_id TEXT NOT NULL REFERENCES artifacts(artifact_id),
    verdict TEXT NOT NULL CHECK (verdict IN ('eligible','rejected','inconclusive','blocked')),
    environment_hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lesson_versions (
    lesson_version_id TEXT PRIMARY KEY,
    lesson_id TEXT NOT NULL REFERENCES lessons(lesson_id) ON DELETE CASCADE,
    parent_id TEXT REFERENCES lesson_versions(lesson_version_id),
    content_artifact_id TEXT NOT NULL REFERENCES artifacts(artifact_id),
    status TEXT NOT NULL CHECK (status IN (
        'proposed','validated','evaluating','eligible','approved',
        'active','superseded','revoked','expired','rejected','blocked'
    )),
    applicability_json TEXT NOT NULL,
    risk TEXT NOT NULL,
    expiry_at TEXT,
    evaluation_id TEXT REFERENCES improvement_evaluations(evaluation_id)
);

CREATE TABLE IF NOT EXISTS policy_activations (
    activation_id TEXT PRIMARY KEY,
    scope TEXT NOT NULL,
    previous_version_id TEXT REFERENCES policy_versions(policy_version_id),
    new_version_id TEXT NOT NULL REFERENCES policy_versions(policy_version_id),
    approval_id TEXT NOT NULL REFERENCES approvals(approval_id),
    evaluation_id TEXT NOT NULL REFERENCES improvement_evaluations(evaluation_id),
    actor TEXT NOT NULL,
    timestamp TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS memory_outbox (
    event_seq INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL UNIQUE,
    aggregate_type TEXT NOT NULL,
    aggregate_id TEXT NOT NULL,
    operation TEXT NOT NULL,
    canonical_version INTEGER NOT NULL,
    payload_artifact_id TEXT NOT NULL REFERENCES artifacts(artifact_id),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS memory_generations (
    generation_id TEXT PRIMARY KEY,
    schema_version INTEGER NOT NULL,
    projector_version TEXT NOT NULL,
    highwater_seq INTEGER NOT NULL DEFAULT 0,
    manifest_hash TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('building','validated','active','retired','quarantined')),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS memory_recalls (
    recall_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    request_id TEXT REFERENCES revision_requests(request_id),
    snapshot_hash TEXT,
    generation_id TEXT NOT NULL REFERENCES memory_generations(generation_id),
    highwater_seq INTEGER NOT NULL,
    policy_version_id TEXT NOT NULL REFERENCES policy_versions(policy_version_id),
    query_hash TEXT NOT NULL,
    result_manifest_id TEXT NOT NULL REFERENCES artifacts(artifact_id),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS exemplar_records (
    exemplar_id TEXT PRIMARY KEY,
    paper_id TEXT NOT NULL REFERENCES papers(paper_id),
    source_id TEXT REFERENCES sources(source_id),
    canonical_venue_id TEXT NOT NULL,
    doi TEXT,
    publication_year INTEGER NOT NULL,
    ranking_snapshot_id TEXT NOT NULL,
    rank TEXT NOT NULL CHECK (rank IN ('A*','A','B','OTHER','UNKNOWN')),
    full_research_track_verified INTEGER NOT NULL CHECK (full_research_track_verified IN (0,1)),
    publication_verified INTEGER NOT NULL CHECK (publication_verified IN (0,1)),
    retracted INTEGER NOT NULL CHECK (retracted IN (0,1)),
    rights_reviewed INTEGER NOT NULL CHECK (rights_reviewed IN (0,1)),
    local_processing_allowed INTEGER NOT NULL CHECK (local_processing_allowed IN (0,1)),
    external_processing_allowed INTEGER NOT NULL CHECK (external_processing_allowed IN (0,1)),
    fulltext_verified INTEGER NOT NULL CHECK (fulltext_verified IN (0,1)),
    source_sha256 TEXT,
    eligibility_status TEXT NOT NULL CHECK (eligibility_status IN ('eligible','blocked','rejected','unverified','stale')),
    rejection_reason TEXT,
    checked_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS move_observations (
    observation_id TEXT PRIMARY KEY,
    exemplar_id TEXT NOT NULL REFERENCES exemplar_records(exemplar_id) ON DELETE CASCADE,
    section_id TEXT NOT NULL,
    paragraph_id TEXT NOT NULL,
    page INTEGER NOT NULL CHECK (page >= 1),
    role TEXT NOT NULL,
    abstract_description TEXT NOT NULL,
    confidence REAL NOT NULL CHECK (confidence >= 0.0 AND confidence <= 1.0),
    parser_version TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS style_patterns (
    pattern_id TEXT PRIMARY KEY,
    version INTEGER NOT NULL CHECK (version >= 1),
    article_type TEXT NOT NULL,
    section_role TEXT NOT NULL,
    ordered_moves_json TEXT NOT NULL,
    recommendation TEXT NOT NULL,
    counterexamples_json TEXT NOT NULL,
    eligible_exemplar_ids_json TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('proposed','verified','active','stale','rejected')),
    created_at TEXT NOT NULL,
    UNIQUE (pattern_id, version)
);

CREATE TABLE IF NOT EXISTS style_profiles (
    profile_version_id TEXT PRIMARY KEY,
    parent_profile_id TEXT REFERENCES style_profiles(profile_version_id),
    ranking_snapshot_id TEXT NOT NULL,
    article_type TEXT NOT NULL,
    calibration_state TEXT NOT NULL CHECK (calibration_state IN ('calibrated','limited','uncalibrated','stale')),
    profile_artifact_id TEXT NOT NULL REFERENCES artifacts(artifact_id),
    pattern_registry_artifact_id TEXT NOT NULL REFERENCES artifacts(artifact_id),
    playbook_artifact_id TEXT REFERENCES artifacts(artifact_id),
    profile_hash TEXT NOT NULL UNIQUE,
    approval_id TEXT REFERENCES approvals(approval_id),
    status TEXT NOT NULL CHECK (status IN ('proposed','approved','active','stale','rejected')),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS style_reviews (
    style_review_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    section_revision_id TEXT NOT NULL REFERENCES section_revisions(revision_id),
    profile_version_id TEXT NOT NULL REFERENCES style_profiles(profile_version_id),
    manuscript_hash TEXT NOT NULL,
    report_artifact_id TEXT NOT NULL REFERENCES artifacts(artifact_id),
    rubric_total_score REAL,
    hard_failure INTEGER NOT NULL DEFAULT 0 CHECK (hard_failure IN (0,1)),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS originality_checks (
    check_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    section_revision_id TEXT NOT NULL REFERENCES section_revisions(revision_id),
    manuscript_hash TEXT NOT NULL,
    checked_corpus_hash TEXT NOT NULL,
    report_artifact_id TEXT NOT NULL REFERENCES artifacts(artifact_id),
    status TEXT NOT NULL CHECK (status IN ('clear','flagged_needs_review','blocked','partial_coverage')),
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_events_run_seq ON events(run_id, seq);
CREATE INDEX IF NOT EXISTS idx_chunks_source_gen ON chunks(source_id, generation);
CREATE INDEX IF NOT EXISTS idx_claims_section_rev ON claims(section_id, revision_id);
CREATE INDEX IF NOT EXISTS idx_stage_attempts_run_stage ON stage_attempts(run_id, stage_id);
CREATE INDEX IF NOT EXISTS idx_review_issues_run_status_sev ON review_issues(run_id, status, severity);
CREATE INDEX IF NOT EXISTS idx_evidence_source ON evidence(source_id, status);
CREATE INDEX IF NOT EXISTS idx_approvals_run_status ON approvals(run_id, status);
CREATE INDEX IF NOT EXISTS idx_memory_outbox_agg ON memory_outbox(aggregate_type, aggregate_id);
CREATE INDEX IF NOT EXISTS idx_exemplar_rank_status ON exemplar_records(ranking_snapshot_id, eligibility_status);
CREATE INDEX IF NOT EXISTS idx_style_reviews_rev ON style_reviews(section_revision_id, manuscript_hash);
```

---

## 3. Canonical Pydantic v2 Domain Contracts (`src/aether/domain/`)

All domain records inherit from `StrictRecord(BaseModel)` with `model_config = ConfigDict(extra='forbid', frozen=True)`.
Enums/contracts: `RunStatus`, `StageStatus`, `FreshnessStatus`, `ApprovalKind`, `Locator`, `EvidenceRecord`, `ClaimType`, `ClaimProposal`, `StageResult`, `DomainEvent`, `ProblemDetails`, `ToolSpec`, `StageSpec`.

---

## 4. API v1 Baseline Endpoints & Loopback Security

- `GET /api/v1/health` (unauthenticated minimal probe, zero network calls)
- `GET /api/v1/capabilities` (session cookie required)
- `POST /api/v1/auth/bootstrap` (one-time startup bootstrap token via `X-AETHER-Bootstrap` header or JSON body, sets `HttpOnly; SameSite=Strict` cookie + returns CSRF token)
- `GET /api/v1/projects`, `POST /api/v1/projects` (session cookie + CSRF + Origin)
- Bind strictly to `127.0.0.1`, Host header allowlist (`127.0.0.1`, `localhost`), strict `application/problem+json`, static `web/out/` mounted AFTER `/api/v1`.
