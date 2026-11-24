---
name: backend-engineering
description: Implement local FastAPI, worker, SQLite, artifact storage, startup and durable events.
---

# Backend Engineering

Read root `AGENTS.md` first and current ledgers. Use `docs/AGY_ADAPTER.md` for client setup.

## Load these references on demand
- `docs/references/02-technology-and-setup.md`
- `docs/references/12-build-instructions-for-the-coding-agent-read-before-coding.md`
- `docs/references/13-persistence-state-and-artifact-model.md`
- `docs/references/20-local-application-service-api-and-real-time-transport.md`
- `docs/references/24-release-engineering-contract-first-launch-must-work.md`
- `docs/references/25-debugging-and-verification-runbook-for-coding-agents.md`

## Procedure
Create src layout, validated config, migrations and content-addressed artifacts. Use transactional state/event/outbox writes, worker leases and single owner of embedded indexes. Implement authenticated loopback API and SSE replay with typed event sequence, generated OpenAPI types, stale approvals, idempotency and safe shutdown. Implement CLI and startup readiness independent of LLM. Test rollback, process restart, browser reload, port collisions, invalid input and direct API bypass. Keep heavy work out of HTTP event loop.

## Outputs and acceptance
Working vertical slice; real endpoint and process integration tests; no fake API payloads.

Record actual commands, exit codes, artifact paths and failures in `VERIFICATION.md`; update state and handoff. If unavailable, mark BLOCKED or NOT_RUN; never fabricate a result or weaken guardrails.
