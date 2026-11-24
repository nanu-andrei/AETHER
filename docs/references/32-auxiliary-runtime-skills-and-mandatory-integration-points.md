# AETHER v4.1 reference / chapter 32

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 32. Auxiliary runtime skills and mandatory integration points

Create the following skill directories using the standard SKILL.md front matter and stage-contract convention in chapter 16. They are additional bounded subgraphs/hooks, not replacements for the existing stages. Deep Agents must receive a scoped filesystem backend and only the tools enumerated for each skill; enforce scope in Python. The names below are stable identifiers.

| Skill | Required inputs | Allowed agent tools | Output and acceptance gate |
|---|---|---|---|
| `research-memory-recall` | project, base snapshot, stage, active policy, question | `get_memory_context`, `search_research_memory`, `find_prior_revisions`, `traverse_claim_lineage`, `get_applicable_lessons`, `find_recurring_issues` | Canonically hydrated MemoryContext; provenance and current statuses; no stale/rejected material treated as active evidence |
| `revision-planning` | exact base, user request, verified memory, dependency map | `get_revision_diff`, `trace_revision_impact`, `propose_revision_plan`, read-only evidence and result tools | Validated scoped RevisionPlan; complete downstream dependency closure, explicit unchanged artifacts, bounded retry budget, no invented new data |
| `improvement-learning` | run outcomes, verified reviews, feedback, baseline policy | `find_recurring_issues`, `get_applicable_lessons`, `propose_lesson`, `propose_policy_candidate`, `compare_policy_evaluation`, `request_memory_review` | Candidate lesson/policy, provenance and evaluation plan; no activation by agent, no self-modification, explicit inconclusive/no-change outcome |

Each skill must implement happy, negative, cancellation, quota, stale state, project isolation and deterministic fixture tests. Require a persisted output ID before downstream transition. In stage 03 recall prior project objectives/accepted constraints, in 06 recall relevance errors, in 10/11 recall evidence misses, in 13 recall rejected novelty assertions, in 14/15 recall approved organization and draft lineage, in 17/18 check previously identified issues and current evidence, in 19 perform scoped revision, and after stage 20 record outcomes. Initial project with no history produces an explicitly empty valid context, not an error. Projection lag or stale approval is not equivalent to empty memory. Do not make LLM calls for pure graph traversal or event persistence.
