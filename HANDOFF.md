# Handoff

## 1. Current Milestone & Active Task
- **Milestone**: **M9 — Reliability, startup and security** COMPLETED & VERIFIED (`80` offline backend tests, `9/9` Playwright E2E, `Launch-AETHER.cmd` smoke, independent `security-reviewer` PASS); transitioning immediately into **M10 — Final release**.
- **Active task**: Commit M9 cleanly on `main`, then execute **M10** (`aether-release-verification`, `docs/references/{11,22,23,24,25,26,27,34,39}*.md`): complete requirement-to-test traceability across `docs/acceptance/requirements.yaml` & `docs/requirements.json`, implement `scripts/verify-release.ps1` + coverage/benchmark/bundle emission under `artifacts/release/<build-id>/`, run live/offline/production-UI/clean-environment checks, and audit all 32 release gates honestly via `src/aether/release/evaluator.py` & `scripts/check-release-ledger.py`.

## 2. Completed & Verified Functionality
- **M0 (`2233095`)** through **M8 (`ff0bb22`)** committed and verified.
- **M9 (Verified cleanly)**:
  - `Launch-AETHER.cmd` & `scripts/start.ps1`: execution-policy-clean launcher, static `web/out/index.html` guard, loopback port-in-use probe with `-StrictPort` opt-out, idempotent re-attach, BOM-free UTF-8 PID files (`Write-Utf8NoBomFile`), and worker cleanup on API startup failure.
  - `src/aether/storage/repositories.py`, `src/aether/worker/runner.py`, `src/aether/cli.py`: `reclaim_orphaned_jobs` on OS lock re-acquisition, graceful `SIGINT`/`SIGTERM` worker shutdown, symlink/parent-symlink-safe `0o600` bootstrap token creation.
  - Hardened security boundaries (`ids.py`, `api/routes/projects.py`, `services/runs.py`, `academic/download.py`, `manuscript/export.py`): Windows reserved device slug validation, fail-closed `network_stream` peer IP guard, `safe_resolve_under` provider cache lookup, and originality recheck carry-forward across post-flag manuscript edits.
  - `tests/integration/test_m9_recovery_and_startup.py`: 4 integration/security/recovery tests covering spaces/Unicode data root, worker crash lease reclamation, occupied-port/`StrictPort`/relaunch, Host/Origin/CSRF/CSP/redaction, and all 4 defense-in-depth guards.

## 3. Exact Next Implementation Action
1. Commit M9 cleanly to `main`.
2. Begin **M10 — Final release**:
   - Read targeted sections of `.agents/skills/aether-release-verification/SKILL.md` and `docs/references/27*.md` (plus verify `docs/acceptance/requirements.yaml`, `docs/acceptance/TRACEABILITY.md`, `docs/requirements.json`, `src/aether/release/evaluator.py`).
   - Add any missing stage/tool/auxiliary-skill traceability tests so every ID (`REL-001..032`, `STG-01..20`, `AUX-01..05`, `UI-01..09`, `TOOL-*`) maps to real implemented files and executed tests.
   - Implement `scripts/verify-release.ps1` producing immutable hashed `artifacts/release/<build-id>/` bundle (`release-report.json`, `RELEASE_REPORT.md`, `backend.xml`, `coverage.xml`, `browser.xml`, `live.xml` / documented blockers, `commands.jsonl`, `performance.json`, `retrieval-evaluation.json`, screenshots).
   - Run full verification across profiles (`offline-fixture`, `production-ui`, `live-free`, `windows-clean`), evaluate via `src/aether/release/evaluator.py` + `scripts/check-release-ledger.py`, record honest verdicts in `VERIFICATION.md`, and perform clean-checkout walkthrough before final handoff.

## 4. Relevant Source File Paths & Responsibilities
- `scripts/{setup,start,stop,test,build}.ps1`, `Launch-AETHER.cmd` — Windows setup, dual-process launch/stop, offline test & static UI build orchestration.
- `src/aether/release/evaluator.py`, `scripts/check-release-ledger.py`, `docs/acceptance/requirements.yaml`, `docs/requirements.json` — Release evaluator & requirement registries.
- `tests/integration/test_m9_recovery_and_startup.py` — Crash/lease recovery, port collision, spaces/Unicode path, security & hardening verification.

## 5. Commands Required to Execute & Test
- Full offline + build suite: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\test.ps1`
- Dual-process Windows launch & E2E: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start.ps1 -NoBrowser` -> `Push-Location web; npx playwright test --reporter=list; Pop-Location` -> `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\stop.ps1`
- Convenience launcher check: `cmd.exe /c Launch-AETHER.cmd -NoBrowser` -> `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\stop.ps1`

## 6. Latest Verification Results & Artifact Paths
- Offline full suite (`scripts/test.ps1`): PASS (`80 passed, 3 deselected` in [backend.xml](artifacts/backend.xml); `pip check`, `ruff`, `mypy` 110 files, `eslint`, `tsc`, `vitest`, `next build` 12 static pages).
- Dual-process `start.ps1` + Playwright (`m0`–`m8`) + `stop.ps1`: PASS (`9/9 passed` in `1.6m`), clean owned PID stop.
- Independent `security-reviewer` M9 audit (`79f72639-4609-4d68-86d9-593f1593c8e6`): PASS (0 Critical/High/Medium; 4 Low remediated & verified).

## 7. Outstanding Bugs, Blockers & Dependencies
- `BUG-008` (Mitigated in M6): `ladybug 0.22.3`/`0.23.0` OpenSSL 3 host DLL gap (`doctor` stays truthful while isolated `SqliteAdjacencyGraphStore` passes all M6 contracts).
- `tex_compiler` absent on host `PATH` (honest `"compiler_unavailable"`, `REL-011` PDF compilation requires honest `BLOCKED` or installed MiKTeX/TeX Live — verify against M10 evaluator contract).

## 8. Relevant Architectural Decisions
- `D001..D028` in `DECISIONS.md`.

## 9. Required Skills & Reference Documents for Next Task (M10)
- Skills: `.agents/skills/aether-release-verification/SKILL.md`
- References: `docs/references/{11,22,23,24,25,26,27,34,39}*.md`

## 10. Current Git Commit & Uncommitted Changes
- **Latest commit**: `ff0bb22` (M8 verified baseline; M9 commit immediately following this checkpoint).
- **Uncommitted changes**: Verified M9 startup/recovery/security files, tests, and continuity ledgers.
