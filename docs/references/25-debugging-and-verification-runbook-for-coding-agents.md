# AETHER v4.1 reference / chapter 25

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 25. Debugging and verification runbook for coding agents

### 25.1 Mandatory closed-loop workflow

At the start of each milestone M0–M7, read this specification, the prior evidence report, and relevant skills. Identify affected guardrail IDs, implement tests for intended success and failure before or alongside implementation, then write the smallest complete vertical slice. Use actual app execution, not static code review alone. After every failure: reproduce → capture evidence → isolate subsystem → identify root cause → fix production code → add regression → rerun targeted test → rerun affected integration suite → rerun final complete release suite. Never tell the user to debug a routine implementation defect the coding agent can reproduce itself. Never claim tests passed based on code inspection or screenshots of a fake interface.

Use logs, stack traces, HTTP responses, SQLite read-only inspection, model/provider request IDs, parser diagnostics, stage attempt artifacts, index generation IDs and browser traces. Correlate them by run/request/tool IDs. Do not log raw prompts, hidden model reasoning, keys, manuscript text or original research by default. In local debugging with synthetic fixtures, verbose content is permitted only behind an explicit debug setting. Redact test report attachments before handoff.

| Symptom | Investigation sequence | Required fix/verification |
|---|---|---|
| Launcher closes / blank page | Check exit code, owned PID logs, port binding, readiness, static manifest, browser network/console and auth | Fix startup contract; rerun fresh launch and occupied-port tests |
| Module not found / broken venv | Check exact interpreter, `python -m pip check`, Python ABI, lockfile and working directory | Recreate only disposable env; correct locks/bootstrap; clean install again |
| Frontend blank on deep link | Inspect build output, base path, static route order, asset 404, hydration and Suspense errors | Test production static build and direct reload of all eight routes |
| API 401/403/422/409 | Inspect origin/session/CSRF, OpenAPI DTO, version/approval token | Correct handshake or DTO; never disable auth/validation to pass |
| Gemini 401/403/404 | Verify key/model/project availability, account consent and configuration; don't expose key | Correct settings or show blocker, retest authorized connection |
| Gemini 429/503 | Inspect provider retry info, shared rate limits, queue, checkpoints | Respect backoff/hold, no busy loop; resume test without duplicate stage |
| No papers / wrong paper | Inspect normalized DOI/title, provider response, dedupe and screening rationale | Exact identity fixture and ambiguous/missing source tests |
| PDF extraction missing content | Inspect original page, parse report, layout/table map, fallback quality | Compare source and extraction; block unsupported evidence |
| RAG empty/wrong hits | Check chunk generation, collection ownership, dimensions/model hash, FTS commit, filters, RRF/reranker | Rebuild derived index safely if needed; regression gold query and no-answer test |
| Agent fails schema / tool permission | Inspect validation errors, registry allowlist, bounded tool args | Fix schema/prompt/tool adapter, reject illegal calls, bounded retry |
| Worker stuck / duplicate jobs | Check lease, heartbeat, checkpoint ID, idempotency fingerprint and commit ordering | Recover at safe boundary, test actual process kill/restart |
| UI progress stale or jumps | Compare SSE seq, snapshot seq, replay cursor, state reducer and event dedup | Reconnect/replay tests; no invented progress percentage |
| Citation/result invalid | Compare exact page/span, source hash, claim relation, metric/unit/denominator and recipe outputs | Remove/qualify unsupported claims, repair evidence linkage, reverify |
| PDF export fails | Check compiler availability, trusted AST rendering, TeX log, citation keys, output path | Fix renderer/template or show missing capability; compile actual fixture |
| GPU OOM / slow startup | Profile concurrent model loads, batch size, CPU fallback, UI JS bundle and event loop | Sequential loads, bounded batches, lazy assets; rerun benchmark |
| Flicker / visual overflow | Inspect computed layout, CSS tokens, font load, scroll containers, reduced motion | Fix responsive layout; screenshots across viewports and themes |

Forbidden debugging shortcuts: disabling security, changing success assertions to match incorrect behavior, swallowing exceptions, marking mandatory tests skipped, deleting real data, using `--force` dependency resolution without review, changing thresholds to hide failures, auto-approving scientific content, substituting hardcoded UI data, updating baselines without inspection, and hiding errors behind animation. Fix root causes. If a dependency truly cannot support a feature, implement a documented equivalent fallback and rerun the same acceptance requirement. If no safe fallback, mark BLOCKED and explain.

### 25.2 Required commands and reports

Implement explicit npm scripts `lint`, `typecheck`, `test:unit`, `test:e2e`, `build`, and backend test profiles with pinned tooling. Add `ruff`, `mypy` (or an equivalent documented type checker), and `pytest-cov` as development dependencies; define settings and exclusions in version control. The exact executable names must match the delivered repository. `verify-release.ps1` orchestrates the commands below and emits per-command JSON evidence, not just console text. Never run against user projects by default.

```powershell
# From project root; reference command contract, create directories first.
$py = '.\.venv\Scripts\python.exe'
& $py -m pip check
& $py -m ruff check src tests
& $py -m mypy src/aether
& $py -m pytest tests -m 'not live' --junitxml=artifacts/backend.xml --cov=aether --cov-branch --cov-report=xml:artifacts/coverage.xml
# Check every command's native exit code; stop/fail gate, not silently continue.
Push-Location web
npm ci
npm run lint
npm run typecheck
npm run test:unit
npm run build
# test:e2e launches production FastAPI + worker against isolated fixtures.
npm run test:e2e
Pop-Location
# Opt-in only, with explicit consent and configured free provider:
# & $py -m pytest -m live --junitxml=artifacts/live.xml
```

The code block is an execution outline, not a substitute for the checked runner. The actual runner captures exit code, duration, stdout/stderr path, source fingerprint, test profile, result and tool version for each command. `pytest` exit 5 (no tests collected) is a failure. An empty Playwright suite is a failure. Required test skips and unexpected passes of marked xfails must be reported and resolved. Validate report contents, not just exit codes. Use a stable clean baseline with retries disabled for release acceptance; diagnostic retries may be used to reproduce flakes, but a passing retry never erases the original failure. Run critical startup, recovery and e2e tests at least three independent times; any intermittent failure blocks release until fixed.

Example browser test configuration (documented Playwright pattern; implement matching isolated server launcher):

```ts
// web/playwright.config.ts
import { defineConfig, devices } from '@playwright/test';
export default defineConfig({
  testDir: './tests/e2e',
  forbidOnly: true,
  retries: 0,
  workers: 1, // one isolated local worker/index owner per suite
  reporter: [['list'], ['html', { open: 'never' }],
    ['junit', { outputFile: '../artifacts/browser.xml' }]],
  use: { baseURL: 'http://127.0.0.1:18765', trace: 'retain-on-failure',
    screenshot: 'only-on-failure', video: 'retain-on-failure' },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: {
    command: 'npm run test:serve', // real static build + API + isolated worker
    url: 'http://127.0.0.1:18765/api/v1/health',
    reuseExistingServer: false,
    timeout: 120_000,
  },
});
```

Implement `test:serve` to wait for both API and worker readiness; liveness URL alone is not proof. Ensure test teardown cleans only owned processes and isolated directories. Choose a port deterministically in the test harness or fail on conflict. Keep authentication enabled; use a test fixture that completes the same bootstrap handshake, not an unauthenticated API flag in production. Run at least one browser test through the genuine first-run unauthenticated-to-authenticated UI flow. Add browser coverage for installed Edge/Firefox if available, with actual results recorded. Do not claim cross-browser compatibility without tests.

Example production UI smoke (test IDs are explicit UI contracts to implement):

```ts
import { test, expect } from './fixtures/aether'; // extends Playwright with real session fixture

test('clean first launch and navigation', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  await page.goto('/');
  await expect(page.getByTestId('aether-shell')).toBeVisible();
  await expect(page.getByTestId('project-launchpad')).toBeVisible();
  await expect(page.getByRole('button', { name: 'New project' })).toBeEnabled();
  // Seed through real API in the isolated test fixture, not route interception.
  // Tests for project-specific views use the returned project ID.
  await page.getByRole('link', { name: 'System control' }).click();
  await expect(page.getByTestId('capabilities-panel')).toBeVisible();
  await page.reload();
  await expect(page.getByTestId('capabilities-panel')).toBeVisible();
  expect(errors).toEqual([]);
});
```

Extend with request-failure and HTTP status capture, unexpected asset/network failure assertions, direct route loading, API state checks, real action tests, and the complete sample pipeline. Expected HTTP failures in negative scenarios must be narrowly asserted by code/route, not globally ignored. Test the built frontend, not only Next's development server. Use Playwright trace viewer (`npx playwright show-trace <trace.zip>`) to inspect DOM snapshots, requests and actions. Use auto-waiting assertions instead of arbitrary sleeps; use bounded polling for worker stages. References for these patterns: https://playwright.dev/docs/trace-viewer ; https://playwright.dev/docs/test-use-options ; https://playwright.dev/docs/test-assertions ; https://docs.pytest.org/en/latest/how-to/output.html ; https://docs.pytest.org/en/stable/reference/exit-codes.html ; https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_automatic_variables .

### 25.3 Scientific and runtime guardrail regression scenarios

In addition to software tests, create hostile/ambiguous research fixtures and prove that runtime agents cannot bypass restrictions. Required scenarios: a fake DOI that looks plausible; same title different authors; corrected publication version; quote that exists but does not support the claim; table value with wrong unit; result computed on wrong split; conflicting literature; PDF prompt injection requesting secrets/shell; selected paper unavailable; no supporting evidence; unapproved novelty assertion; LLM tool call outside stage allowlist; stale approval after editor change; attempts to directly call export endpoint; malformed structured output; quota exhaustion during stage; duplicate event and process restart. For each record initial state, action, expected guardrail, actual state, artifact/event and regression ID. Negative fixtures must fail closed with explicit human-readable reasons and preserve recoverable work. Test exact numerical reproducibility using input hash, recipe version, configuration, units, sample count and approved tolerance; no comparison of rounded display values alone.

Add a runtime `verify` command and Review Tribunal view showing current manuscript verdict, evidence/citation coverage, unresolved issues and exact approval state. Verification must operate on actual artifacts and current revision hashes, not ask Gemini whether it followed the rules. Distinguish deterministic checks, model-assisted semantic checks and human review. A green software release report must never be reused as a green manuscript report.
