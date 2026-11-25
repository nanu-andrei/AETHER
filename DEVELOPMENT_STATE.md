# Development state

- Current baseline commit (prior to M5 commit): `2f2205f` (`feat(m4): complete original research ingestion, deterministic recipes, claim verification, and Experiment Lab`)
- Completed scope:
  - **M0 (`2233095`)**, **M1 (`f28927f`)**, **M2 (`0facc2f`)**, **M3 (`4b3d4ad`)**, **M4 (`2f2205f`)** *(verified & committed)*.
  - **M5 — Authoring and export** *(verified offline + dual-process Playwright E2E)*:
    - Extended structured AST blocks (`FigureRefBlock`, `TableRefBlock`, `LimitationBlock` in `src/aether/manuscript/schema.py` & `renderer.py`), optimistic concurrency (`409 revision_conflict`), unified Markdown diffs, and automatic stale invalidation of active `final_manuscript` approvals and `open` `review_issues` on any section edit (`src/aether/storage/repositories.py`, `src/aether/manuscript/authoring.py`).
    - Verified BibTeX key synthesis & retracted/unverified citation blocking (`src/aether/manuscript/bibtex.py`), deterministic Matplotlib Okabe-Ito PNG+SVG figure generator from SQLite `results` with synthetic banner (`src/aether/manuscript/figures.py`), safe escaped LaTeX renderer rejecting raw TeX primitives (`\write18`, `\input`, `\openout1`, etc.) + `-no-shell-escape` compiler runner honestly reporting `"compiler_unavailable"` when host lacks TeX (`src/aether/manuscript/latex.py`).
    - Independent 6-perspective peer review (`src/aether/manuscript/review.py`) and hard verified export gate + zip-slip-safe bundle excluding raw external copyrighted PDFs (`src/aether/manuscript/export.py`).
    - `ManuscriptAppService` (`services/manuscript.py`), `/manuscript/*`, `/review/*`, `/export/*` routes (`api/routes/manuscript.py`), CLI `aether verify` / `aether export` (`cli.py`), **UI-06 Manuscript Studio** (`/manuscript/` with TipTap `immediatelyRender: false`) & **UI-07 Review Tribunal** (`/review/`).
- Verification status:
  - `scripts/test.ps1`: PASS (`pip check`, `ruff`, `mypy` 91 files, `68 passed, 3 deselected` -> `artifacts/backend.xml`, `eslint`, `tsc`, `vitest`, `next build` 12 static pages).
  - Dual-process `start.ps1` + Playwright (`m0`–`m5`) + `stop.ps1`: PASS (`6/6` in `52.9s`, `0` console/page/CSP errors).
- Runtime Gemini: Key configured (`GEMINI_API_KEY` present); live structured smoke verified; `allow_external_llm` remains `False` by default.
- Known open/host notes: `BUG-008` (`ladybug 0.22.3` missing OpenSSL 3 DLLs on Windows PATH — resolving/rebuilding in **M6**); `tex_compiler` not installed on Windows PATH (`compile_tex_sandboxed` emits honest `"compiler_unavailable"` without fabricating `paper.pdf`).
- Next: **M6 — Graph memory and controlled evolution** (`docs/references/28–35`, `graph-memory` skill: resolve/validate `BUG-008` LadybugDB DLL path or SQLite canonical projection + Ladybug graph parity/rebuild, Mnemosyne typed graph entities & revision ancestry edges, recall before revision / restart revision test, Obsidian Markdown vault export under `memory/vault/`, and frozen holdout evaluation + explicit approval & rollback for policy/skill evolution, plus **UI-08 Memory & Evolution** `/memory/`).
