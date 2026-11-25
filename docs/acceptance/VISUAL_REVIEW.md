# AETHER Visual Review Ledger (M8 — Observatory of Knowledge)

- **Reference Specification**: `docs/references/26-visual-definition-of-done-the-aether-first-impression.md`
- **Component Provenance**: `web/docs/component-sources.json`
- **Audit Harness**: `web/tests/e2e/m8-visual-audit.spec.ts` (`9/9` Playwright E2E passing)
- **Measured Browser Artifacts**: `artifacts/screenshots/m8/`

## 1. Visual & Functional Inspection Checklist (Observed)

| Check | Scope | Evidence / Screenshots Inspected | Result |
|---|---|---|---|
| **Above-the-fold first impression** (`1440x900`, `1920x1080`) | Launchpad hero (`clamp(2.25rem, 3.8vw, 3.5rem)` Newsreader display H1), localized `ObservatoryHeroField`, decisive primary `New project` CTA, 3-pillar summary cards, capabilities summary & persisted projects | `01-launchpad-desktop-1440.png` | PASS |
| **Nine-screen coherence** (`1440x900` dark) | Launchpad, Mission Control (`@xyflow/react`), Literature Vault, Evidence Atlas, Experiment Lab (`echarts`), Manuscript Studio (`@tiptap/react`), Review Tribunal, Mnemosyne Atlas (`@xyflow/react`), System Control | `01-launchpad-desktop-1440.png` through `09-settings-desktop-1440.png` | PASS |
| **Light theme & AA contrast** (`1440x900` light) | Persistent Light/Obsidian toggle (`--accent: #00587a`, `--accent-fg: #ffffff`), tinted active chips (`>= 4.5:1`), primary CTA contrast | `01-launchpad-light-1440.png`, `06-manuscript-light-1440.png` | PASS |
| **Low-effects & reduced-motion fallback** | Shell `Low effects` toggle (`[data-effects="low"]`), OS `prefers-reduced-motion: reduce`, WebGL-free static astrolabe SVG/CSS mode | `01-launchpad-low-effects-1440.png` | PASS |
| **Responsive & zero horizontal overflow** | Tablet (`1024x768`) & Mobile (`390x844`) responsive header drawer (`00-mobile-drawer-390.png`) and full 9-route `scrollWidth <= innerWidth + 1` sweep | `01-launchpad-mobile-390.png`, `00-mobile-drawer-390.png`, `02-workspace-tablet-1024.png` | PASS |
| **WCAG AA Accessibility (`@axe-core/playwright`)** | All 9 desktop routes (dark) + Launchpad & Manuscript (light), keyboard `tabIndex={0}` scrollable regions, TipTap `aria-label`, matching accessible button labels | `artifacts/screenshots/m8/audit-metrics.json` (`axeViolations: 0` across all audited routes) | PASS |
| **Network isolation & runtime cleanliness** | Zero non-loopback requests, zero `console.error`, zero `pageerror`, zero CSP violations | Playwright event listeners (`m0`–`m8`) | PASS |
| **Initial shell JS bundle budget** (`<= 350 KiB`) | 11 shell script chunks in `web/out/index.html` (`750.7 KiB` raw, `227.2 KiB` gzipped) | Build chunk measurement | PASS |

## 2. Per-Route Load Timing Summary (`artifacts/screenshots/m8/audit-metrics.json`)

| Route | Screen | Load Time (ms) | Horizontal Overflow | Axe Violations |
|---|---|---|---|---|
| `/` | UI-01 Launchpad | 88 ms | `false` | 0 |
| `/workspace/` | UI-02 Mission control | 80 ms | `false` | 0 |
| `/library/` | UI-03 Literature vault | 98 ms | `false` | 0 |
| `/evidence/` | UI-04 Evidence atlas | 71 ms | `false` | 0 |
| `/experiments/` | UI-05 Experiment lab | 91 ms | `false` | 0 |
| `/manuscript/` | UI-06 Manuscript studio | 107 ms | `false` | 0 |
| `/review/` | UI-07 Review tribunal | 70 ms | `false` | 0 |
| `/memory/` | UI-09 Mnemosyne | 90 ms | `false` | 0 |
| `/settings/` | UI-08 System control | 69 ms | `false` | 0 |

## 3. Defects Caught & Fixed During M8 Audit

1. **`react-hooks/set-state-in-effect` in React 19**: Replaced synchronous effect `setState` in `aether-shell.tsx` and `observatory-hero-field.tsx` with `useSyncExternalStore` and path-derived drawer state.
2. **Axe `label-content-name-mismatch` on Effects toggle**: Aligned `aria-label` to include exact visible text (`"Full effects..."` / `"Low effects..."`).
3. **Axe `scrollable-region-focusable` across routes**: Added `tabIndex={0}` and accessible region/list labels to 11 scrollable overflow containers across `experiments`, `manuscript`, `memory`, `settings`, `workspace`, and `pdf-preview-canvas`.
4. **Axe `aria-input-field-name` on TipTap ProseMirror**: Added `editorProps.attributes["aria-label"]` to `ManuscriptSectionComposer`.
5. **Axe `color-contrast` in Light theme (`4.44:1` on tinted chip `#cfe1ea`)**: Darkened Light-mode `--accent`/`--focus` from `#006b91` to `#00587a` and introduced `--accent-fg` (`#ffffff` in Light, `#06121a` in Dark) across primary CTAs.
6. **Mobile (`390x844`) horizontal overflow on UI-05..UI-09**: Added responsive mobile drawer nav in `AetherShell`, `max-w-full min-w-0` on project `<select>` dropdowns, `min-w-0` on CSS Grid children, `flex-wrap` on inline forms, and `break-all` on long SHA-256 hashes and dataset paths.
