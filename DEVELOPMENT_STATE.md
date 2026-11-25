# Development state

- Current baseline commit (prior to M9 commit): `ff0bb22` (`feat(m8): elevate Observatory UI, responsive shell, WCAG AA contrast, and visual audit`)
- Completed scope:
  - **M0 (`2233095`)**, **M1 (`f28927f`)**, **M2 (`0facc2f`)**, **M3 (`4b3d4ad`)**, **M4 (`2f2205f`)**, **M5 (`9a10e4e`)**, **M6 (`2b3ec9b`)**, **M7 (`34ef751`)**, **M8 (`ff0bb22`)** *(verified & committed)*.
  - **M9 — Reliability, startup and security** *(verified offline + live `Launch-AETHER.cmd` + dual-process Playwright E2E)*:
    - `Launch-AETHER.cmd` & `scripts/start.ps1`: clean Windows launcher without `-ExecutionPolicy Bypass`, static `web/out/index.html` readiness guard, `Test-LoopbackPortInUse` free-port probing (`-StrictPort` option), BOM-free UTF-8 PID metadata (`Write-Utf8NoBomFile`), and worker cleanup if API fails readiness.
    - `src/aether/storage/repositories.py`, `src/aether/worker/runner.py`, `src/aether/cli.py`: `reclaim_orphaned_jobs` on OS-lock re-acquisition + `SIGINT`/`SIGTERM` graceful worker stop + symlink/permission-restricted `--bootstrap-file` writer.
    - Security boundary hardening (`security-reviewer` M9 audit PASS): Windows reserved slug rejection (`WINDOWS_RESERVED_STEMS` in `ids.py`/`projects.py`/`runs.py`), fail-closed `network_stream` check on live `DownloadBroker`, `safe_resolve_under` in `get_provider_cache`, and originality recheck carry-forward in `export.py`.
    - `tests/integration/test_m9_recovery_and_startup.py`: crash/lease recovery on spaces/Unicode root, occupied-port & StrictPort probing, Host/Origin/CSRF/CSP/secret-redaction & defense-in-depth suite.
- Verification status:
  - Backend + frontend offline suite (`scripts/test.ps1`): PASS (`80 passed, 3 deselected` in `backend.xml`; `pip check`, `ruff`, `mypy` 110 files, `eslint`, `tsc`, `vitest`, `next build` 12 pages).
  - Dual-process `start.ps1` + Playwright (`m0`–`m8`) + `stop.ps1`: PASS (`9/9` in `1.6m`); `Launch-AETHER.cmd -NoBrowser` + `/api/v1/health` + `stop.ps1`: PASS.
  - Independent `security-reviewer` M9 review (`79f72639-4609-4d68-86d9-593f1593c8e6`): PASS (0 Critical/High/Medium; 4 Low remediated & regression-tested).
- Runtime Gemini: Key configured (`GEMINI_API_KEY` present); live structured smoke verified; `allow_external_llm` remains `False` by default.
- Next: **M10 — Final release** (`.agents/skills/aether-release-verification/SKILL.md`, `docs/references/{11,22,23,24,25,26,27,34,39}*.md`): map all `REL-001..032`, `STG-01..20`, `AUX-01..05`, `UI-01..09`, and `TOOL-*` entries in `docs/acceptance/requirements.yaml` & `docs/requirements.json` to actual source modules and executed tests; implement `scripts/verify-release.ps1`; capture immutable release evidence bundle under `artifacts/release/<build-id>/`; record honest `PASS`/`BLOCKED` verdicts (`live-free`, `offline-fixture`, `production-ui`, `windows-clean`, host `ladybugdb`/`tex_compiler` status).
