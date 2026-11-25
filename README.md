# AETHER — Observatory of Knowledge

Local-first scientific research workbench combining a 20-stage LangGraph orchestration engine, scoped Deep Agents, SQLite canonical storage, isolated hybrid RAG (Qdrant + FTS5 + cross-encoder reranking), deterministic numerical analysis recipes, Mnemosyne graph memory with Obsidian Markdown export, Scriptorium ranked-venue writing intelligence, and a 9-screen static Next.js Observatory UI.

- **Operating System**: Windows 11 (local loopback only; no Docker, no OpenAI dependency, no paid fallback)
- **Python Runtime**: Python 3.12 inside `.venv` (`requirements.lock`)
- **LLM Inference**: Free-tier Gemini Developer API (`allow_external_llm=False` by default until explicitly enabled)

## Prerequisites

1. **Python 3.12** installed locally (`py -3.12`).
2. **Node.js LTS + npm** (used for frontend static build and Playwright checks).
3. **Microsoft Edge** (for production Playwright browser audit).
4. Optional for PDF compilation (`REL-011`): a local TeX installation (`xelatex` or `pdflatex` on `PATH`). When absent, AETHER generates and exports verified Markdown, escaped `.tex`, BibTeX, Matplotlib PNG/SVG figures, review reports, and reproducibility manifests cleanly while reporting `compiler_unavailable` honestly.

## Setup & First Launch

```powershell
# 1. Bootstrap .venv, install locked Python + Node dependencies, and verify local readiness
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup.ps1

# 2. Build the static Next.js Observatory frontend into web/out/
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1

# 3. Launch AETHER API + durable worker and open http://127.0.0.1:8765/
Launch-AETHER.cmd
```

If Windows PowerShell script execution policy blocks `scripts\start.ps1`, approve local scripts once for your user:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

Or run the verified `.venv` entrypoints directly:

```powershell
.\.venv\Scripts\python.exe -m aether.cli worker
.\.venv\Scripts\python.exe -m aether.cli serve --bootstrap-file projects\.runtime\bootstrap.token
```

## Offline Sample vs. Live Gemini Mode

- **First-run local / sample mode (`allow_external_llm=False`)**: Works completely offline without a Gemini key. Use **Sample workspace · synthetic research** from the Launchpad (`/`) to exercise document parsing, hybrid indexing, deterministic statistics, claim verification, manuscript authoring, Mnemosyne graph memory, and export bundles. Synthetic fixtures are explicitly watermarked and never treated as original scientific findings.
- **Live Gemini free-tier mode**: Configure `GEMINI_API_KEY` (and optionally `AETHER_GEMINI_MODEL`) in `.env` or **System Control** (`/settings/`), test the connection explicitly, and set `AETHER_ALLOW_EXTERNAL_LLM=true` only after reviewing the Gemini Developer API free-tier notice.

## Common Operations

| Action | Command |
|---|---|
| Stop owned API + worker processes | `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\stop.ps1` |
| System readiness diagnostics | `.\.venv\Scripts\python.exe -m aether.cli doctor` |
| Live Gemini + provider probe | `.\.venv\Scripts\python.exe -m aether.cli doctor --live` |
| Run full offline + frontend suite | `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\test.ps1` |
| Backup projects & SQLite DBs | `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\backup.ps1 -Action backup` |
| Restore verified backup | `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\backup.ps1 -Action restore -Archive <zip> -TargetDir <empty-dir>` |
| Full release verification bundle | `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\verify-release.ps1` |

See [docs/USER_GUIDE.md](docs/USER_GUIDE.md) for detailed architecture, backup/restore drills, troubleshooting, and release gate interpretation.
