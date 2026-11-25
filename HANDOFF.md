# Handoff

## 1. Current Milestone & Active Task
- **Milestone**: **M5 — Authoring and export** COMPLETED & VERIFIED (`68` offline tests, `6/6` Playwright E2E PASS); transitioning immediately into **M6 — Graph memory and controlled evolution**.
- **Active task**: Commit M5 cleanly on `main` and implement **M6** (`docs/references/28–35`, `graph-memory` skill: resolve/verify Windows `BUG-008` LadybugDB DLL loading or rebuildable SQLite-canonical graph projection, Mnemosyne revision/claim/mistake graph memory + recall before revisions, Obsidian Markdown vault exporter under `memory/vault/`, and frozen holdout evaluation + explicit approval & rollback for policy/skill evolution + **UI-08 Memory & Evolution** `/memory/`).

## 2. Completed & Verified Functionality
- **M0 (`2233095`)**, **M1 (`f28927f`)**, **M2 (`0facc2f`)**, **M3 (`4b3d4ad`)**, **M4 (`2f2205f`)** committed and verified.
- **M5 (Verified cleanly)**:
  - `src/aether/manuscript/{schema,renderer,authoring,bibtex,figures,latex,review,export}.py`: AST authoring with optimistic `expected_revision_id` lock (`409`), automatic stale invalidation of `final_manuscript` approvals & `open` review issues on edits, BibTeX key/retraction guard, deterministic Matplotlib PNG+SVG figures, raw-TeX-safe escaped LaTeX (`-no-shell-escape`, honest `"compiler_unavailable"`), 6-perspective peer review, and hard verified export gate + zip-slip-safe bundle.
  - `src/aether/services/manuscript.py`, `src/aether/api/routes/manuscript.py`, `src/aether/cli.py` (`verify`, `export`), **UI-06 Manuscript Studio** (`/manuscript/`), and **UI-07 Review Tribunal** (`/review/`).

## 3. Exact Next Implementation Action
1. Commit M5 cleanly to `main`.
2. Begin **M6 — Graph memory and controlled evolution**:
   - Inspect `.agents/skills/graph-memory/SKILL.md` and relevant chapters in `docs/references/28–35*.md`.
   - Diagnose `BUG-008` (`ladybug 0.22.3` Windows DLL load failure vs OpenSSL 3 availability on host/packages like `cryptography`/Qt/Conda/etc.) so embedded LadybugDB either loads cleanly on Windows or gracefully projects cleanly from canonical SQLite `memory_*` tables with explicit rebuild parity.
   - Implement `src/aether/memory/` (canonical SQLite graph nodes/edges/revisions, Mnemosyne recall before revisions, restart-safe revision lineage, Obsidian `.md` exporter into `memory/vault/`, frozen holdout evaluation harness + `policy_activation` approval & rollback).
   - Add `/memory/*` API routes + CLI commands + **UI-08 Memory & Evolution** (`web/app/memory/page.tsx`) + unit/integration/Playwright E2E tests.

## 4. Relevant Source File Paths & Responsibilities
- `src/aether/manuscript/{schema,renderer,authoring,bibtex,figures,latex,review,export}.py` — structured manuscript authoring, figures, citations, 6-perspective review, and verified export.
- `src/aether/services/manuscript.py` & `src/aether/api/routes/manuscript.py` — M5 orchestration and REST endpoints.
- `src/aether/storage/repositories.py` — canonical SQLite tables, optimistic section locking, review issues, stale approval invalidation.
- `web/app/{manuscript,review,memory}/page.tsx` — UI-06 Manuscript Studio, UI-07 Review Tribunal, UI-08 Memory & Evolution.

## 5. Commands Required to Execute & Test
- Full offline + build suite: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\test.ps1`
- Dual-process Windows launch & E2E: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start.ps1 -NoBrowser` -> `Push-Location web; npx playwright test --reporter=list; Pop-Location` -> `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\stop.ps1`

## 6. Latest Verification Results & Artifact Paths
- `scripts/test.ps1`: exit 0 (`pip check`, `ruff`, `mypy` 91 files, `68 passed, 3 deselected` -> [backend.xml](artifacts/backend.xml), `eslint`, `tsc`, `vitest`, `next build` 12 static routes).
- Dual-process `start.ps1` + Playwright E2E + `stop.ps1`: exit 0 (`6/6 passed` in `52.9s`: `m0..m5`, `0` console/page/CSP errors).

## 7. Outstanding Bugs, Blockers & Dependencies
- `BUG-008` (Medium, target M6): `ladybug 0.22.3` native `.pyd` missing OpenSSL 3 DLLs on Windows `PATH`.
- `tex_compiler` not installed on host `PATH` (honestly reported as `compiler_unavailable`, zero fake PDFs).
- `shadcn-react-bits` MCP configured; session reload needed before M8 visual polish.

## 8. Relevant Architectural Decisions
- `D001..D025` in `DECISIONS.md` (`D025`: M5 optimistic section concurrency, stale approval invalidation, and compiler-absence export honesty).

## 9. Required Skills & Reference Documents for Next Task (M6)
- Skills: `.agents/skills/{graph-memory,backend-engineering,frontend-engineering}/SKILL.md`
- References: `docs/references/{28,29,30,31,32,33,34,35}*.md`

## 10. Current Git Commit & Uncommitted Changes
- **Latest commit**: `2f2205f` (M4 verified baseline; M5 commit immediately following ledger checkpoint).
- **Uncommitted changes**: Verified M5 implementation + tests + updated continuity ledgers.
