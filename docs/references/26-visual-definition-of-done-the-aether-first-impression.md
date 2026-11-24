# AETHER v4.1 reference / chapter 26

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 26. Visual definition of done — the AETHER first impression

The app must look and feel like a bespoke professional research instrument, not an AI-generated collection of cards. The first impression is a release requirement. This section expands chapter 21; it does not replace its eight functional screens. A screenshot of a dashboard is not an implementation. Every visual must reflect real data or be explicitly identified as decoration/synthetic sample content.

### 26.1 Art direction and opening sequence

Design concept: **The Observatory of Knowledge**. AETHER is a quiet, almost black scientific observatory with a glacial-cyan spectral signature, intricate but legible technical details, elegant editorial typography and purposeful motion. Think precision instruments and high-end creative software rather than a gaming HUD. Maintain a consistent visual language between the cinematic launchpad and the practical research workspaces.

- At desktop 1440×900, the first viewport contains the wordmark and command bar, a large editorial hero, local readiness summary, a clear `New project` primary action, an `Open sample workspace` secondary action and a real recent-project list/empty state. No scrolling required to start. Do not fill an empty first run with fake counters.
- Hero focal point: a single luminous interference/spectral field or abstract orbital structure using an inspected React Bits component or locally implemented equivalent. Layers: nearly black base, low-opacity technical grid, restrained atmospheric cyan glow, thin spectral lines and localized depth; crisp text above all effects. Keep the effect in the hero, not under the entire workspace. Do not imply this decorative graphic represents scientific measurements.
- Use a strong typographic hierarchy: confident 44–64px desktop hero headline, 16px explanatory copy, compact mono labels for technical metadata, 14–16px application text. Use fluid `clamp()` scaling, never compress critical labels below readable size. Use self-hosted fonts, tabular numbers and consistent alignment. Reserve uppercase tracking for short metadata, not paragraphs.
- First-load choreography: shell appears immediately; wordmark/reveal and hero fade/settle in over roughly 400–800ms total, primary action available immediately. No blocking splash, forced scroll sequence, fake initialization countdown or page-wide cursor takeover. On reduced motion show final composition instantly. Returning users can resume their last actual project and skip the welcome animation.
- Hover/press/focus: subtle illumination and displacement limited to interactive surfaces; never make controls shift enough to misclick. 120–220ms feedback transitions. Long-running tasks use actual event-driven indicators; animated spectral travel along a workflow edge only when the corresponding stage transition is active. Completed nodes settle into stable state. Warnings and failures have a clear semantic icon and label, not solely color.
- Navigation: no full page flash, predictable scroll restoration, fast command palette and instant visible response to clicks. Use skeleton geometry matching content; do not delay rendering for decorative animation. Keep manuscript and evidence text absolutely still while reading or editing. Avoid scroll hijacking, giant glowing borders on every card, gratuitous gradients, generic marketing illustrations, hover-only controls and multiple continuously running canvases.

### 26.2 Screen-specific visual and interaction acceptance

| Screen | Signature moment | Non-negotiable real interaction / inspection |
|---|---|---|
| Launchpad | Spectral hero and decisive project launcher; refined empty state | Create/import project, verify readiness and open actual persisted project; no fake metrics |
| Mission Control | Pan/zoom five-phase constellation of 20 actual stages, active signal path, docked inspector | Select node, inspect skill/attempt/error, start/pause/resume/cancel, watch genuine SSE changes and reconnect |
| Literature Vault | High-density editorial library, restrained publication cards/table, crisp PDF panel | Resolve selected paper, filter, pin, open correct PDF/page, handle unavailable source |
| Evidence Atlas | Elegant evidence graph with provenance branches, focused search result cards | Hybrid retrieval, support/contradiction toggle, select evidence, jump to exact source; accessible list equivalent |
| Experiment Laboratory | Instrument-grade plots with disciplined axis typography, captions and metric cards | Run approved recipe, inspect actual values and units, download matching CSV/plot; no random demo series in live project |
| Manuscript Studio | Calm three-pane writer with beautiful typeset preview, claim inspector and precise diff | Edit/save real revision, resolve conflict, inspect source/citation, invalidate stale approval and refresh export |
| Review Tribunal | Sharp issue hierarchy with meaningful severity, provenance trail and exact-revision approval | Inspect blocking claim, revise, reverify, approve exact content and test blocked/allowed export |
| System Control | Refined diagnostics panel, clear capabilities, provider/worker status and resource indicators | Test connection with consent, change approved settings, view logs and resolve blocker; masked secrets |

All eight screens require finished empty/loading/error/partial/healthy states; fixture mode requires a persistent visible sample label. In particular, the zero-project and no-key screens must look as intentionally designed as a populated dashboard. No TODOs, lorem ipsum, placeholder icons, disconnected navigation, non-functional mock buttons, disabled controls without explanation, unfinished default component styling or unhandled promise rejections. Each visible action must map to an actual API operation, local interaction or documented capability gate with a test ID.

### 26.3 MCP-driven design review and actual visual implementation

Before committing to the hero/shell, use the 21st.dev MCP and React Bits registry integration in section 21.4 to explore alternatives. Produce three **locally rendered** art direction explorations using synthetic data (one can be a minimal CSS fallback); compare visual cohesion, licenses, bundle weight, keyboard/accessibility and animation cost. Select one and document the decision, not three competing design systems. Do not ask the user to approve every aesthetic choice; make a coherent choice based on this brief and record it. Preserve both development integrations in the repository instructions. No external key required at application runtime. Do not fetch random scripts at runtime or use unlicensed component code. Every imported effect must have a lightweight equivalent if WebGL or advanced GPU features are unavailable.

Create a design-system showcase for development only (or an isolated test route not shipped in production) with tokens, typography, buttons, dense tables, statuses, form controls, dialogs, focus/error states, timeline, source/evidence cards and empty states. Implement shared primitives before all screen variations. Inspect their actual render, not just registry screenshots. Test theme contrast and focus visibility. Use the final design system on every route. Record component source/licensing decisions and selected variants in `web/docs/component-sources.json` and `docs/acceptance/VISUAL_REVIEW.md`.

### 26.4 Visual regression and manual inspection

Open and inspect the **built** application in a real browser. Capture full-resolution screenshots of all eight screens at 1440×900 and 1920×1080, plus 1024×768 and 390×844 responsive layouts; include launchpad no-key/empty, a populated synthetic workspace, active run, quota hold, blocked export and completed manuscript. Test light mode and reduced motion. Capture a 15–30 second local screen recording of launchpad → sample → active workflow → evidence source → manuscript → review. Recording contains only synthetic data; store locally in release artifacts. In addition, test 200% zoom, keyboard-only navigation, narrow viewports, long paper titles and long identifiers, and no WebGL. Check for horizontal page overflow, inaccessible controls, clipping, text collision, scrollbar traps, missing icons/assets and inconsistent colors. A visual snapshot catches regressions, not taste or usability; manually inspect the screenshots and rendered application.

Use deterministic fixture content, fixed viewport/device scale, pinned browser/font versions, stable timestamps and disabled animations for screenshot comparisons. Wait for fonts and actual UI readiness. Do not mask entire dynamic panels just to get a green screenshot; pin deterministic sample events, mask only genuinely volatile fields with justification. Baselines must be reviewed individually and stored separately by browser/platform when necessary. Animation tests are separate from static screenshots.

```ts
// web/tests/e2e/visual.spec.ts — original reference pattern
import { test, expect } from './fixtures/aether';

test.use({ viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce' });
test('launchpad visual baseline', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByTestId('project-launchpad')).toBeVisible();
  await page.evaluate(() => document.fonts.ready.then(() => undefined));
  await expect(page).toHaveScreenshot('launchpad-dark-1440.png', {
    animations: 'disabled', caret: 'hide', maxDiffPixelRatio: 0.005,
  });
});
```

The initial ratio is a proposed threshold for a fixed environment; inspect any diffs and justify changes. Do not generate new approved snapshots automatically on failed tests. Reference: https://playwright.dev/docs/test-snapshots . For actual design inspection use browser screenshots/visual tools available to the coding agent. If unavailable, mark manual visual inspection BLOCKED rather than claim to have seen the app. Include actual screenshot paths and review notes for each route.

### 26.5 Visual scoring rubric and performance gates

Evaluate each item with specific evidence, not generic praise. Score 0–5 per dimension (`0` absent/broken, `3` functional but generic, `4` polished, `5` exceptional). Convert weighted points to a 100-point rubric. Require >= 90/100 and every dimension >= 4/5, with independent design review where available. A coding agent's self-rating is provisional, not user acceptance; unresolved subjective findings must be documented. Scores cannot compensate for failed accessibility, functionality, correctness or security gates.

| Dimension | Weight | Inspect |
|---|---:|---|
| First impression and distinctive art direction | 20 | Immediate visual identity, purposeful cinematic focal point, premium hierarchy |
| Typography, spacing and grid consistency | 15 | Legibility, alignment, responsive rhythm, meaningful whitespace |
| Workflow usability and information density | 20 | Actual tasks, fewer confusing actions, clear next steps, real controls |
| Motion quality and restraint | 10 | Smooth, purposeful feedback and no blocking effects; reduced-motion fallback |
| Data visualization and scientific integrity | 15 | Real data, readable axes/units, provenance, no misleading state |
| Responsive design and accessibility | 10 | Keyboard, contrast, touch, zoom, focus and responsive screenshots |
| Finish and consistency across states | 10 | Empty/loading/error, edge cases, no placeholders or broken assets |

Hard visual blockers: generic unmodified template, inaccessible first-run action, broken route, uncaught JS error, fake status, missing PDF/evidence action, layout clipping of important controls, inaccessible focus or motion, remote dependency required for rendering. These fail regardless of score. Run axe checks on every major route and representative dialog; zero unresolved critical/serious violations, investigate lower-severity results and manually verify WCAG 2.2 AA contrast and keyboard navigation. Require standard text contrast >= 4.5:1 (large text >= 3:1), visible focus and accessible names; no color-only states.

Measure, on documented hardware, cold start and warm start separately; network/provider latency separate from local UI. Initial budgets for the warm local fixture: usable shell <= 2s at p95 across at least 10 launches; small list API p95 <= 250ms; commit-to-SSE visible update p95 <= 1.5s; 95% of simple animation frame intervals <= 20ms on a representative desktop (record method and hardware). Measure initial-route JS transferred, heap and process memory; lazy-load PDF.js, graph, charts and editor by route. Set initial shell compressed JS budget 350 KiB excluding separately loaded route chunks; if exceeded, analyze bundles and reduce rather than blindly waive. Do not run WebGL/continuous animation when hidden, minimized, off-screen or reduced-motion. Provide a tested low-effects mode. Measure offline operation with only loopback allowed; no external UI asset requests. Publish actual data, never fake performance measurements. If the reference machine is unavailable, identify the actual hardware and mark reference-machine acceptance unverified.
