# AETHER v4.1 reference / chapter 12

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 12. Build instructions for the coding agent (read before coding)

### 12.1 Objective and non-goals

Implement **a working research workbench**, not a collection of impressive-looking prompts, mocked dashboards, placeholder functions, or independent chatbot conversations. A researcher creates a project, supplies a topic, explicitly selected papers and original work, and watches the pipeline acquire and analyze sources, build a searchable evidence base, produce a manuscript, review its scientific claims, request approvals, and export. The user may interrupt and resume at any point. The system must remain usable with no internet after the initial model/package download for local inspection, retrieval, deterministic analysis and editing; reasoning and fresh search require network access.

Mandatory deliverables: functioning CLI, local web UI, API, worker, typed storage, twenty skills, stage handlers, research adapters, retrieval and evidence registry, manuscript engine, automated review, approvals, fixtures, tests, reproducibility manifest and documentation. A failed provider integration must be displayed as degraded/unavailable, never replaced with a fictional success. Do not produce a PDF from a mock and label it verified research. Do not automate submission to journals. No paid fallbacks, cloud storage, compulsory telemetry, Kubernetes or Docker. Use local model weights with documented licenses. UI is not a separate research implementation; it calls the exact same application services as the CLI.

### 12.2 Decisions and dependency strategy

- Python 3.12, Node LTS supported by the chosen Next.js release, Windows PowerShell as primary developer environment. Use `uv` with a lockfile if available, otherwise `pip-tools` with hashed pins; select one workflow and document it. Use npm with `package-lock.json` for the web. No floating `latest` in the committed lockfiles. Do not guess version compatibility: create a clean venv and run smoke tests.
- Gemini model selected by environment/config from models actually available to the user's free-tier project. Never automatically upgrade to a paid account, premium Google Search grounding or another paid provider. Confirm actual free-tier availability using provider pricing/quota pages and a small opt-in smoke test. Do not use a model listing alone as evidence that inference is free. Record model and generation parameters in manifests.
- **Personal/local use only by default.** Google's Gemini API terms effective March 23, 2026 specify restrictions on offering API clients to users in the EEA, Switzerland and UK. Verify current terms and the user's deployment/use before running or distributing; do not assume free API use is valid for a shared lab or public deployment. No automatic migration to paid services. The application must surface this limitation and permit local-only deterministic work without an LLM. Obtain informed approval for sending unpublished research excerpts. Never transmit raw whole datasets, credentials, participant identifiers or sensitive logs by default. The UI must preview the categories and scope of external transmissions, not expose private reasoning.
- Deep Agents for bounded reasoning stages. LangGraph for enforced workflow, not just a supervisor prompt. SQLite is authoritative for domain objects/jobs/events; LangGraph checkpoints track control state. Qdrant local is a derived index, rebuildable from canonical chunks. Files are content-addressed or versioned; no mutable overwrite of source material.
- One worker process owns all Qdrant clients (one open client per project, closed on project switch/shutdown). HTTP processes never open the same Qdrant directory. Interactive search is dispatched through a durable request queue to the worker; a busy worker may report `queued` rather than racing a second client. A read-only cached evidence view remains available via SQLite. Single global execution slot initially. No parallel runs until a stress test proves resource isolation. Provider concurrency is one by default.
- Local free-first dense embeddings: `BAAI/bge-m3` through Sentence Transformers; rerank with a compatible local CrossEncoder model. Sparse retrieval: SQLite FTS5/BM25 initially (easy to audit, memory efficient), optional named Qdrant sparse vectors later. Do not use inconsistent tokenizers across index/query. Record embedding dimension, model revision, tokenizer, chunker version, extraction version and index generation. CPU fallback mandatory.
- Web UI: Next.js static export (`output: 'export'`), no required Node runtime in production. Use static routes plus query parameters for project/run IDs; never depend on runtime server components, dynamic server routes or API routes in the exported frontend. FastAPI serves same-origin `/api/v1`, event streams and built static pages. Development uses Next dev server and a narrowly configured localhost proxy/CORS policy. For production, bind to `127.0.0.1`, not `0.0.0.0`. CLI remains fully functional without Node or web assets.

### 12.3 Delivery milestones, test first where it matters

| Milestone | Implement | Exit criterion |
|---|---|---|
| M0: environment | Config, dependencies, local paths, database, Gemini smoke test, frontend static export | `doctor` reports capabilities truthfully; clean install works; no mandatory Docker/paid service |
| M1: vertical slice | Import one licensed fixture PDF and one synthetic CSV; parse, index, retrieve, write one claim-backed section, human approval | Real retrieval and output traceable to source page and computed result; interrupt/resume test passes; UI displays actual run |
| M2: acquisition | Exact paper resolution, all provider adapters, cache, screen, authorized download | Known DOI fixtures resolve; failed/ambiguous items visible; malicious redirects blocked |
| M3: robust retrieval | Page mapping, structured parsing, hierarchical chunks, hybrid retrieval, reranking, evidence validation | Gold retrieval benchmark and traceability checks run; report measured results |
| M4: science | Original research inventory, approved analysis recipes, comparisons, evidence and contribution reports | Reproducible metrics, non-comparable findings flagged, approval tied to content hashes |
| M5: authoring | Outline, structured section drafts, figures, citation map, review/verification/revision/export | Every substantive statement checked; PDF builds if compiler present; blocked export when issues unresolved |
| M6: command center | Both development MCP integrations, all views, actions, event replay, real PDF/evidence inspection, editor, run controls and approvals | Playwright end-to-end with real backend fixture; reload/reconnect, edit conflict and approval invalidation tests |
| M7: hardening | Crash injection, quota simulation, security, performance, docs, lockfiles | All mandatory gates in sections 23–27 pass; authorized live API tests required for full release claim; blocked gates explicitly prevent full acceptance |

Commit small vertical increments. For each milestone, run lint/type checks/tests and update `docs/IMPLEMENTATION_STATUS.md` with files, tests actually run, results, known limitations and next dependency. Never silently skip a failing test, replace production code with fixtures, or describe a stub as implemented. Do not build every tool before M1. Build an actual end-to-end path first, then expand.

### 12.4 Project and source tree additions

```text
research-deep-agent/
  src/aether/
    config/              # settings.py, validated stage/model config
    domain/              # Pydantic schemas, status enums, errors
    storage/             # migrations, repositories, blob store, leases, outbox
    llm/                 # provider factory, limiter, quota ledger, middleware
    agents/              # scoped factory, skill loader, stage-specific prompts
    workflow/            # graph, stage registry, executor, routing, approval gates
    academic/            # adapters, identity matching, download broker
    parsing/             # document conversion, provenance, quality, chunking
    retrieval/           # embeddings, FTS, Qdrant, fusion, rerank, evaluation
    evidence/            # exact spans, claims, semantic review, verification
    experiments/         # recipes, dataset validators, deterministic computations
    manuscript/          # outline, draft AST, citation renderer, compiler
    services/            # use cases shared by CLI, API and worker
    api/                 # auth, routers, DTOs, SSE, static hosting
    worker/              # execution lease, queue, cancellation and heartbeat
    cli.py
  skills/<stage-slug>/SKILL.md
  templates/ieee/        # trusted template and bibliography rendering
  web/
    app/                # static routes: /, /workspace/, /library/, /evidence/,
                        # /experiments/, /manuscript/, /review/, /settings/
    components/ui/      # accessible base primitives
    features/           # project, workflow, papers, evidence, editor, review
    lib/                # generated API client/types, SSE, query keys, formatters
    styles/             # design tokens and global typography
    tests/              # component / E2E
  scripts/              # setup.ps1, dev.ps1, build.ps1, start.ps1, test.ps1
  tests/fixtures/       # synthetic, licensed, no private original data
  docs/                 # architecture, API, security, skills, status, benchmarks
  projects/             # excluded from Git; user-owned research data
```

Use `src/` layout and install the package editable for development. Existing conceptual paths in the first part map to these modules; do not create duplicate competing packages. Add a `aether` console entrypoint. Use Ruff, mypy or Pyright, pytest for Python; TypeScript strict, ESLint and Vitest for frontend. Generate TS API types from FastAPI OpenAPI using `openapi-typescript`; CI checks drift. Add `.env.example` with blank values, `.gitignore` for secrets, caches, user research and build artifacts. Pin Hugging Face revisions; do not enable `trust_remote_code` by default. Provide separate CPU/GPU setup guidance from PyTorch's supported installation instructions. Do not force a CUDA wheel on users without a compatible driver.

### 12.5 Configuration validation and startup doctor

```python
# src/aether/config/settings.py — illustrative implementation
from pathlib import Path
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')
    data_root: Path = Path('./projects')
    gemini_api_key: SecretStr | None = None
    gemini_model: str | None = None
    gemini_rpm: int = Field(default=1, ge=1)  # conservative initial ceiling, not provider quota
    gemini_tpm: int | None = Field(default=None, gt=0)
    gemini_rpd: int | None = Field(default=None, gt=0)
    max_llm_attempts: int = Field(default=3, ge=1, le=5)
    max_agent_model_calls: int = Field(default=8, ge=1, le=30)
    max_agent_tool_calls: int = Field(default=20, ge=1, le=100)
    port: int = Field(default=8765, ge=1024, le=65535)
    max_pdf_bytes: int = 50 * 1024 * 1024
    allow_external_llm: bool = False

    @model_validator(mode='after')
    def validate_llm(self):
        if self.allow_external_llm and not (self.gemini_api_key and self.gemini_model):
            raise ValueError('Set key and verified free model before enabling Gemini')
        return self
```

`doctor` checks Python/Node, filesystem write/lock support, SQLite FTS5, Qdrant local smoke query, embedding availability, model dimensions, GPU/CPU, supported parsers, TeX compiler, API credentials presence without printing values, and configured model capabilities. Offline checks do not call providers. `doctor --live` explicitly performs small opt-in provider calls. Missing optional capabilities are warnings; a missing core capability blocks the affected stage. Config changes must be versioned and hashed; never hash or persist a raw key in a manifest. Reject unknown fields in project YAML using a separate strict Pydantic model. Expand only declared `${VAR}` placeholders, never execute interpolations or commands. UI shows resolved non-secret settings and capability status.
