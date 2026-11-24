---
name: improvement-learning
description: Propose scoped lessons and versioned policies and evaluate them without self-approval.
---

# Inputs
run outcomes, verified reviews, feedback, baseline policy

# Allowed tools
find_recurring_issues, get_applicable_lessons, propose_lesson, propose_policy_candidate, compare_policy_evaluation, request_memory_review

# Procedure
Separate scientific facts, preferences, rejected changes and unresolved feedback. Propose at most one scoped candidate per retrospective. Evaluate against frozen held-out fixtures and baseline, same conditions, scientific/security nonregression, predeclared benefit, uncertainty and bounded budget. Preserve provenance, report inconclusive outcomes. Human alone approves exact eligible policy version; support revoke/rollback.

# Output
Candidate lesson/policy, provenance, evaluation plan/report, eligibility and approval request or explicit no-change outcome.

# Acceptance and failure routing
No self-modification or activation; never weaken immutable guardrails or tune to holdout. Missing evidence, quota or failed comparison means hold/reject/inconclusive; retain baseline.

# Shared requirements
Enforce tool scope in code. Persist output ID, schema_version, input fingerprint, warnings and status. Test success, invalid input, cancellation, quota, stale state, project isolation and recovery. See chapters 28–35 for complete contracts. Never fabricate data or bypass approval.
