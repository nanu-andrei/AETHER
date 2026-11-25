# Handoff

## 1. Current Milestone & Active Task
- **Milestone**: **M4 — Original research and scientific validation** COMPLETED & VERIFIED (`63` offline tests, `5/5` Playwright E2E PASS); transitioning immediately into **M5 — Authoring and export**.
- **Active task**: Commit M4 cleanly on `main` and implement **M5** (`docs/references/08, 19, 23`, `scientific-integrity` skill: versioned AST manuscript editing with optimistic concurrency, deterministic Matplotlib figures & BibTeX generation, multi-perspective peer review + hard export gate, safe escaped LaTeX + honest source-only export when `tex_compiler` missing, and **UI-06 Manuscript Studio** `/manuscript/` + **UI-07 Review Tribunal** `/review/`).

## 2. Completed & Verified Functionality
- **M0 (`2233095`)**, **M1 (`f28927f`)**, **M2 (`0facc2f`)**, **M3 (`4b3d4ad`)** committed and verified.
- **M4 (Verified cleanly)**:
  - `src/aether/experiments/ingestion.py`: AST-only read-only Python parser (`ast.parse`, never executes), CSV data dictionary & PII sensitivity flags.
  - `src/aether/experiments/recipes/` + `runner.py`: 4 reviewed deterministic recipes (`binary_detection_v1`, `descriptive_stats_v1`, `outlier_iqr_v1`, `compare_groups_v1` with session leakage check).
  - `RESEARCH_V3_SQL` (`staged_claims`, `contributions`), `src/aether/evidence/verification.py` (span/result/contradiction/qualifier/overclaim verifier, literature comparison matrix, exact-hash contribution gate), `/inventory`, `/experiments/run`, `/claims/*`, `/literature-matrix`, `/contributions/*`, and **UI-05 Experiment Lab** (`/experiments/` with ECharts).

## 3. Exact Next Implementation Action
1. Commit M4 cleanly to `main`.
2. Begin **M5 — Authoring and export**:
   - Inspect `docs/references/08` (lines 1-60), `docs/references/19` (lines 83-118), `docs/references/23` (lines 1-80), and existing `src/aether/manuscript/{schema,renderer}.py`.
   - Extend `src/aether/manuscript/`:
     - Section AST revision editing with strict optimistic concurrency (`expected_revision_id` -> `409 Conflict` on simultaneous edit, automatic approval invalidation on content change).
     - Deterministic figure/table & verified BibTeX generators (`assets.py`, `bibtex.py` from `sources` + `papers` + registered experiment results, rejecting fabricated citations/DOIs).
     - Safe escaped LaTeX generator (`latex.py`, prohibiting `\input`/`\write18`/shell-escape) + controlled TeX compilation (returning honest `"compiler_unavailable"` / source-only export manifest when local `tex_compiler` missing — never fake PDFs!).
     - Multi-perspective independent `peer_review` & hard export verification gate (`review.py`, `export.py` binding final export to `ApprovalKind.FINAL_MANUSCRIPT` hash and blocking unresolved `critical`/`major` issues or stale hashes).
   - Wire `/manuscript/*`, `/review/*`, `/export/*` REST routes + **UI-06 Manuscript Studio** (`/manuscript/` with TipTap structured section editor) & **UI-07 Review Tribunal** (`/review/`).

## 4. Relevant Source File Paths & Responsibilities
- `src/aether/experiments/{ingestion,runner,recipes/*}.py` — read-only AST inventory & reviewed deterministic statistical/comparison recipes.
- `src/aether/evidence/{spans,verification}.py` — byte-exact span checks, contradiction/qualifier verification, contribution novelty gate.
- `src/aether/manuscript/{schema,renderer}.py` — M1 AST + renderer foundation for M5 authoring/LaTeX/BibTeX/review/export.
- `src/aether/services/experiments.py` & `src/aether/api/routes/experiments.py` — M4 services & routes.
- `web/app/{experiments,manuscript,review}/page.tsx` — UI-05 Experiment Lab, UI-06 Manuscript Studio, UI-07 Review Tribunal.

## 5. Commands Required to Execute & Test
- Full offline + build suite: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\test.ps1`
- Dual-process Windows launch & E2E: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start.ps1 -NoBrowser` -> `Push-Location web; npx playwright test; Pop-Location` -> `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\stop.ps1`

## 6. Latest Verification Results & Artifact Paths
- `scripts/test.ps1`: exit 0 (`pip check`, `ruff`, `mypy` 83 files, `63 passed, 3 deselected` -> [backend.xml](artifacts/backend.xml), `eslint`, `tsc`, `vitest`, `next build` 12 static routes).
- Dual-process `start.ps1` + Playwright E2E + `stop.ps1`: exit 0 (`5/5 passed` in `43.2s`: `m0-shell`, `m1-vertical-slice`, `m2-library`, `m3-evidence`, `m4-experiments`).

## 7. Outstanding Bugs, Blockers & Dependencies
- `BUG-008` (Medium, deferred to M6): `ladybug 0.22.3` lacks OpenSSL 3 DLLs on Windows PATH.
- `tex_compiler` not installed on Windows PATH (M5 will detect honestly and emit source-only export manifest with `compiler_status="unavailable"`).
- `shadcn-react-bits` MCP configured; session reload needed before M8 visual polish.

## 8. Relevant Architectural Decisions
- `D001..D024` in `DECISIONS.md` (`D024`: `RESEARCH_V3_SQL` `staged_claims` & `contributions`).

## 9. Required Skills & Reference Documents for Next Task (M5)
- Skills: `.agents/skills/{scientific-integrity,frontend-engineering}/SKILL.md`, runtime `skills/{paper-outlining,scientific-writing,figure-generation,peer-review,scientific-revision,citation-verification,paper-export}/SKILL.md`
- References: `docs/references/{08,19,20,21,23}*.md`

## 10. Current Git Commit & Uncommitted Changes
- **Latest commit**: `4b3d4ad` (M3 verified baseline; M4 commit immediately following ledger checkpoint).
- **Uncommitted changes**: Verified M4 implementation + tests + updated continuity ledgers.
