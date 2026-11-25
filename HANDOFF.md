# Handoff

## 1. Current Milestone & Active Task
- **Latest milestone**: **Full 20-Stage Automated Paper Pipeline** (`STG-01..STG-20`, `FULL_WORKFLOW_VERSION = "aether-full-20stage-1.0"`) implemented, wired across API/Worker/CLI/UI-02, and verified end-to-end (`86/86` offline pytest, `mypy` 115 files, `ruff`, `eslint`, `tsc`, `vitest`, `next build`, and `10/10` Edge Playwright E2E specs).
- **Previous M10 release gate status**: **`76 / 78` mandatory gates `PASS`**, **`0` FAIL**, **`0` NOT_RUN**, **`2` BLOCKED** (`REL-011`, `REL-020`) until host TeX compiler (`xelatex`/`pdflatex`) is installed and release bundle is refreshed.

## 2. Completed & Verified Functionality
- Complete M0–M10 local-first research workbench + global Semantic Scholar 1 req/s serialization (`77d52bb`).
- Complete 20-stage durable LangGraph workflow (`src/aether/workflow/full_pipeline.py`, `src/aether/workflow/runtime_helpers.py`) producing 6 AST sections, multi-recipe statistics, Matplotlib figures, verified BibTeX, 6-perspective + Scriptorium review, 12-gram originality check, Mnemosyne snapshot/graph projection, exact-hash `FINAL_MANUSCRIPT` gate, verified zip export, and Obsidian vault notes.
- Dual-mode UI-02 Mission Control (`Start full 20-stage paper` + optional `Online discovery (STG-05)` checkbox, plus existing `Start vertical slice`) and `aether run --mode full`.

## 3. Exact External Setup Remaining for User
1. Install MiKTeX or TeX Live (`xelatex` / `pdflatex` on host `PATH`) so `STG-20` compiles `paper.pdf` and unblocks `REL-011`/`REL-020`.
2. Set `GEMINI_API_KEY` (+ optional `AETHER_GEMINI_MODEL`) and explicitly opt into `AETHER_ALLOW_EXTERNAL_LLM=true` (via `.env` or `/settings/`) if live Gemini narrative synthesis is desired over offline deterministic prose.
3. Optionally configure `OPENALEX_API_KEY`, `SEMANTIC_SCHOLAR_API_KEY`, and `UNPAYWALL_EMAIL` and enable `Online discovery (STG-05)` when searching live academic APIs.
4. Optionally add OpenSSL 3 DLLs (`libssl-3-x64.dll` / `libcrypto-3-x64.dll`) on `PATH` to enable native `ladybugdb` instead of the verified Ch. 28.1 SQLite fallback.
5. Re-run `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\verify-release.ps1 -IncludeLive -UpdateLedger` after TeX setup for fresh signed release evidence.

## 4. Relevant Source File Paths & Responsibilities
- [scripts/verify-release.ps1](scripts/verify-release.ps1), [src/aether/release/evaluator.py](src/aether/release/evaluator.py), [src/aether/release/verifier.py](src/aether/release/verifier.py), [src/aether/release/benchmarks.py](src/aether/release/benchmarks.py) — End-to-end release harness, benchmarks, and AND gate evaluator.
- [src/aether/services/backup.py](src/aether/services/backup.py), [scripts/backup.ps1](scripts/backup.ps1) — Consistent SQLite backup + SHA-256 integrity restore.
- [README.md](README.md), [docs/USER_GUIDE.md](docs/USER_GUIDE.md), [docs/acceptance/TRACEABILITY.md](docs/acceptance/TRACEABILITY.md), [docs/acceptance/VISUAL_REVIEW.md](docs/acceptance/VISUAL_REVIEW.md) — User launch/backup docs & traceability/visual ledgers.

## 5. Commands Required to Execute & Test
- Launch UI + API + worker: `.\Launch-AETHER.cmd` (stop via `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\stop.ps1`)
- Offline + UI build test suite: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\test.ps1`
- Full release verification bundle: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\verify-release.ps1 -IncludeLive -UpdateLedger`
- Backup & restore: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\backup.ps1 -Action backup`

## 6. Latest Verification Results & Artifact Paths
- Release bundle: [RELEASE_REPORT.md](artifacts/release/20261125-192743Z/RELEASE_REPORT.md) (`source_fingerprint=56d6b8fbd76ca50a794331f8799703902a50ec5cb3a36a89281f9ccbf2b0cf16`, `76/78` PASS, `2` BLOCKED).
- Evidence reports: [backend.xml](artifacts/release/20261125-192743Z/backend.xml) (`83/83`), [coverage.xml](artifacts/release/20261125-192743Z/coverage.xml) (`85.6%` line / `62.9%` branch), [browser.xml](artifacts/release/20261125-192743Z/browser.xml) (`9/9` Edge Playwright), [live.xml](artifacts/release/20261125-192743Z/live.xml) (`3/3`), [retrieval-evaluation.json](artifacts/release/20261125-192743Z/retrieval-evaluation.json), [performance.json](artifacts/release/20261125-192743Z/performance.json), [recovery-drill.json](artifacts/release/20261125-192743Z/recovery-drill.json).

## 7. Outstanding Bugs, Blockers & Dependencies
- `REL-011` (`tex_compiler: not_installed` on host `PATH`) -> `REL-020` (`BLOCKED`).
- `BUG-008` (`ladybug 0.22.3` host OpenSSL 3 DLL gap; Ch. 28.1 SQLite adjacency graph fallback verified at `0.66ms` p95).

## 8. Relevant Architectural Decisions
- `D001..D029` in `DECISIONS.md`.

## 9. Required Skills & Reference Documents
- `.agents/skills/aether-release-verification/SKILL.md`, `docs/references/{24,25,26,27}*.md`.

## 10. Current Git Commit & Uncommitted Changes
- **Latest release bundle commit**: `12321a1` (`artifacts/release/20261125-192743Z/`); subsequent hardening commit adds global serialized 1 req/s gating across all Semantic Scholar endpoints (`src/aether/academic/{clients,pipeline}.py`, verified via `scripts/test.ps1` `84 passed, 3 deselected`). Re-run `scripts/verify-release.ps1 -IncludeLive -UpdateLedger` after installing TeX (`REL-011`) to refresh `artifacts/release/` fingerprint.
