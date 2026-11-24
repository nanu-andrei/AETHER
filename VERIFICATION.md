# Verification ledger

Record actual commands and outputs only. `PASS`/`FAIL`/`BLOCKED`/`NOT_RUN`; no hypothetical evidence.

| Date/revision | Command | Profile | Exit | Evidence path | Verdict |
|---|---|---|---|---|---|
| 2026-11-24 / kit baseline (`c8a3ccf`) | `python scripts/verify-kit.py` | kit-static | 0 | console: 39 references, 10 development skills, 7 agents, 25 runtime seeds, 61 requirements | PASS (kit only) |
| 2026-11-24 / kit baseline (`c8a3ccf`) | `python scripts/check-release-ledger.py` | starter-negative | 1 (expected) | console: 61 `NOT_RUN` findings | PASS (correct rejection, not product release) |
| 2026-11-25 / M0 workspace | `.\.venv\Scripts\python.exe -c "..." && npx openapi-typescript ..\artifacts\openapi.json -o lib\openapi-types.ts` | m0-api-contract | 0 | [openapi.json](artifacts/openapi.json), [openapi-types.ts](web/lib/openapi-types.ts) | PASS |
| 2026-11-25 / M0 workspace | `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\test.ps1` | offline-fixture | 0 | `pip check` clean; `ruff check` clean; `mypy` (35 files) clean; `pytest -m "not live"` (`25 passed, 1 deselected`) -> [backend.xml](artifacts/backend.xml); `eslint`, `tsc --noEmit`, `vitest` (`1 passed`), `next build` (`12` static routes) | PASS |
| 2026-11-25 / M0 workspace | `scripts\start.ps1 -Port 9012 -NoBrowser` -> `npm run test:e2e` -> `scripts\stop.ps1` | windows-clean / production-ui | 0 | Playwright Edge + Axe (`m0-shell.spec.ts`): all 9 routes `200`, SPA `<Link>` nav to `/memory/`, `0` CSP violations (SHA-256 `script-src`), `0` console/page errors, `0` WCAG violations; clean ownership stop | PASS |
| 2026-11-25 / M0 workspace | `.\.venv\Scripts\aether.exe verify-registry` | m0-registry | 0 | console: `stages: 20, auxiliary_skills: 5, loaded_skills: 25, tools: 113, llm_visible_tools: 65, internal_tools: 48` | PASS |
| 2026-11-25 / M0 workspace | `.\.venv\Scripts\aether.exe doctor --live` (pre-bearer-regex edit) & `.\.venv\Scripts\aether.exe doctor --json` | live-free / offline-fixture | 0 | [doctor-m0.json](artifacts/doctor-m0.json); live probe verified `gemini-3.5-flash-lite` structured output; local checks all `ready` except `ladybugdb: incompatible` and `tex_compiler: not_installed` | PASS |
| 2026-11-25 / M0 workspace | `.\.venv\Scripts\python.exe -m pytest tests/live/test_gemini_smoke.py -m live -v --junitxml=artifacts/live-m0.xml` | live-free | 0 | [live-m0.xml](artifacts/live-m0.xml): `1 passed in 4.74s` | PASS |
| 2026-11-25 / M0 workspace | Independent `architect` & `security-reviewer` reviews | m0-review | 0 | `architect` (`eded4863-bcfd-49bf-98e4-ae345d1a73d0`) contracts; `security-reviewer` (`80faf52a-85af-4ac3-9868-59ddcb2c2e92`) verdict `PASS` (0 open Critical/High/Medium/Low findings) | PASS |
