# AETHER v4.1 reference / chapter 24

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 24. Release engineering contract — first launch must work

**This chapter and chapters 25–27 are mandatory acceptance gates, not optional future improvements.** They supersede any earlier permissive wording about release with unfinished mandatory requirements. The coding agent must implement the gates, execute them, investigate failures, and provide evidence of passing them on the final revision. The user's first interaction is not the testing phase. Do not hand off a partially working scaffold. No Docker, paid fallback, runtime MCP dependency or new infrastructure service is authorized by this revision.

### 24.1 Definition of done: machine-verifiable requirements

Create `docs/acceptance/requirements.yaml`, `docs/acceptance/TRACEABILITY.md`, `scripts/verify-release.ps1`, and `src/aether/release/` with a machine-readable release evaluator. Assign a stable requirement ID to every mandatory requirement in chapters 1–39, including every stage, security restriction, screen and external capability. The table below is the minimum set of gate families, not an exhaustive substitute for individual requirements. Link each requirement to production implementation paths, named tests, an actual test report and, where applicable, human inspection evidence. The final verdict is AND, not an average score. A successful build is necessary but not sufficient.

| Gate ID | Required outcome | Evidence required before release |
|---|---|---|
| REL-001 | Clean Windows install and first launch using documented command, no developer-specific paths or existing cache required | Clean checkout install logs, startup timings, fresh browser trace |
| REL-002 | Pinned, compatible Python and Node dependencies; no dependency on global packages other than documented runtimes | Lockfiles, clean environment `pip check`, frontend clean build, dependency inventory |
| REL-003 | All 20 stages and skills present, wired, tested; every registered tool has actual implementation and scoped permission | Registry parity tests, stage transition matrix, actual stage artifacts |
| REL-004 | Real Gemini adapter, correct model, no paid fallback, controlled external consent, valid tool calls and structured outputs | Authorized live smoke report, fixture quota and schema-failure tests |
| REL-005 | Exact selected-paper identity, authorized acquisition, missing-source handling, source immutability | Discovery/acquisition fixture tests and authorized live provider smoke |
| REL-006 | PDF extraction and page-level provenance, tables and uncertain extraction visibly marked | Parser fixture outputs and verified page comparisons |
| REL-007 | Hybrid RAG, reranking, evidence scope, no-answer behavior, deterministic provenance | Gold retrieval report with actual metrics; Recall@10 >= 0.85 initial target |
| REL-008 | Original numerical results reproducible; no fabricated metrics or unsupported novelty | Recipe replay, hash and units tests, negative fixtures |
| REL-009 | All substantive scientific claims verified or excluded/qualified; contradictory evidence retained | Claim validation and reviewer reports, adversarial unsupported-claim tests |
| REL-010 | Exact revision approvals and hard export gates enforced server-side | Stale-hash, direct API bypass, blocked export and revision tests |
| REL-011 | Valid manuscript, citations, bibliography, figures, safe TeX and PDF export for reference fixture | Actual PDF compilation log, source bundle, page and citation inspection |
| REL-012 | Crash recovery, cancel, pause, resume, replay, duplicate prevention, persisted event history | Fault-injection tests using actual worker process; before/after hashes |
| REL-013 | Security boundaries hold, no secrets exposed, no arbitrary execution, cross-project isolation | Security tests and secret/dependency audit; no unresolved critical/high exploitable findings |
| REL-014 | All nine UI routes render and operate against production API with truthful state (chapter 33 adds UI-09) | Production-build Playwright reports, action coverage matrix |
| REL-015 | Visual identity, typography, responsive layout, motion and quality gates in chapter 26 pass | Screenshots, visual baseline diffs, manual review rubric and recording |
| REL-016 | Keyboard, reduced motion, contrast, no WebGL and error-state behavior | axe and manual keyboard/contrast checks, accessibility test reports |
| REL-017 | Startup, memory, responsiveness and performance budgets measured | Cold/warm benchmark, hardware and environment manifest |
| REL-018 | MCP component discovery attempted and provenance/licenses documented; offline runtime verified | MCP readiness report, component manifest, offline browser trace |
| REL-019 | Real user setup, troubleshooting and backup/restore documented and exercised | README walkthrough and recovery drill |
| REL-020 | All required checks green on final source revision, no silent skips or fixture substitution | Signed-off local release report (content hashes, not a cryptographic signature unless implemented) |

For each stage define additional IDs `STG-01` through `STG-20` and for each screen `UI-01` through `UI-09`. Include auxiliary skills and gates from chapters 28–39. For each tool family define `TOOL-*`; map every tool name to a test. Each of the stage-level IDs needs a happy path, invalid input, tool failure, recovery/resume where applicable, and evidence of persisted outputs. The definition of done applies both to the coding agent's delivery and separately to the scientific pipeline's per-run verification; passing software release tests does not certify a research manuscript.

Example traceability entry (schema to implement, test paths illustrative until created):

```yaml
requirements:
  - id: REL-010
    mandatory: true
    description: Verified export cannot bypass current-revision approval.
    implementation:
      - src/aether/manuscript/export.py
      - src/aether/api/routes/exports.py
    tests:
      - tests/integration/test_export.py::test_stale_approval_rejected
      - tests/security/test_export.py::test_direct_api_cannot_bypass_gate
    evidence_types: [pytest_junit, negative_fixture_artifact]
    requires_human: false
```

The release evaluator must reject missing requirement IDs, duplicate IDs, unknown test identifiers, unexecuted tests, skipped mandatory tests, stale reports and mismatched source hashes. Coverage is diagnostic, not proof; initial enforceable targets are at least 85% line coverage on backend application code, 80% branch coverage in gate/permission/state-machine modules, and explicit positive and negative tests for every security and scientific gate. Exclude generated code and third-party vendored code with documented exclusions only. Do not lower thresholds, remove tests, add blanket ignores or regenerate visual baselines merely to make release green.

### 24.2 Verdicts and external constraints

Use explicit release verdicts `PASS`, `FAIL`, `BLOCKED`, `NOT_RUN`. Only `PASS` for every mandatory gate authorizes a full release claim. A missing Gemini key, exhausted free quota, missing Windows test environment, unavailable compiler or inaccessible external service is a blocker for the corresponding live capability, not a software test pass. Continue implementing and testing independent features; report exactly what remains blocked. Do not imply that the user can submit a verified paper before live scientific gates pass. Optional features may be disabled with a truthful capability indicator and working fallback, but cannot be used to waive core acceptance. For example, a missing 21st credential permits a local-component fallback and documented MCP blocker; actual component licensing and production UI quality remain mandatory. A lack of WebGL must not be a blocker for the UI. If PDF compilation is promised in the delivered package, the clean-install acceptance environment must include a supported compiler and pass the real compile test.

Record distinct profiles: `offline-fixture` (real local pipeline, labeled deterministic test provider), `live-free` (authorized real Gemini and actual accessible academic sources), `production-ui` (built static app, real local backend), and `windows-clean` (fresh Windows environment). Passing one does not imply passing the others. No user secrets in reports; credentials supplied through local settings or environment, no key harvesting. External providers may change or fail: a perfect first launch means the shell, diagnostics and recovery behave correctly even when the network is unavailable. Never promise universal service availability or scientifically infallible LLM output.

### 24.3 One-command launch and first-run experience

Deliver `scripts/setup.ps1`, `scripts/build.ps1`, `scripts/start.ps1`, `scripts/stop.ps1`, `scripts/test.ps1`, `scripts/verify-release.ps1`, and a root `Launch-AETHER.cmd` convenience launcher. Resolve paths from script directory, not caller working directory. Support Windows PowerShell 5.1 or clearly declare PowerShell 7 as prerequisite (prefer compatibility with both). Do not require activation of a venv, administrator rights, changing system execution policy or disabling security controls. The command launcher invokes the documented PowerShell entrypoint without blanket execution-policy bypass; if policy blocks scripts, show the documented trusted-script procedure or equivalent direct commands. Never download executable dependencies without an explicit, reviewable setup step.

First launch after prerequisites/setup:

1. Locate the project root and selected data directory (support spaces, Unicode, non-C: drives). Validate Python 3.12, supported Node for build only, writable storage, adequate disk space, lockfiles and build manifest. Do not reinstall dependencies or run frontend builds on every launch. Preserve existing `.env`, data and user preferences.
2. Initialize missing local directories, apply versioned transactional migrations, check schema versions and required resources. Back up before nontrivial upgrades; if migration fails, retain prior data, stop safely and expose recovery instructions. Check ports/instance lock; attach to an existing healthy instance of this same installation or select a configured free loopback port. Never kill unrelated processes.
3. Start API and worker as separately tracked processes. Wait for bounded readiness probes, verify instance identity, API version, database access, static asset manifest and worker heartbeat. Never mistake another process on the port for AETHER. Redirect logs to known local paths; expose helpful error if either process exits before readiness.
4. Open the default browser only when the local UI is ready. Use a secure local session bootstrap handshake (section 20.1); no secret in URL, command-line logs or browser history. Implement and test the actual browser authentication flow, including refresh, multiple tabs and restart. Return launch URL safely if opening browser fails.
5. Render the shell immediately. First-run onboarding reports local readiness independently of Gemini readiness. If no key, offer a masked key setup with test-connection button; key remains server-side. Do not call Gemini or download large models until the relevant user consent/setup action. Allow offline workspace exploration and explicit synthetic sample mode. Never fake an active run or claim a missing model is ready.
6. Present a functional project launchpad, not a full-screen blocking setup wizard. A new real project can be created/imported offline; running stages requiring absent capabilities is blocked with a clear next action. Persist onboarding completion only after successful configuration; user can reopen diagnostics any time.
7. On subsequent launches resume pending local jobs according to durable policy; do not automatically retry paid/unauthorized requests or approved pause states. Closing browser leaves worker running. Explicit Stop safely drains or checkpoints owned jobs, stops only owned processes and reports success/failure.

Model readiness states: `not_installed`, `downloading`, `ready`, `failed`, `incompatible`. Show actual download byte progress only when known; otherwise indeterminate. Verify pinned model revisions and artifact integrity, resume/retry where supported, offer CPU fallback if compatible, and permit cancel without corrupting cache. No automatic model download on opening the home page. Core UI works with zero model files and zero API calls.

Minimum startup contract for health/capability endpoints: include installation instance ID, release version, API contract version, database schema status, worker heartbeat age and ownership state, frontend build ID, required local capability states, and provider configuration state (`unconfigured`, `configured_unverified`, `verified`, `unavailable`, `quota_hold`). `/api/v1/health` liveness/readiness must not make network requests. `/api/v1/capabilities` may show cached last verification timestamp; explicit provider test action performs external calls with consent. Distinguish local readiness from research-run eligibility. Keep unauthenticated probe output minimal; detailed diagnostics require session auth.

PowerShell native-command failure pattern (original implementation example, extend to full launcher):

```powershell
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
function Invoke-Checked {
    param([string]$Exe, [string[]]$Arguments)
    & $Exe @Arguments
    $code = $LASTEXITCODE
    if ($code -ne 0) { throw "Command failed (exit $code): $Exe" }
}
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path $Python)) { throw 'Run scripts/setup.ps1 first.' }
Push-Location $Root
try {
    Invoke-Checked $Python @('-m', 'pip', 'check')
    Invoke-Checked $Python @('-m', 'pytest', '--junitxml=artifacts/backend.xml')
    # Add readiness, build and production-browser gates described below.
} finally { Pop-Location }
```

Do not assume `$ErrorActionPreference` catches native executable failures; check exit codes immediately. Avoid printing command arguments that can contain credentials. Create `artifacts/` before test invocation, and store command reports separately. Launcher readiness implementation must have bounded timeout, backoff, process ownership checks and cleanup on partial startup failure; no fixed 10-second sleep as the readiness mechanism.

### 24.4 Clean-room acceptance scenarios

Before handoff, create a fresh checkout/copy without `.venv`, `node_modules`, `.next`, `out`, database, project data, model cache or previous browser storage. Use an isolated test data directory and profile; never delete the user's real project to simulate clean install. Test on actual Windows if available; if only another OS is available record Windows as BLOCKED. Record CPU, RAM, GPU, OS, Python/Node versions, network state and source revision. Run:

- **Fresh offline launch:** preinstalled documented prerequisites and locked dependencies, no Gemini key, no model weights, network denied after local startup; app opens, eight routes and diagnostics work, configuration can be edited, no uncaught errors, no remote fonts/components required.
- **Fresh configured launch:** explicit user-approved free-tier key, available model, local model preparation, authorized paper source; create project and complete reference run; verify actual LLM usage and source provenance. Human approval steps are tested and remain human-gated in production.
- **Restart/upgrade:** existing data, previous schema fixture, stale worker lease, incomplete index generation and unsaved editor draft; backup and migration tested, recovery safe, no silently lost data or re-execution of committed expensive stages.
- **Path/port variations:** directory with spaces and non-ASCII names, non-default port, port occupied by unrelated program, repeated launch, second browser tab, no default browser, disk permission denial. Every failure actionable without destructive cleanup.
- **External failure:** unavailable search API, invalid key, 429/503, missing paper, corrupt PDF, local model failure, unavailable TeX, insufficient evidence, user rejection. Shell still operates, relevant capability/run blocks, truthful status and retry/resume path visible.

The offline sample must exercise real storage, retrieval, citations, chart rendering, stage events and export using a licensed synthetic fixture; only external LLM/provider responses may be substituted by deterministic fixtures. Clearly label it `Sample workspace · synthetic research` everywhere it could be mistaken for original research. Fixture provider available only in test profile and an explicitly selected isolated sample workspace; cannot be selected for a real research run or used to produce a verified live manuscript. This is not a pre-recorded animation of a research workflow.
