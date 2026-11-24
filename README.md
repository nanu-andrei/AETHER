# AETHER / AGY development kit

AETHER: Observatory of Knowledge. This is an Antigravity-ready engineering workspace, **not the finished application**. The entire prior specification v4.1 is preserved, with chapter references, development skills, specialist agents, runtime skill seeds and release contract. No paid services or Docker required by design.

## Quick start (Windows PowerShell)

1. Extract ZIP into a new writable directory, open PowerShell in `AETHER_AGY_DEVELOPMENT_KIT` (the folder containing AGENTS.md). Do not copy over a working project blindly.
2. Have Python 3.12 and Antigravity CLI installed/authenticated. Node LTS and compiler are later prerequisites; no installation or network call is made by the verifier.
3. Run:

```powershell
python scripts/verify-kit.py
agy --model gemini-4-hydrogen-xhigh
```

If model is unavailable, inspect `/model` and select an available free model; do not upgrade or spend money. In agy use `/skills`, `/agents`, `/mcp` to verify discovery, then paste the contents of `START_PROMPT.md`. Or invoke `/aether-master` and give the start prompt. Keep the project root as the workspace. Do not start by asking for a giant one-shot implementation.

To resume after quota/session limits: reopen same root, read `HANDOFF.md`, ask agent to continue first unfinished task in `TASKS.md` after checking evidence. Do not reset ledgers.

## Layout
- `AGENTS.md`: always-on constraints and release rules.
- `.agents/skills/`: ten implementation skills; `.agents/agents/`: seven specialist roles.
- `skills/`: 25 runtime research skill seeds (not automatically loaded by agy; AETHER must wire them into its own registry and validate them).
- `docs/ENGINEERING_SPECIFICATION.md`: original full spec; `docs/REFERENCE_INDEX.md`: 39 focused reference chapters.
- `docs/AGY_ADAPTER.md`: current client setup, model, MCP and free usage.
- `docs/requirements.json`: initial gate ledger including 32 mandatory gates, 20 stage IDs and nine screen IDs; expand actual test maps and tool IDs during implementation.
- `scripts/verify-kit.py`: structural integrity and baseline hash check. `scripts/check-release-ledger.py`: conservative starter gate checker, NOT a full verifier. `scripts/configure-mcp.py`: opt-in setup. Product-specific `verify-release.ps1` must be implemented by coding agent.
- Persistent root ledgers track real progress across coding sessions.

## MCP setup
Both definitions initially disabled, deliberately. Configure after frontend scaffold and with your consent, see `docs/AGY_ADAPTER.md`. No hardcoded secret. 21st requires its own free key, React Bits uses the shadcn MCP and free registry. No runtime dependence. No paid AI generation.

## Release status
Kit can be checked locally, but application is NOT_STARTED and all product gates NOT_RUN. Actual Gemini key, paper rights, available models, Windows startup, UI and scientific quality are not validated by this archive. The agent must implement and test them. No fabricated PASS.
