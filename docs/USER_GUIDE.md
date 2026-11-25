# AETHER User & Operations Guide

## 1. Architecture Summary

- **API Server**: FastAPI listening exclusively on `127.0.0.1` (default port `8765`; automatic free-port probe when occupied unless `-StrictPort` is passed) serving both `/api/v1/*` and the static Next.js export (`web/out/`).
- **Durable Worker**: Single-owner background process (`aether.cli worker`) holding `projects/.runtime/worker.lock` (OS advisory lock) that reclaims orphaned leases on startup after crashes and commits LangGraph checkpoints (`checkpoints.sqlite`) alongside canonical SQLite state (`research.sqlite`, `catalog.sqlite`).
- **Session Security**: Browser sessions use a startup bootstrap token (`projects/.runtime/bootstrap.token`, `0o600` restricted), `HttpOnly; SameSite=Strict` cookies, `X-CSRF-Token` validation, Host/Origin loopback allowlisting, and strict SHA-256 Content Security Policy without `'unsafe-eval'`.

## 2. Backup & Restore

AETHER backups use `sqlite3.Connection.backup()` so open WAL-mode databases (`catalog.sqlite`, `research.sqlite`, `checkpoints.sqlite`, `mnemosyne.sqlite`) are snapshotted consistently without copying transient lock/token files or `.env` secrets. Every restored member is SHA-256 verified and checked with `PRAGMA integrity_check`.

```powershell
# Create timestamped verified zip under artifacts/backups/
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\backup.ps1 -Action backup

# Restore into a clean directory (never overwrites non-empty directories by default)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\backup.ps1 -Action restore -Archive artifacts\backups\aether-backup-YYYYMMDD-HHMMSSZ.zip -TargetDir C:\Temp\aether-restore
```

## 3. Troubleshooting

- **Port 8765 occupied**: `scripts/start.ps1` probes `8766..8815` automatically without terminating unrelated processes and prints the selected URL. Pass `-StrictPort` to fail instead of selecting an alternate port.
- **`ladybugdb: incompatible` in `aether doctor`**: Expected on Windows hosts lacking OpenSSL 3 `libssl-3-x64.dll` in Python 3.12's DLL search path (`BUG-008`). AETHER automatically activates the Ch. 28.1 rebuildable isolated `SqliteAdjacencyGraphStore` fallback (`memory/graph/<gen>/mnemosyne.sqlite`).
- **`tex_compiler: not_installed`**: Install MiKTeX or TeX Live (`xelatex` / `pdflatex` on `PATH`) for compiled `paper.pdf` generation (`REL-011`). Even without a TeX binary, AETHER verifies citations, figures, and escaped `.tex` source inside `output/` bundles.
- **Corrupt projection or interrupted worker**: Restarting the worker automatically releases/reclaims stale leases and resumes from the last committed SQLite/LangGraph checkpoint; graph projections and hybrid vector indexes can be rebuilt cleanly from canonical SQLite via `/memory/` or `/evidence/`.

## 4. Release Verification

Run `scripts/verify-release.ps1` (add `-IncludeLive` to run authorized opt-in live Gemini/provider checks) to emit an immutable timestamped verification bundle under `artifacts/release/<build-id>/` containing:
- `release-report.json` & `RELEASE_REPORT.md`
- `backend.xml`, `coverage.xml`, `browser.xml`, optional `live.xml`
- `retrieval-evaluation.json`, `performance.json`, `recovery-drill.json`, `startup-clean-install.json`, `dependency-security.json`
- `sample-workspace-export/`, `visual-review.md`, `screenshots/`
