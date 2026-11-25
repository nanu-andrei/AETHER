# Development state

- Current baseline commit: `4b3d4ad` (`feat(m3): complete structured parsing, hybrid RAG reranker, gold benchmark, and Evidence Atlas`; M4 commit immediately following ledger checkpoint)
- Completed scope:
  - **M0 (`2233095`)**, **M1 (`f28927f`)**, **M2 (`0facc2f`)**, **M3 (`4b3d4ad`)** *(verified & committed)*.
  - **M4 — Original research and scientific validation** *(verified offline + dual-process Playwright E2E)*:
    - Read-only AST-only code & CSV/PII data dictionary inventory (`src/aether/experiments/ingestion.py`).
    - Four whitelisted deterministic recipes (`src/aether/experiments/recipes/{binary_detection,descriptive_stats,outlier_detection,compare_groups}.py` + `runner.py` with dataset/recipe hashing, units, uncertainty, limitations, and session-leakage detection).
    - Forward SQLite `RESEARCH_V3_SQL` (`staged_claims`, `contributions`), span/result/contradiction/qualifier/overclaim verification, `not_reported`-explicit literature comparison matrix, and exact-hash contribution approval gate (`src/aether/evidence/verification.py`).
    - `ExperimentAppService` (`services/experiments.py`), `/inventory`, `/experiments/run`, `/claims/*`, `/literature-matrix`, `/contributions/*` REST API (`api/routes/experiments.py`), and **UI-05 Experiment Lab** (`web/app/experiments/page.tsx` with ECharts visualization).
- Verification status:
  - `scripts/test.ps1`: PASS (`pip check`, `ruff`, `mypy` 83 files, `63` offline pytest tests -> `artifacts/backend.xml`, `eslint`, `tsc`, `vitest`, `next build` 12 static pages).
  - Dual-process `start.ps1` + Playwright (`m0`–`m4`) + `stop.ps1`: PASS (`5/5` in `43.2s`, `0` console/page/CSP errors).
- Runtime Gemini: Key configured (`GEMINI_API_KEY` present); live structured smoke verified; `allow_external_llm` remains `False` by default.
- Known deferred issues: `BUG-008` (`ladybug 0.22.3` missing OpenSSL 3 DLLs on Windows PATH, deferred to M6); `tex_compiler` not installed on PATH (M5 honest blocker / source-only export).
- Next: **M5 — Authoring and export** (`docs/references/08, 19, 23`, `scientific-integrity` skill: versioned AST manuscript editing with optimistic concurrency, Matplotlib deterministic figure/table/BibTeX generation, six-perspective independent peer review + hard export blocker gate, safe LaTeX renderer + controlled local TeX compilation / honest source-only export when compiler absent, **UI-06 Manuscript Studio** `/manuscript/` + **UI-07 Review Tribunal** `/review/`).
