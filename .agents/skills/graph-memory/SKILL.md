---
name: graph-memory
description: Implement Mnemosyne graph memory, revision ancestry, Obsidian export and safe evaluated policy learning.
---

# Graph Memory

Read root `AGENTS.md` first and current ledgers. Use `docs/AGY_ADAPTER.md` for client setup.

## Load these references on demand
- `docs/references/13-persistence-state-and-artifact-model.md`
- `docs/references/28-aether-mnemosyne-longitudinal-knowledge-graph-mandatory.md`
- `docs/references/29-graph-assisted-memory-retrieval-and-master-agent-judgment.md`
- `docs/references/30-revision-pipeline-improve-existing-work-never-start-blindl.md`
- `docs/references/31-controlled-self-improvement-evaluate-promote-rollback.md`
- `docs/references/32-auxiliary-runtime-skills-and-mandatory-integration-points.md`
- `docs/references/33-mnemosyne-ui-obsidian-export-and-operations.md`
- `docs/references/34-graph-memory-definition-of-done-debugging-and-evaluation.md`
- `docs/references/35-memory-implementation-references-and-delivery-ordering.md`
- `docs/references/38-writing-skills-tools-and-controlled-improvement.md`
- `docs/references/39-publication-grade-review-ui-and-release-acceptance.md`

## Procedure
Use SQLite authoritative records/outbox and LadybugDB derived graph, parameterized bounded traversal, schema/version migrations and idempotent projector. Recall accepted/stale/rejected/conflicting history before revisions; pin base/policy and compare-and-swap branch heads. Invalidate dependent claims and approvals on changed content. Store lessons as scoped proposals, compare against frozen holdout with nonregression hard gates, require human approval of exact candidate and support rollback/revocation. Export sanitized Obsidian Markdown optionally. Test interrupted projection, rebuild equivalence, restart, graph isolation and no self-promotion.

## Outputs and acceptance
Graph-backed revision after restart, exact evidence lineage, held-out evaluation and real UI diff.

Record actual commands, exit codes, artifact paths and failures in `VERIFICATION.md`; update state and handoff. If unavailable, mark BLOCKED or NOT_RUN; never fabricate a result or weaken guardrails.
