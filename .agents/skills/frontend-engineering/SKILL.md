---
name: frontend-engineering
description: Build functional static Next.js screens, typed API integration, editor and live workflow.
---

# Frontend Engineering

Read root `AGENTS.md` first and current ledgers. Use `docs/AGY_ADAPTER.md` for client setup.

## Load these references on demand
- `docs/references/20-local-application-service-api-and-real-time-transport.md`
- `docs/references/21-aether-ui-premium-scientific-command-center.md`
- `docs/references/22-testing-evaluation-observability-and-performance.md`
- `docs/references/24-release-engineering-contract-first-launch-must-work.md`
- `docs/references/26-visual-definition-of-done-the-aether-first-impression.md`
- `docs/references/33-mnemosyne-ui-obsidian-export-and-operations.md`
- `docs/references/39-publication-grade-review-ui-and-release-acceptance.md`

## Procedure
Implement static routes and query IDs compatible with FastAPI serving. Generate client types from real OpenAPI. Implement loading/empty/blocked/error/reconnect states and actual action handlers; SSE replay deduplicates events and recovers gaps. Use TanStack Query and scoped UI state. Lazy-load graph, PDF, chart and editor. Test all nine screens against production API with fixture data explicitly labeled; test actual revision/approval, keyboard, responsive and stale edit flows. Pair with cinematic-ui for design review.

## Outputs and acceptance
Production static build, nine working screens, action coverage and Playwright traces.

Record actual commands, exit codes, artifact paths and failures in `VERIFICATION.md`; update state and handoff. If unavailable, mark BLOCKED or NOT_RUN; never fabricate a result or weaken guardrails.
