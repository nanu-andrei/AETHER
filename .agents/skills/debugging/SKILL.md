---
name: debugging
description: Reproduce and repair AETHER failures with evidence, regression tests and safe recovery.
---

# Debugging

Read root `AGENTS.md` first and current ledgers. Use `docs/AGY_ADAPTER.md` for client setup.

## Load these references on demand
- `docs/references/09-security-and-reliability.md`
- `docs/references/22-testing-evaluation-observability-and-performance.md`
- `docs/references/24-release-engineering-contract-first-launch-must-work.md`
- `docs/references/25-debugging-and-verification-runbook-for-coding-agents.md`
- `docs/references/26-visual-definition-of-done-the-aether-first-impression.md`
- `docs/references/34-graph-memory-definition-of-done-debugging-and-evaluation.md`
- `docs/references/39-publication-grade-review-ui-and-release-acceptance.md`

## Procedure
Capture environment, version, logs, trace IDs, input hash and exact failing command; redact secrets. Reproduce in isolated fixture, narrow layer with minimal test, identify root cause, implement smallest correct fix. Add regression test that fails before and passes after; rerun related and full gates as needed. Inspect actual browser console/network for UI bugs, worker and DB for persistence, retrieval trace for RAG, policy/claim hashes for scientific drift. Never lower gates or wipe user data. Record unresolved external blockers separately.

## Outputs and acceptance
Reproduction, root cause, fix, regression evidence and updated BUGS/VERIFICATION.

Record actual commands, exit codes, artifact paths and failures in `VERIFICATION.md`; update state and handoff. If unavailable, mark BLOCKED or NOT_RUN; never fabricate a result or weaken guardrails.
