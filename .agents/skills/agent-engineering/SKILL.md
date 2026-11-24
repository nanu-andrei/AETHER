---
name: agent-engineering
description: Implement Gemini, scoped Deep Agents, typed LangGraph stages, skills and quota recovery.
---

# Agent Engineering

Read root `AGENTS.md` first and current ledgers. Use `docs/AGY_ADAPTER.md` for client setup.

## Load these references on demand
- `docs/references/04-state-execution-and-configuration.md`
- `docs/references/05-stage-by-stage-skills-implementation-contract.md`
- `docs/references/06-tool-registry-and-contracts.md`
- `docs/references/14-gemini-deep-agents-and-tools-implementation-patterns.md`
- `docs/references/15-langgraph-workflow-state-machine-and-approval-implementati.md`
- `docs/references/16-detailed-implementation-of-all-twenty-skill-md-files.md`
- `docs/references/17-academic-discovery-acquisition-and-parsing-implementation.md`
- `docs/references/32-auxiliary-runtime-skills-and-mandatory-integration-points.md`
- `docs/references/38-writing-skills-tools-and-controlled-improvement.md`

## Procedure
Verify pinned SDK signatures with installed package and official docs. Centralize runtime Gemini client, quota queue, retry classification, consent and cache. Implement all 20 nodes and 25 runtime skills; wire auxiliary graph/style subgraphs with explicit prerequisites, scoped typed tools, exact input fingerprints and schema/semantic validation. Use deterministic handlers for nonreasoning steps, graph-enforced transitions and human interrupts. Test every stage happy/negative/hold path, invalidation, stale resume and prompt injection. Verify real tool calls only with authorized free-tier credentials.

## Outputs and acceptance
Registry parity, typed stage artifacts, graph tests and live-free report or explicit blocker.

Record actual commands, exit codes, artifact paths and failures in `VERIFICATION.md`; update state and handoff. If unavailable, mark BLOCKED or NOT_RUN; never fabricate a result or weaken guardrails.
