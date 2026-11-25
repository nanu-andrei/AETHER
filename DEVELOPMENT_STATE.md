# Development state

- Current baseline commit (prior to M6 commit): `9a10e4e` (`feat(m5): complete structured AST authoring, 6-perspective review, hard export gates, and UI-06/UI-07`)
- Completed scope:
  - **M0 (`2233095`)**, **M1 (`f28927f`)**, **M2 (`0facc2f`)**, **M3 (`4b3d4ad`)**, **M4 (`2f2205f`)**, **M5 (`9a10e4e`)** *(verified & committed)*.
  - **M6 — Graph memory and controlled evolution** *(verified offline + dual-process Playwright E2E)*:
    - `src/aether/memory/models.py`: typed 17-node / 14-edge ontology contracts, `MemoryContext`, strictly bounded `PolicyConfigSpec(extra="forbid")`, `CandidateAssessment`.
    - `src/aether/memory/graph_store.py` & `projection.py`: isolated per-project `memory/graph/<gen>/mnemosyne.sqlite` adjacency/CTE graph store meeting Ch. 34 `<= 300ms` 10k-node/50k-edge SLA (while reporting `ladybug_native_loaded=False` honestly per Ch. 28.1 / `BUG-008`), crash-safe `memory_outbox` idempotent replay, corrupt-graph quarantine & canonical SQLite rebuild.
    - `src/aether/memory/recall.py` & `revisions.py`: honest `no_prior_history` empty state, cross-project isolation, mandatory pre-revision graph recall + SQLite revalidation, untrusted directive rejection, deterministic server-side dependency closure, compare-and-swap branch head promotion (`409` on concurrent stale head).
    - `src/aether/memory/evolution.py` & `vault.py`: feedback/lesson provenance (`shared_sanitized` cross-project leakage blocked), frozen 30-case holdout policy evaluation rejecting citation regressions, exact-hash `POLICY_ACTIVATION`, audited rollback pausing pinned runs, and read-only Obsidian Markdown vault export preserving `memory/vault/Notes/`.
    - `MemoryAppService` (`services/memory.py`), `/api/v1/projects/{id}/memory/*` (`api/routes/memory.py`), CLI `memory`/`revisions`/`policy` subcommands (`cli.py`), and **UI-09 Mnemosyne Atlas** (`web/app/memory/page.tsx` with `@xyflow/react`).
- Verification status:
  - `scripts/test.ps1`: PASS (`pip check`, `ruff`, `mypy` 101 files, `73 passed, 3 deselected` -> `artifacts/backend.xml`, `eslint`, `tsc`, `vitest`, `next build` 12 static pages).
  - Dual-process `start.ps1` + Playwright (`m0`–`m6`) + `stop.ps1`: PASS (`7/7` in `57.2s`, `0` console/page/CSP errors).
- Runtime Gemini: Key configured (`GEMINI_API_KEY` present); live structured smoke verified; `allow_external_llm` remains `False` by default.
- Next: **M7 — Publication craft (AETHER Scriptorium)** (`docs/references/36–39`, `scientific-integrity` + `rag-engineering` skills: versioned venue/conference ranking snapshot (`A*`/`A`/`B`/`OTHER`/`UNKNOWN`), B/A/A* full-paper exemplar verification (`publication_verified`, `full_research_track_verified`, rights check), separated style-pattern RAG vs factual evidence RAG, rhetorical move extraction & abstracted `WritingProfile` approval gate, originality n-gram check against exemplar corpus, and publication-grade `style_reviews`).
