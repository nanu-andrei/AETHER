---
name: revision-planning
description: Plan exact base revision and dependency closure without overwriting accepted versions.
---

# Inputs
exact base, user request, verified memory, dependency map

# Allowed tools
get_revision_diff, trace_revision_impact, propose_revision_plan, registered read-only evidence and result tools

# Procedure
Classify request; use recalled memory and exact base hash. Identify targeted and unchanged sections, changed claims, evidence and results; ask server to compute dependency closure. Propose bounded authorized reruns; compare candidate and original, reverify changed claims and downstream assets; never promote branch or approve.

# Output
RevisionPlan with base hash, target IDs, required stages, unchanged artifacts, evidence, risks and budget.

# Acceptance and failure routing
Complete downstream closure and current base; on stale head or insufficient data hold/replan. New experiments require actual data, not generated results.

# Shared requirements
Enforce tool scope in code. Persist output ID, schema_version, input fingerprint, warnings and status. Test success, invalid input, cancellation, quota, stale state, project isolation and recovery. See chapters 28–35 for complete contracts. Never fabricate data or bypass approval.
