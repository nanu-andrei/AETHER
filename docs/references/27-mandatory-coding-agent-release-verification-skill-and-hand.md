# AETHER v4.1 reference / chapter 27

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 27. Mandatory coding-agent release-verification skill and handoff

This is an additional **development-only** skill, not a twenty-first runtime research stage. Create `.agents/skills/aether-release-verification/SKILL.md` in Agent Skills format and register/load it using the chosen coding client's documented skill configuration. If the client uses a different skills root, install the same canonical skill there as needed; do not duplicate divergent instructions. The main implementation agent must invoke this skill before final handoff and after changes to a failed gate. Also add an `AGENTS.md` instruction at repository root requiring this skill and `scripts/verify-release.ps1` before any completion claim. No runtime scientific agent receives release/debug shell permissions.

```markdown
---
name: aether-release-verification
description: Verify AETHER against its engineering specification before release; reproduce failures, fix root causes, rerun acceptance tests, inspect the production UI and record verifiable results.
---

# Objective
Deliver a genuinely runnable, visually finished research application with verified guardrails.

# Inputs
- Engineering specification (chapters 1–27), current source tree and lockfiles.
- Acceptance requirements and previous reports; current revision and capability manifest.
- Isolated fixture workspace; authorized live Gemini/academic credentials only when supplied.

# Procedure
1. Identify all mandatory acceptance IDs; reject missing test mappings.
2. Inspect implementation, runtime skills, tool registry, graph routes and security gates.
3. Run clean setup/build, lint, types, tests, real retrieval and fixture pipeline.
4. Start production API, worker and built web UI; verify first launch and every route/action.
5. Reproduce and fix all failures; add regression tests; rerun affected suites.
6. Exercise crash recovery, quota holds, stale approvals, direct export bypass and source integrity.
7. Run authorized live-free tests; classify unavailable external prerequisites as BLOCKED.
8. Capture and inspect screenshots, traces, visual diffs, accessibility and performance reports.
9. Rerun the complete release suite on final revision; evaluate every mandatory gate.
10. Publish exact PASS/FAIL/BLOCKED/NOT_RUN statuses, evidence paths and launch instructions.

# Rules
- No fake completion, invented reports, disabled security, hidden skips or mock production data.
- No destructive work on user projects; use isolated data/profile and owned processes.
- No arbitrary paid provider fallback or external upload of private research.
- Never auto-approve manuscript content; software release status is not scientific validity.
- If a mandatory gate is not PASS, do not call the application fully verified or release-ready.
- Continue with safe local work where an external dependency is blocked. Record remediation.

# Outputs
- release-report.json, RELEASE_REPORT.md, guardrail traceability, test and coverage reports.
- Startup log, actual UI screenshots/traces, visual review and performance measurements.
- Known limitations, exact launch command, prerequisites and troubleshooting guide.
```

### 27.1 Evidence bundle and release evaluator

Produce an immutable report directory per source fingerprint/build, containing at minimum:

```text
artifacts/release/<build-id>/
  release-report.json
  RELEASE_REPORT.md
  source-manifest.json
  environment.json
  requirements-results.json
  commands.jsonl
  backend.xml
  coverage.xml
  frontend-unit.xml
  browser.xml
  live.xml                       # if run; otherwise blocker recorded
  retrieval-evaluation.json
  scientific-guardrail-tests.json
  startup-clean-install.json
  recovery-drill.json
  dependency-security.json
  performance.json
  visual-review.md
  screenshots/
  traces/
  sample-workspace-export/
```

No credentials, private research or unredacted request bodies. Hash evidence files and tie them to the exact source, configuration and build fingerprint. A changed source/lock/config invalidates affected gate evidence; always run the full suite on final revision. Include `docs/IMPLEMENTATION_STATUS.md` and an explicit list of all mandatory blockers. Report required live profiles separately. A PASS claim requires actual test results, not the existence of an empty report file.

Illustrative evaluator core; implement actual report parsing, schema validation, test identity checks, manifest integrity and coverage validation before this final decision:

```python
from enum import Enum
from pydantic import BaseModel, Field

class Verdict(str, Enum):
    PASS = 'PASS'
    FAIL = 'FAIL'
    BLOCKED = 'BLOCKED'
    NOT_RUN = 'NOT_RUN'

class GateResult(BaseModel):
    id: str
    verdict: Verdict
    source_fingerprint: str
    evidence: list[str] = Field(default_factory=list)
    reason: str = ''

def release_ready(required: set[str], results: list[GateResult], fingerprint: str) -> bool:
    if not required or len({r.id for r in results}) != len(results):
        return False
    by_id = {r.id: r for r in results}
    return all(
        gate in by_id and by_id[gate].verdict == Verdict.PASS
        and by_id[gate].source_fingerprint == fingerprint
        and bool(by_id[gate].evidence)
        for gate in required
    )
```

Treat evidence paths as untrusted until resolved under report directory, parsed, and integrity-checked. Reject nonexistent/empty reports, unknown mandatory requirements, report mismatch, or stale source fingerprint. The function above is a final reduction only, not proof that the preceding evidence is valid. CLI returns nonzero if any mandatory gate fails, is blocked, or was not executed. The evaluator must not silently exclude unavailable mandatory gates. Human review status and reasons belong in the report, not hardcoded PASS values.

### 27.2 Final handoff format — no completion theater

The coding agent's final report to the user must contain:

1. Exact setup and launch commands, expected prerequisites, key/model setup steps, actual local URL or how to discover it; clear offline/sample versus live mode distinction.
2. Actual release verdict, each gate's status and evidence link, test totals and failures/skips (including live tests), benchmark hardware and measured performance. Include screenshots from the built app and visual-review findings, not design mockups.
3. What was implemented, files changed, all 25 runtime skills (20 core plus five auxiliary), the release-verification skill, and actual tool registry count; list any substitutions/fallbacks and why.
4. Remaining limitations, blocked tests, external quotas, consent requirements, any unmet acceptance targets and exact remediation. Never say '100% done' while a mandatory requirement is blocked.
5. Reproducible sample project and export; diagnostic, stop, resume, backup and restore commands; how to rerun verification without destroying existing work.

Final rule: **Do not hand the user a build that you merely expect to work. Run it. Open it. Use it. Break it with controlled fixtures. Repair it. Verify it again.** The first user launch should reveal a coherent, premium, immediately usable application, not a debugging session. No promise of fault-free external services; report the conditions under which first-run acceptance was actually demonstrated.

# Part IV — Persistent research intelligence and controlled iterative improvement
