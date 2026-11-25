# Handoff

## 1. Current Milestone & Active Task
- **Milestone**: **M3 — Hybrid retrieval** COMPLETED & VERIFIED (`60` offline tests, `4/4` Playwright E2E PASS); transitioning immediately into **M4 — Original research and scientific validation**.
- **Active task**: Commit M3 cleanly on `main` and implement **M4** (`docs/references/16, 19`, `scientific-integrity` skill: read-only AST code & dataset ingestion, deterministic statistical/metric/outlier/comparison recipes, contradiction-preserving evidence verification & claim grounding gates, novelty & limitation matrix, and **UI-05 Experiment Lab** `/experiments/`).

## 2. Completed & Verified Functionality
- **M0 (`2233095`)**, **M1 (`f28927f`)**, **M2 (`0facc2f`)** committed and verified.
- **M3 (Verified cleanly)**:
  - `src/aether/parsing/{structure,pymupdf_adapter,pipeline}.py`: tables/figures/equations/bib references, bounded OCR check, `requires_quality_approval` (`>20%` suspect pages).
  - `src/aether/retrieval/{chunker,dense,lexical,reranker,service,benchmark}.py`: generation-scoped UUIDv5 chunks with `verify_chunk_spans`, intra-block overlap, `original_work` code chunker, `BgeM3Embedder`/`LocalHashEmbedder`, `LocalCrossEncoderReranker`/`LexicalCrossTermReranker`, diversity cap (`max_per_paper=3`), parent/sibling context expansion, staged rebuild (`building->validated->active->retired`), strict project & collection isolation, 36-question `gold.jsonl` benchmark, CLI `aether benchmark rag`.
  - `/api/v1/projects/{id}/retrieval/{status,search,rebuild,chunks/{id}/context}` + **UI-04 Evidence Atlas** (`web/app/evidence/page.tsx`).

## 3. Exact Next Implementation Action
1. Commit M3 cleanly to `main`.
2. Begin **M4 — Original research and scientific validation**:
   - Inspect `docs/references/16` (lines 88-160) & `docs/references/19` (lines 1-140) and `.agents/skills/scientific-integrity/SKILL.md`.
   - Extend `src/aether/experiments/` with AST-only read-only code & CSV/JSON/log research inventory (`STG-02`), additional deterministic statistical/metric/outlier/comparison recipes (`calculate_statistics`, `calculate_metrics`, `detect_outliers`, `compare_experiments` in `STG-12`), and contradiction/entailment/claim verification & novelty/limitation matrix (`src/aether/evidence/` for `STG-10`, `STG-11`, `STG-13`, `STG-14`).
   - Expose experiment/evidence/analysis REST routes (`POST /experiments/run`, `GET /experiments`, `POST /evidence/verify`, `GET /claims`) and wire **UI-05 Experiment Lab** (`web/app/experiments/page.tsx`) + unit/integration/Playwright E2E tests.

## 4. Relevant Source File Paths & Responsibilities
- `src/aether/parsing/{structure,pymupdf_adapter,docling_adapter,pipeline}.py` — PDF layout/table/eq/bib parsing & OCR quality gates.
- `src/aether/retrieval/{chunker,dense,lexical,fusion,reranker,service,benchmark}.py` — hybrid RAG engine, rebuilds, and evaluation benchmark.
- `src/aether/experiments/` & `src/aether/evidence/` — deterministic experimental recipes & span-verified claim/evidence validation.
- `src/aether/services/retrieval.py` & `src/aether/api/routes/retrieval.py` — Evidence Atlas service & REST API.
- `web/app/{library,evidence,experiments}/page.tsx` — UI-03 Vault, UI-04 Evidence Atlas, UI-05 Experiment Lab.

## 5. Commands Required to Execute & Test
- Full offline + build suite: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\test.ps1`
- Dual-process Windows launch & E2E: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start.ps1 -NoBrowser` -> `Push-Location web; npx playwright test; Pop-Location` -> `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\stop.ps1`
- RAG benchmark CLI: `.\.venv\Scripts\aether.exe benchmark rag --project <slug> --gold tests/fixtures/retrieval/gold.jsonl`

## 6. Latest Verification Results & Artifact Paths
- `scripts/test.ps1`: exit 0 (`pip check`, `ruff`, `mypy` 76 files, `60 passed, 3 deselected` -> [backend.xml](artifacts/backend.xml), `eslint`, `tsc`, `vitest`, `next build` 12 static routes).
- Dual-process `start.ps1` + Playwright E2E + `stop.ps1`: exit 0 (`4/4 passed` in `41.9s`: `m0-shell`, `m1-vertical-slice`, `m2-library`, `m3-evidence`).

## 7. Outstanding Bugs, Blockers & Dependencies
- `BUG-008` (Medium, deferred to M6): `ladybug 0.22.3` lacks OpenSSL 3 DLLs on Windows PATH.
- `tex_compiler` not installed on Windows PATH (needed for M5/M10 PDF compilation).
- `shadcn-react-bits` MCP configured; session reload needed before M8 visual polish.

## 8. Relevant Architectural Decisions
- `D001..D023` in `DECISIONS.md` (`D023`: generation-scoped chunk UUIDs & `'literature'|'pdf'` FTS mapping).

## 9. Required Skills & Reference Documents for Next Task (M4)
- Skills: `.agents/skills/{scientific-integrity,agent-engineering}/SKILL.md`, runtime `skills/{research-ingestion,experimental-analysis,evidence-extraction,literature-synthesis,novelty-analysis}/SKILL.md`
- References: `docs/references/{16,19,20,21,22}*.md`

## 10. Current Git Commit & Uncommitted Changes
- **Latest commit**: `0facc2f` (M2 verified baseline; M3 commit immediately following ledger checkpoint).
- **Uncommitted changes**: Verified M3 implementation + tests + updated continuity ledgers.
