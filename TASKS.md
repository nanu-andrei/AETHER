# Milestone ledger

All unchecked except verified completed milestones. Work in order; each completed task records actual executed test evidence and source revision.

- [x] **M0 — Environment, bootstrap and contracts** *(verified 2026-11-25)*
  - Skills: aether-master, backend-engineering
  - Chapters: 1–4, 12–15, 24
  - Exit: Clean `.venv` (Python 3.12.10) + `pyproject.toml` + `requirements.lock`; `aether doctor` offline (`local_ready=True`) & `--live` (`verified` on `gemini-3.5-flash-lite`); Next.js 16 static 9-route Observatory shell (`12` static HTML pages + OpenAPI typegen + SHA-256 CSP + Axe WCAG check via Playwright); SQLite WAL migrations + blob/path/auth/registry contracts (`20` stages, `5` aux skills, `25` runtime skills, `113` tools); independent `architect` + `security-reviewer` M0 PASS.

- [x] **M1 — Real vertical slice** *(verified 2026-11-25)*
  - Skills: backend-engineering, agent-engineering, rag-engineering
  - Chapters: 13–20
  - Exit: Licensed PDF + synthetic CSV (`sample_fixture.py`), real parse (`pymupdf` + `docling`) / chunk / FTS5 + Qdrant RRF index/retrieval, deterministic `binary_detection_v1`, byte-exact `validate_span` evidence (`supports` + `contradicts`), AST-rendered claim+result section, `SqliteSaver` LangGraph holds (`waiting_approval`, `waiting_quota`) & fingerprint reuse, OS-locked `WorkerRunner`, dual-process `start.ps1`/`stop.ps1`, real UI Launchpad (`/`) + Mission Control (`/workspace/`) + Playwright E2E & live `ModelGateway` smoke.

- [x] **M2 — Discovery and acquisition** *(verified 2026-11-25)*
  - Skills: agent-engineering, rag-engineering
  - Chapters: 16–17
  - Exit: Exact selected-paper matching & ambiguity surfacing (`identity.py`), `OpenAlex`/`SemanticScholar`/`Crossref`/`ArXiv`/`Unpaywall` paginated/redacted adapters (`clients.py`), `RESEARCH_V2_SQL` (`paper_locations`, `discovery_queries`), SSRF-hardened `DownloadBroker` (`https`-only/443/DNS/redirect/peer-socket/`%PDF-`/size-cap/paywall non-bypass), retraction override gate, `/papers` & `/sources/{id}/pdf` API + CLI `discover`/`acquire`, real **UI-03 Literature Vault** (`/library/`) with offline registration, local PDF attach & PDF.js canvas viewer (`57` offline tests + `3/3` Playwright E2E + `security-reviewer` PASS).

- [x] **M3 — Hybrid retrieval** *(verified 2026-11-25)*
  - Skills: rag-engineering
  - Chapters: 7, 18, 22
  - Exit: Structured parsing (`structure.py`: tables/figures/equations/bib references, scanned-page OCR guard & `requires_quality_approval`), intra-block overlap chunker + `original_work` code chunker (`chunker.py`), `BgeM3Embedder` + `LocalCrossEncoderReranker` / offline deterministic fallbacks, diversity-capped RRF+rerank, staged index rebuild (`building->validated->active->retired`), project & factual/original isolation, 36-question `gold.jsonl` benchmark (`Recall@10 >= 0.85`, `100%` locators), `aether benchmark rag` CLI, `/retrieval/*` API, and **UI-04 Evidence Atlas** (`/evidence/`) (`60` offline tests + `4/4` Playwright E2E PASS).

- [x] **M4 — Original research and scientific validation** *(verified 2026-11-25)*
  - Skills: scientific-integrity, agent-engineering
  - Chapters: 16, 19
  - Exit: Read-only AST code & CSV/PII data dictionary inventory (`experiments/ingestion.py`), 4 whitelisted deterministic recipes (`binary_detection_v1`, `descriptive_stats_v1`, `outlier_iqr_v1`, `compare_groups_v1` with Welch t-test & session-leakage check), `RESEARCH_V3_SQL` (`staged_claims`, `contributions`), contradiction/qualifier/retraction claim verifier & literature matrix & exact-hash contribution gate (`evidence/verification.py`), `/inventory`, `/experiments/run`, `/claims/*`, `/literature-matrix`, `/contributions/*` API, and **UI-05 Experiment Lab** (`/experiments/` with ECharts) (`63` offline tests + `5/5` Playwright E2E PASS).

- [x] **M5 — Authoring and export** *(verified 2026-11-25)*
  - Skills: scientific-integrity, frontend-engineering
  - Chapters: 8, 19, 23
  - Exit: AST authoring with optimistic revision locking (`409` conflict) and automatic stale approval/issue invalidation (`manuscript/authoring.py`), verified BibTeX key/retraction guard (`manuscript/bibtex.py`), deterministic Matplotlib Okabe-Ito PNG+SVG figures (`manuscript/figures.py`), safe escaped LaTeX (`-no-shell-escape`, honest `"compiler_unavailable"` when `xelatex`/`pdflatex` absent) (`manuscript/latex.py`), 6-perspective scientific peer review (`manuscript/review.py`), hard verified export gate & zip-slip-safe bundle (`manuscript/export.py`), REST routes (`/manuscript/*`, `/review/*`, `/export/*`), CLI `verify`/`export`, **UI-06 Manuscript Studio** (`/manuscript/` with TipTap), and **UI-07 Review Tribunal** (`/review/`) (`68` offline tests + `6/6` Playwright E2E PASS).

- [x] **M6 — Graph memory and controlled evolution** *(verified 2026-11-25)*
  - Skills: graph-memory, backend-engineering, frontend-engineering
  - Chapters: 28–35
  - Exit: Dual graph projection (`LadybugGraphStore` probe + rebuildable isolated `SqliteAdjacencyGraphStore` fallback meeting `<= 300ms` 10k-node/50k-edge neighborhood p95 SLA), crash-safe outbox & corrupt-graph quarantine rebuild (`memory/projection.py`), mandatory pre-revision recall + canonical SQLite hydration (`memory/recall.py`), optimistic branching/compare-and-swap revisions/injection guards (`memory/revisions.py`), frozen holdout policy evaluation/exact-hash approval/rollback pausing pinned runs (`memory/evolution.py`), Obsidian Markdown exporter preserving `Notes/` (`memory/vault.py`), `/memory/*` API + CLI `memory`/`revisions`/`policy` subcommands, and **UI-09 Mnemosyne Atlas** (`/memory/` with `@xyflow/react`) (`73` offline tests + `7/7` Playwright E2E PASS).

- [x] **M7 — Publication craft** *(verified 2026-11-25)*
  - Skills: scientific-integrity, rag-engineering
  - Chapters: 36–39
  - Exit: Versioned `ICORE2026` conference rank snapshot (`config/icore2026_snapshot.json`, `config/style_sources.yaml`), `verify_venue_rank` rejecting workshops/posters/C-tier/ambiguous venues (`writing_style/ranking.py`), full-text/rights/retraction/staleness exemplar gating (`writing_style/selection.py`), local PyMuPDF block rhetorical move profiling & exact-hash `WritingProfile` approval (`writing_style/profiles.py`), separated abstracted Style RAG blocking style-only factual citations (`writing_style/retrieval.py`), local n-gram originality screening blocking verified export on overlap (`writing_style/originality.py`), weighted 7-dimension 0–4 publication rubric (`writing_style/review.py`), `/style/*` API + CLI `style` subcommands + Scriptorium panels inside existing Observatory screens (`/library/`, `/manuscript/`, `/review/`) (`76` offline tests + `8/8` Playwright E2E PASS).

- [x] **M8 — Cinematic production UI** *(verified 2026-11-25)*
  - Skills: frontend-engineering, cinematic-ui
  - Chapters: 20–22, 26, 33, 39
  - Exit: Elevated Observatory Launchpad hero (`web/components/observatory-hero-field.tsx`, Newsreader `clamp()` editorial scale, WebGL-free CSS/SVG astrolabe geometry), MCP provenance ledger (`web/docs/component-sources.json` referencing `@react-bits/Aurora-TS-TW`, `@react-bits/Threads-TS-TW`, `21st`), responsive mobile drawer & persistent Obsidian/Light theme + Low-Effects toggles (`web/components/aether-shell.tsx`), Light WCAG AA contrast tokens (`--accent: #00587a`, `--accent-fg`), keyboard-accessible scroll regions & TipTap labeling, and visual review across all 9 routes (`docs/acceptance/VISUAL_REVIEW.md`, `artifacts/screenshots/m8/*`, `9/9` Playwright E2E `m0..m8` PASS).

- [x] **M9 — Reliability, startup and security** *(verified 2026-11-25)*
  - Skills: backend-engineering, debugging
  - Chapters: 24–25, 34, 39
  - Exit: `Launch-AETHER.cmd` (without `-ExecutionPolicy Bypass`) + hardened `scripts/start.ps1` (`Test-LoopbackPortInUse` free-port probing, `-StrictPort`, `Write-Utf8NoBomFile` PID metadata, `web/out/index.html` static check, worker cleanup on startup error); crash-safe `CatalogRepository.reclaim_orphaned_jobs` called on OS-lock acquisition in `WorkerRunner.run_forever` + `SIGINT`/`SIGTERM` clean worker shutdown; Windows reserved device slugs blocked across `validate_slug` & `CreateProjectRequest`; independent `security-reviewer` (`79f72639-4609-4d68-86d9-593f1593c8e6`) PASS + 4 Low defense-in-depth fixes remediated & regression-tested (`tests/integration/test_m9_recovery_and_startup.py`: `80` offline tests + `9/9` Playwright E2E PASS).

- [ ] **M10 — Final release** *(76/78 gates PASS, 0 FAIL, 2 BLOCKED by host TeX absence; verified 2026-11-25)*
  - Skills: aether-release-verification
  - Chapters: 24–27, 34, 39
  - Exit: All `78` requirements (`REL-001..032`, `STG-01..20`, `AUX-01..05`, `UI-01..09`, `TOOL-*`) mapped in `docs/acceptance/requirements.yaml`, `docs/requirements.json`, and `docs/acceptance/TRACEABILITY.md`; `scripts/verify-release.ps1` & `scripts/backup.ps1` + `README.md` + `docs/USER_GUIDE.md` delivered and executed (`artifacts/release/20261125-192743Z/`): `offline-fixture` (`83/83`, 85.6% line cov), `production-ui` (`9/9` Playwright Edge, `227.77 KiB` gzip), `live-free` (`3/3`), `windows-clean` (`Launch-AETHER.cmd`). **Blocked for full release claim (`ready=false`)** due to absent host `xelatex`/`pdflatex` (`REL-011` -> `REL-020`) and pending final human acceptance review (`requires_human` gates).
