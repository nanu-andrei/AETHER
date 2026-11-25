# Development state

- Current baseline commit: `0facc2f` (`feat(m2): complete academic discovery, SSRF-hardened acquisition, and Literature Vault UI`; M3 commit immediately following ledger checkpoint)
- Completed scope:
  - **M0 (`2233095`)**, **M1 (`f28927f`)**, **M2 (`0facc2f`)** *(verified & committed)*.
  - **M3 — Hybrid retrieval** *(verified offline + dual-process Playwright E2E)*:
    - Structured PDF parsing (`src/aether/parsing/{structure,pymupdf_adapter,pipeline}.py`): tables, figures, equations, bibliography references, scanned-page OCR fallback boundary, `requires_quality_approval` (`>20%` suspect pages).
    - Retrieval core (`src/aether/retrieval/{chunker,dense,lexical,reranker,service,benchmark}.py`): generation-scoped deterministic chunk IDs (`verify_chunk_spans`), intra-block sentence overlap, original-code chunking, `BgeM3Embedder` + `LocalHashEmbedder` fallback, `LocalCrossEncoderReranker` + `LexicalCrossTermReranker` fallback, diversity cap (`max_per_paper=3`), parent/adjacent context expansion (`retrieve_context`), staged collection rebuild (`building -> validated -> active -> retired`), and strict project + collection (`literature_chunks` vs `original_research`) isolation.
    - 36-question `tests/fixtures/retrieval/gold.jsonl` benchmark (`Recall@10 >= 0.85`, `locator_integrity_rate == 1.0`, `negative_rejection_rate >= 0.80`), CLI `aether benchmark rag`, REST `/retrieval/{status,search,rebuild,chunks/{id}/context}`, and **UI-04 Evidence Atlas** (`/evidence/`).
- Verification status:
  - `scripts/test.ps1`: PASS (`pip check`, `ruff`, `mypy` 76 files, `60` offline pytest tests -> `artifacts/backend.xml`, `eslint`, `tsc`, `vitest`, `next build` 12 static pages).
  - Dual-process `start.ps1` + Playwright (`m0-shell`, `m1-vertical-slice`, `m2-library`, `m3-evidence`) + `stop.ps1`: PASS (`4/4` in `41.9s`, `0` console/page/CSP errors).
- Runtime Gemini: Key configured (`GEMINI_API_KEY` present); live structured smoke verified; `allow_external_llm` remains `False` by default.
- Known deferred issues: `BUG-008` (`ladybug 0.22.3` missing OpenSSL 3 DLLs on Windows PATH, deferred to M6); `tex_compiler` not installed on PATH (M5/M10).
- Next: **M4 — Original research and scientific validation** (`docs/references/16, 19`, `scientific-integrity` & `agent-engineering` skills: AST/read-only code & dataset ingestion, deterministic statistical/metric/outlier/comparison recipes, `EvidenceReport` supports+contradicts+counterevidence & claim verification gates, novelty & limitation matrix, and **UI-05 Experiment Lab** `/experiments/`).
