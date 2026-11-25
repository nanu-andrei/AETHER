# Handoff

## 1. Current Milestone & Active Task
- **Milestone**: **M2 — Discovery and acquisition** COMPLETED & VERIFIED (`57` offline tests, `3/3` Playwright E2E, `security-reviewer` PASS); transitioning immediately into **M3 — Hybrid retrieval**.
- **Active task**: Commit M2 cleanly on `main` and implement **M3 — Hybrid retrieval** (`docs/references/07, 18, 22`: deep layout/table/equation/bibliography parsing quality + bounded OCR, `BAAI/bge-m3` / embedder interface + sparse FTS5 + RRF + cross-encoder reranker, staged index rebuild & project isolation, gold retrieval benchmark, and **UI-04 Evidence Atlas** `/evidence/`).

## 2. Completed & Verified Functionality
- **M0 (`2233095`)**: `.venv` (Python 3.12.10), core contracts, SQLite WAL migrations, registry parity (20 stages / 5 aux / 25 skills / 113 tools), loopback security + SHA-256 CSP, static 9-route UI.
- **M1 (`f28927f`)**: Sample fixture, `binary_detection_v1`, `pymupdf`+`docling` vertical parsing/chunking/FTS5+Qdrant, `ModelGateway`, guarded DeepAgents, `SqliteSaver` LangGraph holds & reuse, `WorkerRunner`, Launchpad & Mission Control.
- **M2 (Verified cleanly)**:
  - `RESEARCH_V2_SQL` (`paper_locations`, `discovery_queries`, retraction/override columns) & repository CRUD (`upsert_paper_candidate`, `update_paper`, `list_papers`, `get_source`).
  - DOI/title/author/year disambiguation (`src/aether/academic/identity.py`), `OpenAlex`, `SemanticScholar`, `Crossref`, `ArXiv`, `Unpaywall` adapters (`clients.py`) with key redaction & quiet `httpx` loggers.
  - SSRF-safe `DownloadBroker` (`download.py`), `AcademicPipeline` (`pipeline.py`), `PaperService` (`services/papers.py`), `/papers*` & `/sources/{id}/pdf` routes (`api/routes/papers.py`), CLI `discover`/`acquire`, and **UI-03 Literature Vault** (`web/app/library/page.tsx`, `web/components/pdf-preview-canvas.tsx`).

## 3. Exact Next Implementation Action
1. Re-run `pytest tests/live/test_m2_providers_live.py -m live` after final security hardening edits, record result in `VERIFICATION.md`, and commit M2 to `main`.
2. Begin **M3 — Hybrid retrieval**:
   - Read `docs/references/18-parsing-chunking-hybrid-rag-reranking-and-provenance.md` (lines 1-140) and `docs/references/07` / `22` relevant sections.
   - Upgrade `src/aether/parsing/` (sections/tables/figures/equations/references extraction, extraction quality gate, bounded scanned-page OCR fallback) and `src/aether/retrieval/` (BGE-M3 dense adapter with safe offline fallback, cross-encoder reranker, parent section expansion, staged atomic index swap, project-isolation assertions, and deterministic gold retrieval benchmark).
   - Wire `/api/v1/projects/{id}/retrieval/*` + **UI-04 Evidence Atlas** (`/evidence/`) + E2E tests.

## 4. Relevant Source File Paths & Responsibilities
- `src/aether/academic/{models,identity,clients,download,pipeline}.py` — discovery adapters, conservative matcher, SSRF `DownloadBroker`, lawful OA/local acquisition.
- `src/aether/services/papers.py` & `src/aether/api/routes/papers.py` — Literature Vault service & REST + PDF streaming endpoints.
- `src/aether/parsing/` & `src/aether/retrieval/` & `src/aether/evidence/` — M1/M3 parsing, chunking, hybrid retrieval, reranking, and exact-span evidence modules.
- `src/aether/storage/{migrations,repositories,blobs,paths}.py` — SQLite schemas (v2) & content-addressed blob persistence.
- `web/app/library/page.tsx` & `web/components/pdf-preview-canvas.tsx` — UI-03 Literature Vault & strict-CSP PDF.js viewer.

## 5. Commands Required to Execute & Test
- Full offline + build suite: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\test.ps1`
- Dual-process Windows launch & E2E: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start.ps1 -NoBrowser` -> `Push-Location web; npx playwright test; Pop-Location` -> `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\stop.ps1`
- Live external checks (opt-in): `$env:AETHER_RUN_LIVE_TESTS="1"; .\.venv\Scripts\python.exe -m pytest tests/live -m live -v`

## 6. Latest Verification Results & Artifact Paths
- `scripts/test.ps1`: exit 0 (`pip check`, `ruff`, `mypy` 71 files, `57 passed, 3 deselected` -> [backend.xml](artifacts/backend.xml), `eslint`, `tsc`, `vitest`, `next build` 12 static routes).
- Dual-process `start.ps1` + Playwright E2E + `stop.ps1`: exit 0 (`3/3 passed` in `26.7s`, 0 console/page/CSP errors).
- Live M2 external metadata (`test_m2_providers_live.py -m live`): exit 0 (`1 passed in 3.21s` -> [live-m2.xml](artifacts/live-m2.xml)).
- Independent `security-reviewer` M2 audit (`8b1dbf85-1ad8-4514-8192-443724d8d0d2`): `PASS`.

## 7. Outstanding Bugs, Blockers & Dependencies
- `BUG-008` (Medium, deferred to M6): `ladybug 0.22.3` lacks OpenSSL 3 DLLs on Windows PATH.
- `tex_compiler` not installed on Windows PATH (needed for M5/M10 PDF compilation).
- `shadcn-react-bits` MCP configured; session reload needed before M8 visual polish.

## 8. Relevant Architectural Decisions
- `D001..D022` in `DECISIONS.md` (`D021`: `RESEARCH_V2_SQL` & atomic duplicate-DOI folding on ambiguity selection; `D022`: PDF.js canvas preview under `worker-src 'self'`).

## 9. Required Skills & Reference Documents for Next Task (M3)
- Skills: `.agents/skills/{rag-engineering,frontend-engineering}/SKILL.md`, runtime `skills/{document-parsing,rag-indexing,evidence-extraction}/SKILL.md`
- References: `docs/references/{07,18,20,21,22}*.md`

## 10. Current Git Commit & Uncommitted Changes
- **Latest commit**: `f28927f` (M1 verified baseline; M2 commit immediately pending live smoke + git commit).
- **Uncommitted changes**: Verified M2 implementation + tests + updated continuity ledgers.
