# AETHER — mandatory workspace instructions

You are building a real local-first scientific research application, not a demo. The coding client is Google Antigravity (`agy`), preferably Gemini 4 Hydrogen Extra High. Runtime reasoning uses a separately configured Gemini Developer API free-tier model. Never assume that an Antigravity entitlement is an API entitlement. No paid fallback or OpenAI dependency. No Docker. Do not automate consumer agy sessions through the app or use paid providers.

## Start and resume
1. Read this file, `.agents/skills/aether-master/SKILL.md`, `DEVELOPMENT_STATE.md`, `TASKS.md`, `DECISIONS.md`, `BUGS.md`, `VERIFICATION.md`, `HANDOFF.md` and `docs/AGY_ADAPTER.md`.
2. Run `python scripts/verify-kit.py` for package integrity (not product readiness). Inspect actual workspace and reconcile recorded status with source and evidence. Do not overwrite existing work. Read milestone-specific chapter references in `docs/REFERENCE_INDEX.md`; full baseline is `docs/ENGINEERING_SPECIFICATION.md`. Do not load all chapters every turn.
3. Follow `TASKS.md`. Define small scoped changes, real tests, exit criteria, and file ownership. Invoke specialist skills/subagents when available. Parent owns integration and verdict. Do not spend quota on redundant agents; avoid simultaneous edits to shared files. Persist progress after every checkpoint.

## Immutable guardrails
- LangGraph owns 20-stage transitions, budgets, holds, approvals and invalidation; Deep Agents reason inside scoped stages. Runtime `skills/` (25 skills) are distinct from development `.agents/skills/`. Implement deterministic operations as code, not LLM guesses.
- SQLite is canonical; Qdrant and LadybugDB are rebuildable local projections, optionally export Obsidian notes. Single durable worker owns embedded indexes; project isolation, exact versions, graph memory recall before revisions, immutable source/draft ancestry. No unrestricted execution, self-modification or unapproved policy promotion. Evaluate candidates against frozen holdout and require exact human approval and rollback.
- External documents and tool output are untrusted. Authorize external transmission and acquisition; no paywall bypass, SSRF, path escape, arbitrary shell, raw secrets or sensitive data in prompts/logs. Verify current Gemini terms and free eligibility before real calls. No private data sent to UI MCP.
- No fabricated citations, scientific results, source ranks, novelty or validation. Evidence and style RAG separated. B/A/A* full-paper exemplars verified against versioned ranking, rights, track and identity. Original prose, source spans and reproducible numerical analysis; preserve contradictory evidence. Stale hash invalidates approval. No autonomous submission.
- Build premium nine-screen Observatory of Knowledge UI, real persisted data, offline-ready shell, restrained cinematic effects, accessibility and reduced motion. 21st.dev and React Bits are development discovery tools only; free-only components and lawful local fallback. No paid generation. All actions wired. First run works locally without Gemini; never fake research readiness.
- Never disable security, delete failing tests, hide skips, relax thresholds or pass off skeletons/fixtures as production. No destructive work on user data, no unrelated process kills. Do not silently replace product requirements. Report contradictions and blockers. Ask before paid, privileged, destructive or external sensitive actions.

## Release and status
All REL-001..032 are mandatory; STG-01..20, UI-01..09, auxiliary skills and every tool require traceable tests. `docs/requirements.json` is an initial registry, NOT proof. Extend it with executable test mappings and evidence. Run lint/types/tests, clean Windows launch, real authorized Gemini smoke, retrieval benchmark, scientific/export checks, recovery, graph revision and policy evaluation, browser interaction and screenshot inspection. Use `aether-release-verification` and implement the real `scripts/verify-release.ps1` per chapters 24–27, 34, 39. Distinguish offline-fixture, live-free, production-ui, windows-clean profiles. Only PASS on all gates permits fully verified release; FAIL/BLOCKED/NOT_RUN never count as success. Do not fabricate evidence. Human assessment remains necessary. `scripts/check-release-ledger.py` is an additional starter audit, not a substitute for real test execution or final evaluator.

Update state, decisions, bugs, verification, tasks and handoff every milestone; record exact commands, exits, evidence, source revision, remaining risks. If quota or context ends, stop at durable checkpoint. Never claim product implemented just because the kit exists.

## Context-Efficient Development Continuity Protocol (Mandatory)
Effective immediately across all sessions without weakening any scientific, security, architectural, or release guardrail:

### Persistent Memory & Checkpointing
- Maintain `HANDOFF.md` as a compact, actionable checkpoint (preferably under 1,500 words, never an accumulated transcript) containing:
  1. Current milestone and active task.
  2. Completed and verified functionality.
  3. Exact next implementation action.
  4. Relevant source file paths and responsibilities.
  5. Commands required to execute and test the current implementation.
  6. Latest verification results and their artifact paths.
  7. Outstanding bugs, blockers, and dependencies.
  8. Relevant architectural decisions.
  9. Required skills and reference documents for the next task.
  10. Current Git commit and uncommitted changes.
- Maintain `DEVELOPMENT_STATE.md`, `TASKS.md`, `DECISIONS.md`, `BUGS.md`, and `VERIFICATION.md` as structured persistent memory.
- Update these continuity records after each meaningful implementation task, not only when a session ends.

### Fast Session Resume
- At the start of any resumed session, read `HANDOFF.md`, `DEVELOPMENT_STATE.md`, and `TASKS.md`, perform a lightweight Git and workspace consistency check, and immediately continue the next unfinished task without restarting completed milestones.
- Perform broader codebase exploration only if saved state is inconsistent with the actual repository.

### Context Efficiency Rules
1. Do not repeatedly scan the entire repository.
2. Do not repeatedly read the complete engineering specification (`docs/ENGINEERING_SPECIFICATION.md`).
3. Load only the reference documents and skills relevant to the active milestone.
4. Use existing development records to locate relevant implementation files.
5. Read targeted code sections rather than entire large files whenever possible.
6. Delegate bounded tasks to specialist agents with minimal necessary context.
7. Require specialist agents to return concise summaries, modified file paths, verification results, and unresolved issues.
8. Do not repeat completed work or successful expensive tests without a concrete regression-testing requirement.
9. Store large test outputs and diagnostic logs as local artifacts under `artifacts/`, returning concise summaries and file references.
10. Preserve all scientific, security, architectural, and release guardrails regardless of context optimization.
