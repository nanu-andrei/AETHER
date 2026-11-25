# Development state

- Current baseline commit (prior to M10 commit): `dc08a44` (`feat(m9): harden startup, crash recovery, port probing, Windows slug containment, and security guards`)
- Completed scope:
  - **M0 (`2233095`)** through **M9 (`dc08a44`)** *(verified & committed)*.
  - **M10 — Final release verification**:
    - Implemented backup/restore (`src/aether/services/backup.py`, `scripts/backup.ps1`, CLI `backup`/`restore`), release benchmarks & drills (`src/aether/release/benchmarks.py`), full 78-gate evaluator (`src/aether/release/verifier.py`), user documentation (`README.md`, `docs/USER_GUIDE.md`), and `scripts/verify-release.ps1`.
    - Fixed M1->M5 section AST envelope unwrapping in `src/aether/manuscript/authoring.py`, split worker/API stdin redirection in `scripts/start.ps1`, and added Playwright JUnit toggle in `web/playwright.config.ts`.
    - Updated all 78 mandatory IDs across `docs/acceptance/requirements.yaml`, `docs/requirements.json`, and `docs/acceptance/TRACEABILITY.md` to real implemented files and executed suites.
    - Added `tests/integration/test_m10_release_traceability.py`.
- Verification status (`artifacts/release/20261125-192743Z/`, fingerprint `56d6b8fb...`):
  - **Passed**: `76 / 78` (`0` FAIL, `0` NOT_RUN, `2` BLOCKED: `REL-011`, `REL-020`).
  - `offline-fixture`: PASS (`83/83` pytest, `0` skipped, `85.6%` line / `62.9%` branch coverage, `pip check`, `ruff`, `mypy` 113 files).
  - `production-ui`: PASS (`9/9` Edge Playwright specs, `227.77 KiB` gzipped shell JS, `0` Axe/console/CSP/overflow errors).
  - `live-free`: PASS (`3/3` live Gemini + academic provider tests).
  - `windows-clean`: PASS (`Launch-AETHER.cmd -NoBrowser`, `worker_status=online`, clean ownership stop).
- Known blockers preventing a full release-ready claim:
  - `REL-011` (`BLOCKED`): `xelatex`/`pdflatex` is absent from host `PATH` (sanitized `.tex`, `.bib`, figures, review report, and bundle generate cleanly with truthful `compiler_unavailable`).
  - `REL-020` (`BLOCKED`): blocked strictly by `REL-011` and awaiting human sign-off (`requires_human: true`).
  - `BUG-008` (`ladybugdb` Windows OpenSSL 3 DLL gap): truthfully flagged in `doctor` while Ch. 28.1 SQLite fallback passes at `0.66ms` p95 (10k/50k benchmark).
