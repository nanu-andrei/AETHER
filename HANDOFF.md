# Handoff

## 1. Current Milestone & Active Task
- **Milestone**: **M10 — Final release** verification executed cleanly on `2026-11-25`; **`76 / 78` mandatory gates `PASS`**, **`0` FAIL**, **`0` NOT_RUN**, **`2` BLOCKED** (`REL-011`, `REL-020`) — honest verdict: **NOT FULLY RELEASE READY (`BLOCKED`)** until a host TeX compiler (`xelatex`/`pdflatex`) is installed for `REL-011` PDF compilation and human review gates sign off.
- **Active task**: Commit M10 changes and deliver honest final summary to the user.

## 2. Completed & Verified Functionality
- Complete M0–M10 local-first research workbench:
  - FastAPI loopback server + single-owner durable worker + `Launch-AETHER.cmd` / `scripts/{setup,build,start,stop,backup,test,verify-release}.ps1`.
  - 20 core stages (`STG-01..20`), 5 auxiliary runtime skills (`AUX-01..05`), `113` typed tools across 12 `TOOL-*` families, 9 static Observatory UI screens (`UI-01..09`), free-tier Gemini gateway (`allow_external_llm=False` default), hybrid Qdrant+FTS5 RAG (`Recall@10 = 0.9667`), 4 deterministic recipes, Mnemosyne graph memory (`0.66ms` 10k/50k p95) + Obsidian export + holdout policy learning, Scriptorium ICORE2026 rank/style/originality/rubric, and consistent SQLite backup/restore (`29` files / `4` DBs integrity-verified).

## 3. Exact Next Implementation Action (Only to Unblock Full Release)
1. Install MiKTeX or TeX Live (`xelatex` / `pdflatex` on host `PATH`) so `REL-011` can compile and inspect `paper.pdf`.
2. Re-run `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\verify-release.ps1 -IncludeLive -UpdateLedger`.
3. Perform final human sign-off on `requires_human` artifacts (`REL-011`, `REL-015`, `REL-016`, `REL-019`, `REL-020`, `REL-025`, `REL-026`, `REL-031`, `REL-032`).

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
