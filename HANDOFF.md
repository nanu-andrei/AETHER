# Handoff

## 1. Current Milestone & Active Task
- **Milestone**: **M1 — Real vertical slice** COMPLETED & VERIFIED (`security-reviewer` PASS; ready to commit on `main`); transitioning immediately into **M2 — Discovery and acquisition**.
- **Active task**: Commit M1 cleanly and implement **M2** (`src/aether/academic/` provider adapters, DOI normalization & title matching, retraction checking, SSRF-hardened `DownloadBroker`, and Literature Vault `/library/` UI).

## 2. Completed & Verified Functionality
- **M0 (Committed `2233095`)**: Environment (`.venv` Python 3.12.10, `pyproject.toml`, `requirements.lock`), SQLite catalog + research schemas, 20-stage/25-skill/113-tool registry parity, loopback security & SHA-256 CSP, static 9-route shell, M0 `security-reviewer` PASS.
- **Continuity Protocol**: Added mandatory Context-Efficient Development Continuity Protocol to `AGENTS.md`.
- **M1 (Verified cleanly)**:
  - Deterministic sample PDF + CSV fixture (`sample_fixture.py`), `binary_detection_v1` (`experiments/`), `pymupdf` + offline `docling` PDF parsing (`parsing/`), span-verified chunking + FTS5 + embedded Qdrant + RRF (`retrieval/`), exact substring provenance (`evidence/spans.py`), structured AST + Markdown renderer (`manuscript/`).
  - Centralized `ModelGateway` (`llm/gateway.py`) with consent check, SQLite `provider_cache`, `provider_usage` RPM/TPM/RPD enforcement, and `QuotaExhaustedError`.
  - Scoped DeepAgent factory (`agents/factory.py`) & `AetherToolGuardMiddleware` (`agents/guard.py`) blocking DeepAgents built-in `execute`, `task`, `delete`, `edit_file`, and `write_file`.
  - 10-node `LangGraph` vertical slice compiled with `SqliteSaver` (`workflow/vertical_slice.py`) supporting `waiting_approval`, `waiting_quota`, crash recovery, and `input_fingerprint` stage reuse.
  - Single OS-locked `WorkerRunner` (`worker/runner.py`) with lease heartbeats and stale-lease recovery; dual-process `scripts/start.ps1` & `scripts/stop.ps1`.
  - Wired M1 FastAPI endpoints (`/auth/session`, `/sample`, `/inputs`, `/runs`, `/pause`, `/resume`, `/cancel`, `/events` SSE, `/approvals` with 409 stale-hash protection, `/evidence`, `/experiments`, `/sections`) + CLI (`worker`, `run`, `approve`) + real Launchpad (`/`) & Mission Control (`/workspace/` with lazy React Flow DAG, SSE activity log, exact-hash approval card, evidence/experiment/section panels).

## 3. Exact Next Implementation Action
1. Review final `security-reviewer` response for M1 (`80faf52a-85af-4ac3-9868-59ddcb2c2e92`), fix any findings if raised, and commit M1 to `main`.
2. Begin **M2 — Discovery and acquisition**:
   - Read `docs/references/17-academic-discovery-acquisition-and-parsing-implementation.md` (lines 1-141 already in summary; inspect Ch. 16 discovery/screening/acquisition contract lines) and design `src/aether/academic/` (`provider.py`, `openalex.py`, `semantic_scholar.py`, `crossref.py`, `arxiv.py`, `unpaywall.py`, `identity.py`, `download.py`).
   - Enforce conservative DOI canonicalization & ambiguity chooser, retraction tracking (`retracted|corrected|no_known_retraction|unknown`), SSRF-hardened redirect/DNS/TLS download broker (no `file:`, `data:`, non-global IP, or paywall bypass), and wire Literature Vault (`/library/`) UI + `respx` / negative URL/retraction tests.

## 4. Relevant Source File Paths & Responsibilities
- `AGENTS.md` — mandatory guardrails & context-efficient continuity protocol.
- `src/aether/domain/{errors,statuses,ids,schemas}.py` — domain exceptions, enums, strict Pydantic DTOs.
- `src/aether/storage/{db,migrations,paths,blobs,locks,repositories}.py` — SQLite WAL canonical persistence, blob store, OS lock.
- `src/aether/parsing/`, `src/aether/retrieval/`, `src/aether/evidence/`, `src/aether/experiments/`, `src/aether/manuscript/` — M1 scientific pipeline modules.
- `src/aether/llm/{catalog,provider,gateway}.py` & `src/aether/agents/{tool_registry,guard,factory}.py` — free-tier Gemini gateway & sandboxed DeepAgents.
- `src/aether/workflow/{registry,vertical_slice}.py` & `src/aether/worker/runner.py` — LangGraph `SqliteSaver` pipeline & durable worker.
- `src/aether/services/{doctor,projects,runs,sample_fixture}.py` & `src/aether/api/{app,auth,routes/{health,projects,runs}}.py` — shared services & FastAPI routes.
- `web/lib/{api,event-schema,use-run-events,openapi-types}.ts`, `web/components/{providers,aether-shell,workflow-canvas}.tsx`, `web/app/{page,workspace/page,settings/page}.tsx` — static Observatory UI.
- `scripts/{setup,build,test,start,stop}.ps1`.

## 5. Commands Required to Execute & Test
- Full offline + build suite: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\test.ps1`
- Dual-process Windows launch & E2E: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start.ps1 -NoBrowser` ... `Push-Location web; npm run test:e2e; Pop-Location` ... `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\stop.ps1`
- Fast Python check: `.\.venv\Scripts\python.exe -m ruff check src tests ; .\.venv\Scripts\python.exe -m mypy src/aether ; .\.venv\Scripts\python.exe -m pytest tests -m "not live"`
- Live free-tier Gemini check (opt-in): `.\.venv\Scripts\python.exe -m pytest tests/live -m live -v`

## 6. Latest Verification Results & Artifact Paths
- `scripts/test.ps1`: exit 0 (`pip check` PASS, `ruff` PASS, `mypy` 63 files PASS, `33` offline pytest tests PASS -> [backend.xml](artifacts/backend.xml), `eslint`/`tsc`/`vitest`/`next build` PASS).
- Playwright E2E (`m0-shell.spec.ts` + `m1-vertical-slice.spec.ts` against dual-process `start.ps1`): exit 0 (`2 passed`, `0` console/page/CSP/Axe errors).
- Live Gemini suite (`pytest tests/live -m live`): exit 0 (`2 passed in 18.41s` -> [live-m1.xml](artifacts/live-m1.xml)).
- Independent `security-reviewer` M1 audit (`80faf52a-85af-4ac3-9868-59ddcb2c2e92`): `PASS` (0 Critical/High/Medium; 3 Low items fixed & re-verified -> [backend-m1-final.xml](artifacts/backend-m1-final.xml)).

## 7. Outstanding Bugs, Blockers & Dependencies
- `BUG-008` (Medium, deferred to M6): `ladybug 0.22.3` lacks OpenSSL 3 runtime DLLs (`libssl-3-x64.dll`, `libcrypto-3-x64.dll`) on Windows PATH (`aether doctor` reports `ladybugdb: incompatible`).
- `tex_compiler` not installed on Windows PATH (needed for M5/M10 PDF compilation).
- `shadcn-react-bits` MCP configured; session reload needed before M8 visual polish.

## 8. Relevant Architectural Decisions
- `D001..D020` in `DECISIONS.md` (`D018`: deterministic local hash dense embedder for zero-download M1; `D019`: Zod v4 `jitless: true` for eval-free CSP; `D020`: non-403 `/auth/session` probe).

## 9. Required Skills & Reference Documents for Next Task (M2)
- Skills: `.agents/skills/{agent-engineering,rag-engineering,frontend-engineering}/SKILL.md`
- References: `docs/references/{06,16,17,20,21,22}*.md` (Discovery, Screening, Acquisition, SSRF download broker, Library UI).

## 10. Current Git Commit & Uncommitted Changes
- **Latest commit**: Pending M1 commit immediately following ledger checkpoint (`2233095` M0 baseline).
- **Uncommitted changes**: Complete verified M1 slice + continuity protocol (`AGENTS.md`, M1 backend/worker/workflow/API/UI/tests + ledgers).
