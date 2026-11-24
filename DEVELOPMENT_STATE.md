# Development state

- Current baseline commit: `c8a3ccf` (`chore: establish AETHER kit baseline`; M0 commit pending immediately after ledger write)
- Completed scope: **M0 — Environment, bootstrap and contracts**
  - Python 3.12.10 `.venv` + pinned `pyproject.toml` / `requirements.lock` (`pip check` clean).
  - Canonical `src/aether/` contracts: domain statuses/errors/IDs/schemas, `Settings` & strict `project.yaml` validator, crash-safe atomic content-addressed blob storage, `filelock` process lock, SQLite WAL migrations (`catalog.sqlite` & `research.sqlite`), registry parity (`20` stages, `5` aux skills, `25` runtime skills, `113` tools: `65` LLM-visible / `48` internal), `probe_gemini_live` & free-tier allowlist (`src/aether/llm/`), `run_doctor` + `ProjectService`, loopback Host/Origin/CSRF/SHA-256 CSP security middleware, FastAPI `/api/v1/*` routes + Typer CLI, PowerShell lifecycle scripts (`scripts/{setup,build,test,start,stop}.ps1`) and `Launch-AETHER.cmd`.
  - Next.js 16.4.6 static-export (`output: "export"`) Observatory 9-screen shell (`web/app/{page.tsx,workspace,library,evidence,experiments,manuscript,review,memory,settings}`) with self-hosted `@fontsource` fonts, OpenAPI-generated `web/lib/openapi-types.ts`, Vitest + Playwright Edge + Axe verification.
  - Architecture (`docs/ARCHITECTURE_M0.md`, `docs/acceptance/{requirements.yaml,TRACEABILITY.md}`) and independent `security-reviewer` sign-off (`PASS`, 0 open findings).
- Verification status:
  - Offline checks (`scripts/test.ps1`): `pip check` PASS, `ruff check` PASS, `mypy` (35 files) PASS, `pytest -m "not live"` (`25 passed, 1 deselected`), `eslint`, `tsc --noEmit`, `vitest` (`1 passed`), `next build` (`12/12` static pages) PASS.
  - Non-default port launch + browser E2E (`scripts/start.ps1 -Port 9012 -NoBrowser` -> Playwright Edge + Axe across all 9 routes + SPA `<Link>` navigation -> `scripts/stop.ps1`): PASS (0 CSP violations, 0 console/page errors, 0 WCAG violations).
  - Live free-tier Gemini (`aether doctor --live` & `pytest tests/live/test_gemini_smoke.py -m live`): PASS (`gemini-3.5-flash-lite`, structured output `SmokeProbeOutput`).
- Runtime Gemini: Key configured (`GEMINI_API_KEY` present, `.env` never read/committed); verified free-tier models listed and `gemini-3.5-flash-lite` structured output smoke passed (`allow_external_llm` remains `False` by default).
- agy/MCP: `21st` MCP configured; `@react-bits` registry added to `web/components.json` and `shadcn-react-bits` enabled in `.agents/mcp_config.json` (tool activation occurs on next MCP reload / before M8).
- Known environment incompatibilities/warnings recorded cleanly:
  - `ladybugdb` (`ladybug 0.22.3`): `incompatible` (`libssl-3-x64.dll` / `libcrypto-3-x64.dll` missing on Windows PATH; deferred to M6 `BUG-008`).
  - `tex_compiler`: `not_installed` on host PATH (source-only LaTeX/BibTeX export unaffected; PDF compilation gate in M5/M10 will install `tectonic` or `MiKTeX` / flag if absent).
- Release: `NOT_RUN` (`check-release-ledger.py` correctly reports 61 `NOT_RUN` items at M0; release gates evaluate from M1..M10).
- Next: **M1 — Real vertical slice** (`docs/references/13..20`: licensed synthetic/research PDF + CSV fixtures, real LangGraph 20-stage/vertical pipeline with `SqliteSaver`, single durable `filelock` worker, Docling/PyMuPDF parsing, FTS5 + Qdrant local indexing/retrieval, evidence-linked drafted section, durable human approval/quota hold & resume, real UI Launchpad/Mission Control state).
