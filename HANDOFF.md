# Handoff

## 1. Current Milestone & Active Task
- **Milestone**: **M8 — Cinematic production UI** COMPLETED & VERIFIED (`9/9` Playwright E2E PASS, `227.2 KiB` gzipped shell); transitioning immediately into **M9 — Reliability, startup and security**.
- **Active task**: Commit M8 cleanly on `main`, then harden **M9** (`docs/references/24, 25, 34, 39`, `backend-engineering`, `debugging`, and `security-reviewer`): audit Windows startup/shutdown scripts, run crash/fault-injection recovery & lock-contention tests, audit offline/CPU fallback & security boundaries, and perform independent security review.

## 2. Completed & Verified Functionality
- **M0 (`2233095`)**, **M1 (`f28927f`)**, **M2 (`0facc2f`)**, **M3 (`4b3d4ad`)**, **M4 (`2f2205f`)**, **M5 (`9a10e4e`)**, **M6 (`2b3ec9b`)**, **M7 (`34ef751`)** committed and verified.
- **M8 (Verified cleanly)**:
  - `web/components/observatory-hero-field.tsx`: localized WebGL-free Observatory spectral gradient, coordinate mesh, and astrolabe orbital geometry respecting `prefers-reduced-motion` and `[data-effects="low"]`.
  - `web/components/aether-shell.tsx`, `web/styles/tokens.css`, `web/app/page.tsx`: responsive mobile drawer (`390x844`), persistent Light/Obsidian theme & Low-Effects controls (`useSyncExternalStore`), Newsreader `clamp()` display scale, WCAG AA Light contrast (`--accent: #00587a`, `--accent-fg: #ffffff`).
  - Responsive layout & accessibility polish across all 9 routes (`experiments`, `manuscript`, `review`, `memory`, `settings`, `workspace`, `evidence`, `library`, `pdf-preview-canvas`).
  - Provenance & audit ledgers: `web/docs/component-sources.json`, `docs/acceptance/VISUAL_REVIEW.md`, `web/tests/e2e/m8-visual-audit.spec.ts`.

## 3. Exact Next Implementation Action
1. Commit M8 cleanly to `main`.
2. Begin **M9 — Reliability, startup and security**:
   - Read targeted sections of `docs/references/24*`, `25*`, `34*`, `39*` plus `.agents/skills/{backend-engineering,debugging}/SKILL.md` and `scripts/{setup,start,stop,test,build}.ps1`.
   - Write comprehensive M9 reliability/fault-injection tests (`tests/unit/test_m9_fault_injection_and_security.py` / `tests/integration/test_m9_recovery_and_startup.py`): worker kill/crash recovery mid-stage, SQLite/file-lock contention recovery, corrupt index/graph quarantine recovery, offline/CPU fallback under absent GPU/TeX/LadybugDLL/network, SSRF/path-escape/CSP/CORS/secret-redaction regression verification.
   - Invoke independent `security-reviewer` subagent over M3–M9 changes and remediate any findings before committing M9.

## 4. Relevant Source File Paths & Responsibilities
- `scripts/{setup,start,stop,test,build}.ps1` — Windows `.venv` bootstrap, dual-process API+worker startup, ownership stop, verification & build wrappers.
- `src/aether/workers/runner.py`, `src/aether/storage/{locks,repositories}.py`, `src/aether/security/*` — Crash recovery, leases, file locks, SSRF/path/redaction enforcement.
- `web/components/{aether-shell,observatory-hero-field,pdf-preview-canvas}.tsx` & `web/styles/tokens.css` — Observatory shell & M8 visual tokens.

## 5. Commands Required to Execute & Test
- Full offline + build suite: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\test.ps1`
- Dual-process Windows launch & E2E: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start.ps1 -NoBrowser` -> `Push-Location web; npx playwright test; Pop-Location` -> `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\stop.ps1`

## 6. Latest Verification Results & Artifact Paths
- Frontend build (`eslint`, `tsc --noEmit`, `vitest run`, `next build` 12 pages): exit 0; initial shell JS `227.2 KiB` gzipped (`<= 350 KiB`).
- Dual-process `start.ps1` + Playwright (`m0`–`m8`) + `stop.ps1`: exit 0 (`9/9 passed` in `1.7m`), `0` console/page/CSP/Axe/overflow errors; screenshots + timings in [audit-metrics.json](artifacts/screenshots/m8/audit-metrics.json) and [VISUAL_REVIEW.md](docs/acceptance/VISUAL_REVIEW.md).
- Backend offline `scripts/test.ps1`: `76 passed, 3 deselected` (`backend.xml` on `34ef751` baseline).

## 7. Outstanding Bugs, Blockers & Dependencies
- `BUG-008` (Mitigated in M6): `ladybug 0.22.3`/`0.23.0` OpenSSL 3 host DLL gap (`doctor` stays truthful while isolated `SqliteAdjacencyGraphStore` passes all M6 contracts).
- `tex_compiler` absent on host `PATH` (honest `compiler_unavailable`).

## 8. Relevant Architectural Decisions
- `D001..D027` in `DECISIONS.md`.

## 9. Required Skills & Reference Documents for Next Task (M9)
- Skills: `.agents/skills/{backend-engineering,debugging}/SKILL.md`
- References: `docs/references/{24,25,34,39}*.md`

## 10. Current Git Commit & Uncommitted Changes
- **Latest commit**: `34ef751` (M7 verified baseline; M8 commit immediately following continuity checkpoint).
- **Uncommitted changes**: Verified M8 UI/accessibility/responsive files + `m8-visual-audit.spec.ts` + `VISUAL_REVIEW.md` + updated ledgers.
