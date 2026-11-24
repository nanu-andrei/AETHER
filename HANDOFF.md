# Handoff

- **Current Milestone Complete**: **M0 — Environment, bootstrap and contracts** (verified cleanly offline, Playwright Edge + Axe on custom Windows port `9012`, and opt-in free-tier Gemini live smoke on `gemini-3.5-flash-lite`).
- **Next Action**: Immediately execute **M1 — Real vertical slice** (`docs/references/13..20`):
  1. Read Milestone M1 references (`docs/references/13..20`) via `read_file` and consult `backend-engineering`, `agent-engineering`, and `rag-engineering` skills.
  2. Build real vertical slice under `src/aether/`:
     - Deterministic licensed PDF + synthetic CSV project fixtures (`tests/fixtures/`).
     - `src/aether/worker/` single durable OS-locked (`filelock`) research worker with SQLite heartbeat/lease, stale lease recovery, cancellation, and SSE progress events.
     - `src/aether/workflow/` LangGraph pipeline using `SqliteSaver` (`checkpoints.sqlite`), bounded vertical path through scope -> fixture ingest -> parse -> chunk/FTS5+Qdrant index -> evidence claim extraction -> one evidence-linked section -> durable approval/quota hold & crash/resume.
     - `src/aether/parsing/`, `src/aether/retrieval/`, `src/aether/agents/` minimal real M1 implementations wired through `ProjectService` & FastAPI routes (`/api/v1/projects/{id}/runs`, approvals, SSE stream).
     - Real Launchpad (`/`), Mission Control (`/workspace/`), and System Control (`/settings/`) UI wiring against live persisted FastAPI data and Playwright interactive E2E test.
- **Active Environment Notes**:
  - Use `.\.venv\Scripts\python.exe` exclusively (Python 3.12.10).
  - Open deferred bug `BUG-008`: `ladybug 0.22.3` lacks OpenSSL 3 runtime DLLs on Windows PATH (`doctor` marks `ladybugdb: incompatible`); keep `research.sqlite` canonical and resolve in M6.
  - `tex_compiler` not installed on Windows PATH; LaTeX/PDF compilation belongs in M5/M10.
  - `.agents/mcp_config.json` has `shadcn-react-bits` enabled cleanly; actual MCP discovery requires `/mcp` reload or before M8 visual enrichment.
