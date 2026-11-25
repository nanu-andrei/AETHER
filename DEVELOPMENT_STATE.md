# Development state

- Current baseline commit (prior to M7 commit): `2b3ec9b` (`feat(m6): complete Mnemosyne graph memory, revision CAS, policy holdout gates, Obsidian vault, and UI-09`)
- Completed scope:
  - **M0 (`2233095`)**, **M1 (`f28927f`)**, **M2 (`0facc2f`)**, **M3 (`4b3d4ad`)**, **M4 (`2f2205f`)**, **M5 (`9a10e4e`)**, **M6 (`2b3ec9b`)** *(verified & committed)*.
  - **M7 — Publication craft (AETHER Scriptorium)** *(verified offline + dual-process Playwright E2E)*:
    - Versioned ranking snapshot `config/icore2026_snapshot.json` & `config/style_sources.yaml`.
    - `src/aether/writing_style/{ranking,selection,profiles,retrieval,originality,review}.py`: strict `B`/`A`/`A*` main-track verification rejecting workshops/posters/C-tier/unknown venues; local-processing rights & retraction staleness invalidation; deterministic block-sorted rhetorical move profiling with honest `uncalibrated`/`limited`/`calibrated` states (no verbatim exemplar prose in playbooks/prompts); separated `writing_style_profiles` RAG blocking style-only citations (`style_only_citation_rejected`); 12-gram & near-duplicate originality checks blocking `mode="verified"` export on flagged overlap; weighted 7-category 0–4 rubric with hard scientific/originality failures.
    - `StyleAppService` (`services/style.py`), `/api/v1/projects/{id}/style/*` (`api/routes/style.py`), CLI `aether style {rank-verify,build-profile,originality,review}` (`cli.py`), and Scriptorium UI controls embedded in `/library/`, `/manuscript/`, and `/review/` (preserving strict 9-route Observatory navigation).
- Verification status:
  - `scripts/test.ps1`: PASS (`pip check`, `ruff`, `mypy` 110 files, `76 passed, 3 deselected` -> `artifacts/backend.xml`, `eslint`, `tsc`, `vitest`, `next build` 12 static pages).
  - Dual-process `start.ps1` + Playwright (`m0`–`m7`) + `stop.ps1`: PASS (`8/8` in `1.1m`, `0` console/page/CSP errors).
- Runtime Gemini: Key configured (`GEMINI_API_KEY` present); live structured smoke verified; `allow_external_llm` remains `False` by default.
- Next: **M8 — Cinematic production UI** (`docs/references/20–22, 26, 33, 39`, `frontend-engineering` + `cinematic-ui` skills + 21st.dev & React Bits MCP components: refine visual polish across all 9 Observatory screens with `@xyflow/react`, `echarts`, reduced-motion + Axe accessibility compliance, responsive desktop/mobile viewport Playwright assertions, screenshot capture & inspection).
