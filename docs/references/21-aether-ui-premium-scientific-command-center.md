# AETHER v4.1 reference / chapter 21

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 21. AETHER UI — premium scientific command center

### 21.1 Product direction

Build something that feels like Linear meets a high-end scientific mission-control station, with a cinematic spatial identity and dense but legible research tooling. **Not a generic dashboard template, not a wall of purple gradients, not a chat UI.** The interface must show the research graph, evidence chain, actual experiments and manuscript as first-class objects. Create a distinctive AETHER wordmark with a restrained spectral-line motif, animated only on the welcome screen. Default dark mode with a full light/document-reading theme. No default shadcn appearance left untouched. Use a consistent component system instead of pasting unrelated showcase cards together.

Design tokens (starting values, verify contrast):

```css
/* web/styles/tokens.css */
:root {
  --bg: #080b12; --surface: #101620; --surface-raised: #151d2a;
  --border: #2a3546; --text: #eef3fa; --muted: #9baac0;
  --accent: #69d6ff; --secondary: #a99cff; --success: #51d6a7;
  --warning: #f0ba66; --danger: #ff8190; --focus: #8ce3ff;
  --radius: 12px; --shadow: 0 12px 40px #0005;
  color-scheme: dark;
}
[data-theme='light'] {
  --bg: #f4f6fa; --surface: #fff; --surface-raised: #edf1f8;
  --border: #c3cbd8; --text: #182132; --muted: #4c5c70;
  --accent: #006b91; --secondary: #5b43ad; --success: #08734d;
  --warning: #885100; --danger: #a91f38; --focus: #006b91;
  color-scheme: light;
}
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation-duration: .01ms !important; transition-duration: .01ms !important; scroll-behavior: auto !important; }
}
```

Use Tailwind token aliases/CSS variables rather than hardcoded colors. Fonts: self-hosted Geist or Inter for UI, a local monospace font for IDs/metrics, and a readable serif for manuscript preview if desired; retain licenses. Use 4/8px spacing grid, 12px radius panels, 1px borders, subtle inner highlights; active status indicated by shape/icon/text as well as color. Desktop 1440px baseline, 1920px comfortable, 1024px condensed with collapsible panels, mobile usable in stacked mode. Prefer true whitespace and hierarchy over excessive bento cards. Keep evidence text and manuscript reading background neutral, no animated textures behind long passages. Include a distraction-free writing mode.

### 21.2 Navigation and screen specifications

Global shell: 232px collapsible left rail, top command bar 56–64px, flexible main workspace, optional 340px right inspector, collapsible bottom activity drawer. Project switcher, breadcrumb, health/quota indicator, search/command palette (`Ctrl+K`), theme and reduced-effects toggle. Keyboard navigation, skip link and visible focus. Every screen has actual empty/loading/error/partial/stale states and actions. Implement static routes with project/run query parameters; use Suspense for search params where required by static export. Browser refresh preserves selected project, route and server state without relying on local storage for authoritative data.

| Screen | Detailed composition and interactions |
|---|---|
| `/` Project launchpad | Atmospheric hero with a single restrained React Bits effect; new project wizard with topic, selected DOI/title/PDFs, original-work upload, template and consent; project list with real stage/status, resume and open actions; show provider health |
| `/workspace/` Mission control | Full live React Flow DAG grouped into five phases, center stage graph, right stage inspector (skill version, allowed tools, inputs, output refs, timings and error details), bottom live activity log; top run controls (start, safe pause, resume, cancel), completion count and quota hold; select node to inspect real attempts and reroute reasons |
| `/library/` Literature vault | Search/filter paper table with pinned/selected markers, DOI, year, venue, source version, OA/acquisition status, parse quality and relevance rationale; side PDF preview with page navigation; bulk selection with confirmation; missing/ambiguous/retracted source warnings; add local PDF |
| `/evidence/` Evidence atlas | Hybrid search bar + collection/source/section filters, ranked evidence cards with sparse/dense/RRF/rerank diagnostics, support/contradiction markers; side PDF viewer opens exact source page and highlight if reliable; alternate list and relationship graph linking claim→evidence→paper; evidence IDs copyable, no invented confidence percentages |
| `/experiments/` Experiment laboratory | Dataset inventory, approved recipe selector, parameters and consent, experiment run table, ECharts line/scatter/bar charts with units and captions, uncertainty and sample counts, export CSV and vector figures; chart selection links to stored result ID and dataset manifest |
| `/manuscript/` Manuscript studio | Section tree left, rich structured editor center, claim/citation inspector right; split editor/preview; evidence insertion from approved IDs; review markers and inline issue navigation; diff view for agent revisions; accept/reject suggestions; optimistic edit conflict resolution; page preview and stale PDF status; focus mode |
| `/review/` Review tribunal | Critical blockers first, severity filters, unresolved claim list, reviewer findings, original work vs literature verification, revision timeline, approval cards with exact content hash, user rationale and final approval; export disabled with specific reasons until gates pass |
| `/settings/` System control | Model/provider capabilities and rate caps, local model device/batch size, retrieval configuration, template, approved data categories, storage path status, security, logs and diagnostics; secret inputs masked; no raw API key returned to browser |

Use React Flow (`@xyflow/react`) with typed custom nodes, static layout derived from the workflow manifest, zoom/minimap, pan and keyboard/list equivalent. Edges encode actual transitions; animated edges only for current active transitions; revision loops dashed. Stage statuses `pending`, `running`, `succeeded`, `failed`, `blocked`, `waiting_approval`, `waiting_quota`, `cancelled`, `stale`; backend enum authoritative. Inspector shows user-readable action summaries, not reasoning trace. A stage can have multiple attempts; show history instead of replacing an error silently.

```tsx
// web/features/workflow/workflow-canvas.tsx — original React Flow adaptation
'use client';
import { ReactFlow, Background, Controls, MiniMap, Handle, Position,
  type Node, type NodeProps, type Edge } from '@xyflow/react';
import '@xyflow/react/dist/style.css';

type StageData = { title: string; status: string; attempts: number; subtitle: string };
type StageNode = Node<StageData, 'stage'>;
function Stage({ data }: NodeProps<StageNode>) {
  return <div className="stage-node" data-status={data.status}>
    <Handle type="target" position={Position.Top} />
    <div className="stage-title">{data.title}</div>
    <div className="stage-subtitle">{data.subtitle}</div>
    <div className="stage-status">{data.status.replaceAll('_', ' ')} · {data.attempts} attempts</div>
    <Handle type="source" position={Position.Bottom} />
  </div>;
}
const nodeTypes = { stage: Stage };
export function WorkflowCanvas({ nodes, edges, select }: {
  nodes: StageNode[]; edges: Edge[]; select: (id: string) => void;
}) {
  return <div className="h-full min-h-[420px] w-full" aria-label="Research workflow">
    <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes}
      nodesDraggable={false} nodesConnectable={false} fitView
      onNodeClick={(_, node) => select(node.id)}>
      <Background gap={28} size={1} /><MiniMap pannable zoomable /><Controls />
    </ReactFlow>
  </div>;
}
```

Implement accessible parallel stage list with buttons and same selected-stage state. Derive `nodes`/`edges` from actual backend manifest and snapshot. Never hardcode demo progress in production. Use ELK/Dagre only if graph complexity warrants; initial layout deterministic and stable between status events.

Manuscript editor: use a structured editor (TipTap/ProseMirror with custom nodes for citations/results, or Monaco as explicit source/JSON editing and readonly rendered preview; choose TipTap for primary rich authoring). Add `@tiptap/react`, `@tiptap/starter-kit` and appropriate extensions if choosing TipTap. Ensure AST conversion preserves citation/result IDs and unsupported blocks; no lossy HTML roundtrip. Edits autosave with debounce and expected revision; display saving/saved/conflict states. On conflict show local draft vs server revision and provide manual merge, never silently overwrite. PDF.js web worker packaged locally; use Next dynamic client-only loading for browser APIs and static export compatibility. Do not highlight a fabricated bounding box when parser supplies only page and text: open page with exact text in inspector. ECharts lazy-load charts, limit displayed points via documented display-only downsampling, retain full resolution for export/analysis. Use accessible tables as chart alternatives.

### 21.3 Motion and effects — bombastic, not obnoxious

- Welcome screen: subtle dark aurora/light rays or grid distortion, one reveal of wordmark and headline, spectral sweep on new-project card. No looping intro or forced scroll. Use React Bits effects as source-controlled components, not videos/screenshots.
- Workspace: single active stage ring or beam, pulse only on actual transition, edges animate for active route. Stage completion triggers short 150–250ms glow; persistent status becomes static. No full-screen WebGL in the working editor.
- Evidence atlas: elegant reveal of retrieved cards, subtle shared layout transition when an evidence card opens; no animation during fast scroll or typing.
- Review: structured status transitions, critical issues prominent with clear text. Export success may show a brief tasteful reveal; no success animation on failed export.
- Motion (React) for layout transitions, `LazyMotion` where compatible, transform/opacity only for frequent updates. No forced parallax on core flows. Respect `prefers-reduced-motion`, user graphics toggle, tab visibility, WebGL context loss and low-power devices; provide CSS/static fallback. Limit to one expensive animated canvas per visible view; dispose GPU resources on unmount; pause offscreen via IntersectionObserver. Avoid flashing. Never compromise pointer events or text contrast.

Example boundary for third-party decorative effects; import only after reviewing actual component API and source:

```tsx
'use client';
import { useEffect, useState } from 'react';
import dynamic from 'next/dynamic';
import { useReducedMotion } from 'motion/react';
// This is our adapter, not a claimed upstream API; implement with chosen React Bits component.
const SpectralBackdrop = dynamic(() => import('./spectral-backdrop'), { ssr: false });
export function HeroAtmosphere({ effectsEnabled }: { effectsEnabled: boolean }) {
  const reduced = useReducedMotion();
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    const update = () => setVisible(!document.hidden);
    update(); document.addEventListener('visibilitychange', update);
    return () => document.removeEventListener('visibilitychange', update);
  }, []);
  return <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
    {effectsEnabled && reduced === false && visible ? <SpectralBackdrop /> : <div className="static-spectral-gradient" />}
  </div>;
}
```

### 21.4 REQUIRED development MCP integrations: 21st.dev and React Bits

**Both integrations are mandatory component-discovery tools for the implementation coding agent, not production dependencies of the scientific agent.** Use them to design and source the premium UI. They must not gain access to project research, Gemini credentials, paper text, datasets, or the production agent tool registry. Use generic design prompts and synthetic fixtures only. The research worker must operate without MCP credentials or registry network access after installation/build. Do not add a paid dependency merely to satisfy this requirement.

#### 21st.dev (unified 21st MCP, formerly Magic)

Official current setup: https://docs.21st.dev/mcp and https://github.com/21st-dev/magic-mcp/blob/main/llms-install.md (checked 2026-11-24). Use the current CLI, not a new installation of the deprecated compatibility package. Select the actual coding agent client, e.g.:

```powershell
# Run in development, with user consent for external connection. Choose ONE client.
npx @21st-dev/cli@latest init --client codex
# Alternatives: --client claude, --client cursor, --client vscode, --client windsurf
```

For clients using JSON HTTP MCP configs, the documented endpoint and header are as follows (illustrative config; inject actual key securely through the client's supported secret mechanism, never commit it):

```json
{
  "mcpServers": {
    "21st": {
      "url": "https://21st.dev/api/mcp",
      "headers": { "x-api-key": "YOUR_21ST_API_KEY" }
    }
  }
}
```

Use the key obtained by the user from https://21st.dev/mcp. Gemini credentials cannot authenticate 21st. Restart/reload client and discover actual available tools; use search, inspiration and component retrieval capabilities where enabled. Confirm account entitlement, especially for hosted generation; use retrieved source with the existing coding agent when available without an additional paid plan. Do not invoke hosted generation unless explicitly authorized and confirmed free for this account. If credentials/entitlements are unavailable, record the blocker, use the publicly accessible component catalog where permitted, and continue with original local components. Never claim successful MCP calls without evidence. Avoid legacy tool names and schema guesses; call MCP discovery (`tools/list`) and obey returned schemas.

#### React Bits (free registry through shadcn MCP)

Use the upstream open-source repository https://github.com/DavidHDev/react-bits and official shadcn MCP docs https://ui.shadcn.com/docs/mcp. The free React Bits registry is supported by shadcn MCP; do **not** require React Bits Pro or its paid-license MCP. From `web/`, initialize the shadcn configuration if it does not exist, then merge this registry entry into `components.json` (retain existing aliases/styles):

```json
{
  "registries": {
    "@react-bits": "https://reactbits.dev/r/{name}.json"
  }
}
```

```powershell
cd web
npx shadcn@latest init
# Choose one client; if already initialized skip init above.
npx shadcn@latest mcp init --client cursor
# Free component installation example verified in upstream README:
npx shadcn@latest add @react-bits/SplitText-TS-TW
```

For Cursor or Claude Code, merge the following local stdio server into the appropriate client configuration (e.g. `.cursor/mcp.json` or `.mcp.json`); set workspace/CWD to `web/` using client-supported configuration if needed. For VS Code use its `servers` config; for Codex use its TOML config below. Do not overwrite existing user settings.

```json
{
  "mcpServers": {
    "shadcn": {
      "command": "npx",
      "args": ["shadcn@latest", "mcp"]
    }
  }
}
```

```toml
# Codex ~/.codex/config.toml; merge, don't replace unrelated settings
[mcp_servers.shadcn]
command = "npx"
args = ["shadcn@latest", "mcp"]
```

Run client from the frontend directory or verify the server resolves the correct `components.json`. Ask MCP to list/search `@react-bits`, inspect source and install the selected TypeScript/Tailwind variants. Candidate effects to discover (verify names and variants before installing): Aurora or Light Rays for welcome atmosphere, Split Text for headline, subtle animated border or spotlight for selected stage/card, restrained click/hover effect for primary action. No requirement to install all effects. Discover actual registry IDs; do not fabricate CLI commands for unverified component names. Check each source license, attribution and transitive dependencies. Copy installed components into reviewed local source under `web/components/effects/` or adapters under that path. Inspect for network calls, telemetry, scripts, external assets and unbounded animation loops; remove/reject unsafe code, respect license, and pin package versions. Keep a fallback plain component for each decorative effect.

#### Mandatory coding-agent MCP workflow and provenance

1. Before implementing the UI, connect both servers using client configuration, inspect available tools and record readiness; ask user for a 21st key only if required, without halting unrelated backend work.
2. Use 21st for design-system references and functional components: command menu, resizable inspector, dense table, status badges, timeline and document editor shell. Ask for accessible TS/Tailwind components matching the AETHER design tokens. Use React Bits through shadcn MCP for animation/effect discovery. Search at least three alternatives for key shell/hero composition; compare usability and code quality, not just screenshots.
3. Retrieve source, inspect license and actual API, then install/adapt one component at a time. Never blindly execute returned commands or use a component whose terms do not allow this project. Do not send unpublished research in prompts. Use the existing synthetic fixture data only.
4. Normalize variants, spacing, colors, focus states, loading/error behaviors and motion to the local design system. Replace demo text/metrics with typed backend DTOs. Do not import entire unrelated templates. Build composable primitives and wrappers, keep third-party effects opt-out.
5. Track provenance in `web/docs/component-sources.json`: registry, item ID, source URL, license, retrieved_at, source revision/hash when available, installed path, dependencies, changes and accessibility/performance review. Record MCP unavailable/fallback honestly in `docs/IMPLEMENTATION_STATUS.md`.
6. Run lint, TS build, component tests, keyboard tests, reduced-motion and Playwright visual checks after every installation. Final production build must not require MCP, registry account or network calls for UI assets.

Example design brief to pass to the development MCP (not the runtime model):

> Find accessible React/TypeScript/Tailwind command-center components with an editorial, scientific, dark obsidian-and-ice-cyan aesthetic. Need a project switcher, keyboard command palette, three-pane evidence workspace, timeline, dense research table, resizable inspector and a restrained spectral hero. Return component source and dependency/license metadata, no backend assumptions. Use fictional sample research only. Prefer free components, no remote scripts, no paid generation. For React Bits discover a single atmospheric background and a headline reveal that degrade cleanly under reduced motion.

### 21.5 Frontend installation and production packaging

Use Node LTS compatible with pinned Next. Example bootstrap (resolve and lock actual versions; commands are starting points):

```powershell
npx create-next-app@latest web --typescript --tailwind --eslint --app --use-npm
cd web
npm install @tanstack/react-query zustand @xyflow/react motion echarts echarts-for-react
npm install lucide-react zod pdfjs-dist @tiptap/react @tiptap/starter-kit
npm install -D openapi-typescript vitest @testing-library/react @testing-library/jest-dom @playwright/test @axe-core/playwright
# If using Monaco as optional source editor, add monaco-editor and package worker assets locally.
# Initialize shadcn and both development MCP integrations as specified in 21.4.
```

```ts
// web/next.config.ts
import type { NextConfig } from 'next';
const config: NextConfig = { output: 'export', trailingSlash: true, images: { unoptimized: true } };
export default config;
```

Configure same-origin API in exported frontend, no Next server actions, no runtime dynamic routes. In development, use an explicit proxy compatible with chosen Next version or run FastAPI separately with restricted CORS and credentials; document actual commands. Production `npm run build` emits `out/`; serve static assets and known static routes via FastAPI AFTER API routers, no catch-all swallowing `/api/v1` errors. Verify deep-link reload and `/workspace/?project=...&run=...`. Use `npm ci` after lock. Do not use remote CDN assets for PDF.js workers, fonts or design effects. Include `scripts/dev.ps1`, `build.ps1`, `start.ps1` and `test.ps1` using subprocess handles, safe shutdown, worker lock and clear prerequisites. CLI continues to work without a frontend build.
