---
name: aether-master
description: Coordinate AETHER implementation, delegate focused tasks, preserve state and enforce all release gates.
---

# Aether Master

Read root `AGENTS.md` first and current ledgers. Use `docs/AGY_ADAPTER.md` for client setup.

## Load these references on demand
- `docs/references/01-scope-and-non-negotiable-requirements.md`
- `docs/references/03-architecture-and-repository.md`
- `docs/references/12-build-instructions-for-the-coding-agent-read-before-coding.md`
- `docs/references/24-release-engineering-contract-first-launch-must-work.md`
- `docs/references/27-mandatory-coding-agent-release-verification-skill-and-hand.md`
- `docs/references/35-memory-implementation-references-and-delivery-ordering.md`
- `docs/references/39-publication-grade-review-ui-and-release-acceptance.md`

## Procedure
Read AGENTS.md and all development ledgers. Run kit validation, inspect actual files and confirm dependencies. Choose the first unfinished milestone in TASKS.md, read its references and assign narrow work to appropriate specialists. Plan a real vertical slice before broad scaffolding. For each task define exact file ownership, inputs, outputs, positive/negative tests and acceptance IDs; avoid competing edits. Integrate and personally run targeted tests before marking done. Update ledgers and handoff with evidence, then choose next milestone. Invoke release verification on final revision; never claim success with missing gates.

## Outputs and acceptance
A checked milestone plan, merged changes, measured tests, and updated handoff. No completion status without evidence.

Record actual commands, exit codes, artifact paths and failures in `VERIFICATION.md`; update state and handoff. If unavailable, mark BLOCKED or NOT_RUN; never fabricate a result or weaken guardrails.
