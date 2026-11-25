# Development state

- Current baseline commit: `f28927f` (`feat(m1): complete verified vertical slice and continuity protocol`; M2 commit pending immediately after final ledger checkpoint)
- Completed scope:
  - **M0 — Environment, bootstrap and contracts** *(verified & committed at `2233095`)*
  - **Continuity Protocol**: Persisted mandatory Context-Efficient Development Continuity Protocol in `AGENTS.md`.
  - **M1 — Real vertical slice** *(verified & committed at `f28927f`)*
  - **M2 — Discovery and acquisition** *(verified offline, Playwright E2E, live providers, and independent `security-reviewer` PASS)*:
    - Forward SQLite `RESEARCH_V2_SQL` (`paper_locations`, `discovery_queries`, retraction/override columns) & repository CRUD (`upsert_paper_candidate`, `update_paper`, `list_papers`, `get_source`) with atomic duplicate-DOI folding on ambiguity confirmation.
    - Academic identity & matching (`src/aether/academic/identity.py`): DOI canonicalization, conservative title similarity `>= 0.94`, ambiguity surfacing, deduplication preserving worst retraction status.
    - Lawful provider clients (`src/aether/academic/clients.py`): `OpenAlex`, `Semantic Scholar`, `Crossref` (`update-to` retraction flags), `ArXiv` (full-XML DTD/ENTITY guard), `Unpaywall` with URL/key redaction and `httpx`/`httpcore` log suppression.
    - SSRF-safe `DownloadBroker` (`src/aether/academic/download.py`): `https`-only, port 443, credential/reserved-IP/CGNAT/NAT64/IPv4-mapped-IPv6/zone-ID/DNS-rebinding & 5-hop redirect checks, fail-closed peer socket check, streaming byte cap, `%PDF-` + PyMuPDF validation rejecting disguised HTML, HTTP 401/402/403/451 non-bypass (`paywalled_no_access`).
    - Coordinated `AcademicPipeline`, `PaperService`, `/api/v1/projects/{id}/papers*` + `/sources/{id}/pdf`, CLI `discover`/`acquire`, and **UI-03 Literature Vault** (`/library/`) with offline paper registration, ambiguity resolver, retraction gate, local PDF upload, and PDF.js canvas preview (`isEvalSupported: false`, `/pdf.worker.min.mjs`).
- Verification status:
  - `scripts/test.ps1`: PASS (`pip check`, `ruff`, `mypy` 71 files, `57` offline pytest tests, `eslint`, `tsc`, `vitest`, `next build` 12 static pages).
  - Dual-process `start.ps1` + Playwright (`m0-shell`, `m1-vertical-slice`, `m2-library`) + `stop.ps1`: PASS (`3/3`, 0 console/page/CSP/WCAG errors).
  - Independent `security-reviewer` M2 audit (`8b1dbf85-1ad8-4514-8192-443724d8d0d2`): PASS (0 Critical/High/Medium/blocking Low).
- Runtime Gemini: Key configured (`GEMINI_API_KEY` present); live structured smoke verified; `allow_external_llm` remains `False` by default.
- Known deferred issues: `BUG-008` (`ladybug 0.22.3` missing OpenSSL 3 DLLs on Windows PATH, deferred to M6); `tex_compiler` not installed on PATH (M5/M10).
- Next: **M3 — Hybrid retrieval** (`docs/references/07, 18, 22`, `rag-engineering` skill: layout/table/equation/bibliography parsing quality, OCR fallback, dense+sparse hybrid RAG, cross-encoder reranker, staged index rebuild & project isolation, gold retrieval benchmark, **UI-04 Evidence Atlas** `/evidence/`).
