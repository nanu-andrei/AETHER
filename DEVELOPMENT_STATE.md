# Development state

- Current baseline commit (prior to M8 commit): `34ef751` (`feat(m7): complete AETHER Scriptorium publication craft, ICORE ranking, style RAG separation, originality gate, and rubric review`)
- Completed scope:
  - **M0 (`2233095`)**, **M1 (`f28927f`)**, **M2 (`0facc2f`)**, **M3 (`4b3d4ad`)**, **M4 (`2f2205f`)**, **M5 (`9a10e4e`)**, **M6 (`2b3ec9b`)**, **M7 (`34ef751`)** *(verified & committed)*.
  - **M8 — Cinematic production UI** *(verified offline + dual-process Playwright E2E)*:
    - `web/components/observatory-hero-field.tsx`: localized WebGL-free spectral wash, coordinate mesh, and astrolabe geometry with `prefers-reduced-motion` and `[data-effects="low"]` static fallback.
    - `web/components/aether-shell.tsx`, `web/styles/tokens.css`, `web/app/page.tsx`: responsive mobile drawer navigation (`390x844`), persistent Light/Obsidian theme & Low-Effects toggles (`useSyncExternalStore`), `--accent-fg` + Light `#00587a` AA contrast tokens, and above-the-fold editorial hero hierarchy.
    - Accessibility & mobile layout fixes across `workspace`, `library`, `evidence`, `experiments`, `manuscript`, `review`, `memory`, `settings`, and `pdf-preview-canvas` (keyboard `tabIndex={0}` scroll regions, TipTap `aria-label`, `min-w-0` grid/select bounds, `break-all` hashes).
    - Component provenance & screenshot audit documented in `web/docs/component-sources.json` and `docs/acceptance/VISUAL_REVIEW.md`.
- Verification status:
  - Backend offline suite (`scripts/test.ps1` on `34ef751` Python baseline): PASS (`76 passed, 3 deselected`).
  - Frontend build (`eslint`, `tsc --noEmit`, `vitest run`, `next build` 12 static pages): PASS.
  - Dual-process `start.ps1` + Playwright (`m0`–`m8`) + `stop.ps1`: PASS (`9/9` in `1.7m`, 0 console/page/CSP/Axe/overflow errors; `artifacts/screenshots/m8/audit-metrics.json`).
- Runtime Gemini: Key configured (`GEMINI_API_KEY` present); live structured smoke verified; `allow_external_llm` remains `False` by default.
- Next: **M9 — Reliability, startup and security** (`docs/references/24, 25, 34, 39`, `backend-engineering` + `debugging` + `security-reviewer`: audit `scripts/{setup,start,stop,test,build}.ps1`, implement fault-injection/crash-recovery & lock-contention tests, audit CSP/CORS/SSRF/path-escape/secret-redaction, and complete independent security review).
