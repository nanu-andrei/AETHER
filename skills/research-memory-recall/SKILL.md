---
name: research-memory-recall
description: Retrieve valid prior graph memory with version, status, source and counterevidence.
---

# Inputs
project, base snapshot, stage, active policy, question

# Allowed tools
get_memory_context, search_research_memory, find_prior_revisions, traverse_claim_lineage, get_applicable_lessons, find_recurring_issues

# Procedure
Hydrate canonical records; filter project, scope, approved versions and applicability; distinguish rejected, stale and contradictory records from accepted facts. Retrieve lineage and prior recurring issues with bounded traversal, compare with authoritative source status. Initial project may return explicitly empty memory; projection lag or failure is not empty memory.

# Output
MemoryContext with canonical IDs, exact versions, source locators, relevance, warnings and unresolved issues.

# Acceptance and failure routing
All active evidence is valid and current; graph recall cannot create facts. If stale/lagged, reconcile or hold; do not proceed with false empty context.

# Shared requirements
Enforce tool scope in code. Persist output ID, schema_version, input fingerprint, warnings and status. Test success, invalid input, cancellation, quota, stale state, project isolation and recovery. See chapters 28–35 for complete contracts. Never fabricate data or bypass approval.
