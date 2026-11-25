# Development state

- Current baseline commit (prior to M11 commit): `77d52bb` (`feat(academic): enforce global 1 req/sec serialization on Semantic Scholar endpoints`)
- Completed scope:
  - **M0 (`2233095`)** through **M10 (`12321a1`)** + **Semantic Scholar global 1 req/sec hardening (`77d52bb`)** *(verified & committed)*.
  - **Full 20-Stage Automated Paper Pipeline**:
    - Added `src/aether/workflow/runtime_helpers.py` and `src/aether/workflow/full_pipeline.py` (`STG-01`..`STG-20`, `FULL_WORKFLOW_VERSION = "aether-full-20stage-1.0"`) backed by `SqliteSaver`, `ModelGateway` (`STG-03`/`STG-15` structured narrative synthesis with deterministic offline fallback), quota-hold checkpoint resume, 6 grounded AST sections, Matplotlib figures, verified BibTeX, 6-perspective + Scriptorium review, 12-gram originality check, Mnemosyne snapshot/outbox, `FINAL_MANUSCRIPT` human `interrupt()`, and `STG-20` verified zip + Obsidian vault export.
    - Wired `pipeline_mode` (`"vertical_slice"` / `"full"`) & `discover_online` across `RunService`, `WorkerRunner`, `POST /api/v1/projects/{id}/runs`, CLI `aether run --mode full`, regenerated OpenAPI/TS types, and UI-02 Mission Control (`web/app/workspace/page.tsx`).
    - Added `tests/integration/test_m11_full_paper_pipeline.py` (2 integration tests covering full 20-stage sample offline run and mocked Gemini + quota hold resume) and `web/tests/e2e/m11-full-paper.spec.ts`.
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
