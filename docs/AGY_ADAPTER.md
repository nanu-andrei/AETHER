# Antigravity CLI adapter (checked 2026-11-24)

Launch from this workspace root. `agy --model gemini-4-hydrogen-xhigh` selects the documented model ID; check `/model` if unavailable. Account access and usage are not guaranteed; no paid upgrade. Use `/skills`, `/agents`, `/mcp` to inspect actual discovery. Use `/skills reload` after skill updates. `AGENTS.md` applies automatically; direct child skill directories and agent Markdown files use YAML frontmatter. Custom agents use `model: inherit`, `subagent: true`, and default/sandbox permissions, not hardcoded provider IDs. Tool names vary by release; parent must verify actual tool availability and may execute the role itself if delegation is unavailable. Never bypass sandbox to get an agent running.

## MCP (workspace only)
The included `.agents/mcp_config.json` defines two **disabled** servers initially so first CLI launch cannot hang on missing frontend or credentials. Before UI milestone, initialize `web/` and merge the React Bits registry into `web/components.json`: `"registries": {"@react-bits": "https://reactbits.dev/r/{name}.json"}`. Run `python scripts/configure-mcp.py --react-bits` from root after reviewing command and installing Node; it sets cwd to absolute `web/` and enables the shadcn MCP. Verify `/mcp`, discover tools, search actual registry IDs. Use local reviewed TypeScript/Tailwind components. The helper configures `npx` on POSIX and `npx.cmd` on Windows; if the client cannot spawn a command shim, use documented `cmd.exe /d /c npx ...` or verified Node entry point. Do not execute arbitrary shell strings.

For 21st.dev get a free key at https://21st.dev/mcp and run `python scripts/configure-mcp.py --21st`. The helper prompts without echo and writes a workspace-local ignored config with the key. The secret is stored in plaintext locally by the client config; restrict file access, do not share or commit it, never print it, rotate if exposed. Use only if you consent to that storage; alternatively configure via `/mcp` yourself using `serverUrl: https://21st.dev/api/mcp` and `x-api-key` header. Both setup paths use Streamable HTTP (not `httpUrl`). Inspect current client auth support if it changes. Free 21st search and currently limited free code retrieval (2/day across surfaces, per official docs) are sufficient for inspiration; no paid generation or credit spending. If blocked, record it and implement original local components. Do not send research material to component MCPs. Restart/reload `/mcp`; inspect connection status and tool schema, not guessed tool names.

## Sources and compatibility
- https://antigravity.google/docs/customization-discovery/
- https://antigravity.google/docs/subagents
- https://antigravity.google/docs/mcp
- https://antigravity.google/docs/cli/headless/
- https://antigravity.google/docs/models
- https://docs.21st.dev/mcp
- https://ui.shadcn.com/docs/mcp
- https://reactbits.dev/
- https://github.com/DavidHDev/react-bits

These are client-side documentation references, not evidence that the user's installation has been exercised. No actual agy or MCP authentication was performed when packaging. The baseline chapter 21 includes examples for other clients; use this adapter instead. Recheck version-specific tool schema before invocation. Never use agy as runtime Gemini API or loop consumer accounts to evade limits.
