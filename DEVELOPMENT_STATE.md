# Development state

- Current baseline commit: `2233095` (`feat(m0): complete M0 environment, core contracts, security hardening, and static UI shell`; M1 commit pending after final security review)
- Completed scope:
  - **M0 — Environment, bootstrap and contracts** *(verified & committed at `2233095`)*
  - **Continuity Protocol**: Persisted mandatory Context-Efficient Development Continuity Protocol in `AGENTS.md`.
  - **M1 — Real vertical slice** *(verified offline, live dual-process Playwright, and live free-tier Gemini)*:
    - Explicitly labeled `Sample workspace · synthetic research` fixture generator (`sample_fixture.py`), `binary_detection_v1` deterministic recipe/runner, `pymupdf` + offline `docling` PDF parsing pipeline, canonical span-verified chunking + SQLite FTS5 + embedded Qdrant `LocalHashEmbedder` + RRF hybrid retrieval, `validate_span` evidence provenance (`supports` & `contradicts`), AST `SectionDocument` schema & deterministic renderer, `ModelGateway` (`provider_cache` + `provider_usage` + quota hold), scoped DeepAgents builder & `DISALLOWED_BUILTIN_TOOLS` middleware, 10-node `SqliteSaver` LangGraph (`waiting_approval`, `waiting_quota`, `input_fingerprint` reuse), single OS-locked `WorkerRunner` with heartbeat & stale lease recovery, M1 FastAPI routes + SSE replay/stream + CLI (`worker`, `run`, `approve`), dual-process `start.ps1`/`stop.ps1`, React 19 + TanStack Query + `@xyflow/react` Launchpad (`/`) & Mission Control (`/workspace/`).
- Verification status:
  - `scripts/test.ps1`: PASS (`ruff`, `mypy` 63 files, `33` offline pytest tests, `eslint`, `tsc`, `vitest`, `next build` 12 static pages).
  - Dual-process `start.ps1` + Playwright (`m0-shell.spec.ts` + `m1-vertical-slice.spec.ts`) + `stop.ps1`: PASS (`2/2`, 0 console/page/CSP/Axe errors).
  - Live free-tier Gemini (`pytest tests/live -m live`): PASS (`2/2`, `gemini-3.5-flash-lite`, usage + cache verified).
- Runtime Gemini: Key configured (`GEMINI_API_KEY` present); live structured smoke and `ModelGateway` cache/usage verified; `allow_external_llm` remains `False` by default.
- Known deferred issues: `BUG-008` (`ladybug 0.22.3` missing OpenSSL 3 DLLs on Windows PATH, deferred to M6); `tex_compiler` not installed on PATH (M5/M10).
- Next: **M2 — Discovery and acquisition** (`docs/references/16..17`, `rag-engineering` & `agent-engineering` skills: `OpenAlex`, `Semantic Scholar`, `Crossref`, `arXiv`, optional `Unpaywall` adapters, conservative DOI/title disambiguation, retraction checks, SSRF-hardened `DownloadBroker`, negative URL/redirect/corrupt-PDF tests, `/library/` UI).
