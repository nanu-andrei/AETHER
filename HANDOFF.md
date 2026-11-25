# Handoff

## 1. Current Milestone & Active Task
- **Milestone**: **M6 — Graph memory and controlled evolution** COMPLETED & VERIFIED (`73` offline tests, `7/7` Playwright E2E PASS); transitioning immediately into **M7 — Publication craft (AETHER Scriptorium)**.
- **Active task**: Commit M6 cleanly on `main` and implement **M7** (`docs/references/36–39`, `scientific-integrity` + `rag-engineering` skills: versioned CORE/ICORE venue ranking snapshot, B/A/A* full-paper exemplar verification, separated style-pattern RAG vs factual evidence RAG, rhetorical move extraction, exact-hash `WritingProfile` approval gate, originality n-gram overlap check, and publication-grade `style_reviews`).

## 2. Completed & Verified Functionality
- **M0 (`2233095`)**, **M1 (`f28927f`)**, **M2 (`0facc2f`)**, **M3 (`4b3d4ad`)**, **M4 (`2f2205f`)**, **M5 (`9a10e4e`)** committed and verified.
- **M6 (Verified cleanly)**:
  - `src/aether/memory/{models,graph_store,projection,recall,revisions,evolution,vault}.py`: isolated `SqliteAdjacencyGraphStore` (`<= 300ms` 10k-node/50k-edge p95 SLA), crash-safe `memory_outbox` idempotent projection + corrupt-DB quarantine rebuild, mandatory pre-revision recall, untrusted directive rejection, compare-and-swap branch head promotion, frozen holdout policy evaluation/exact-hash activation/rollback, and read-only Obsidian Markdown export preserving `Notes/`.
  - `src/aether/services/memory.py`, `src/aether/api/routes/memory.py`, `src/aether/cli.py` (`memory`/`revisions`/`policy`), and **UI-09 Mnemosyne Atlas** (`/memory/` with `@xyflow/react`).

## 3. Exact Next Implementation Action
1. Commit M6 cleanly to `main`.
2. Begin **M7 — Publication craft (AETHER Scriptorium)**:
   - Inspect `docs/references/36–39*.md` (targeted ranges) and existing DB tables `exemplar_records`, `move_observations`, `style_patterns`, `style_profiles`, `style_reviews`, `originality_checks` in `src/aether/storage/migrations.py`.
   - Implement `src/aether/style/` (`rankings.py`, `exemplars.py`, `moves.py`, `profiles.py`, `originality.py`, `review.py`) with strict separation between style exemplars and factual literature RAG (style exemplars NEVER enter `evidence` or `references.bib`).
   - Add `StyleAppService`, `/api/v1/projects/{id}/style/*` endpoints, and integrate originality/style checks cleanly with unit & integration tests + UI triggers.

## 4. Relevant Source File Paths & Responsibilities
- `src/aether/memory/{models,graph_store,projection,recall,revisions,evolution,vault}.py` — Mnemosyne graph projection, revision lineage, policy evaluation/rollback, Obsidian export.
- `src/aether/services/memory.py` & `src/aether/api/routes/memory.py` — M6 services and endpoints.
- `src/aether/storage/migrations.py` (`lines 514-600`) — canonical M7 Scriptorium schema (`exemplar_records`, `move_observations`, `style_patterns`, `style_profiles`, `style_reviews`, `originality_checks`).

## 5. Commands Required to Execute & Test
- Full offline + build suite: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\test.ps1`
- Dual-process Windows launch & E2E: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start.ps1 -NoBrowser` -> `Push-Location web; npx playwright test --reporter=list; Pop-Location` -> `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\stop.ps1`

## 6. Latest Verification Results & Artifact Paths
- `scripts/test.ps1`: exit 0 (`pip check`, `ruff`, `mypy` 101 files, `73 passed, 3 deselected` -> [backend.xml](artifacts/backend.xml), `eslint`, `tsc`, `vitest`, `next build` 12 static routes).
- Dual-process `start.ps1` + Playwright E2E + `stop.ps1`: exit 0 (`7/7 passed` in `57.2s`: `m0..m6`, `0` console/page/CSP errors).

## 7. Outstanding Bugs, Blockers & Dependencies
- `BUG-008` (Medium, mitigated in M6): `ladybug 0.22.3` / `0.23.0` native `.pyd` needs OpenSSL 3 (`libssl-3-x64.dll`); handled honestly in `doctor` with isolated Ch. 28.1 `SqliteAdjacencyGraphStore`.
- `tex_compiler` not installed on host `PATH` (`compile_tex_sandboxed` emits honest `compiler_unavailable`).

## 8. Relevant Architectural Decisions
- `D001..D026` in `DECISIONS.md` (`D026`: isolated rebuildable `SqliteAdjacencyGraphStore` + honest `ladybugdb` capability check).

## 9. Required Skills & Reference Documents for Next Task (M7)
- Skills: `.agents/skills/{scientific-integrity,rag-engineering}/SKILL.md`
- References: `docs/references/{36,37,38,39}*.md`

## 10. Current Git Commit & Uncommitted Changes
- **Latest commit**: `9a10e4e` (M5 verified baseline; M6 commit immediately following ledger checkpoint).
- **Uncommitted changes**: Verified M6 implementation + tests + updated continuity ledgers.
