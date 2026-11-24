---
name: academic-style-review
description: Review scientific prose, style, originality and factual fidelity.
---

Inputs: section AST and approved claims, evidence IDs, active style profile, prior review history, target guidelines and exact manuscript hash. Tools: `get_section_style_patterns`, `get_writing_profile`, `get_revision_diff`, `find_recurring_issues`, `check_originality`, `record_style_review`, read-only source/claim tools. Procedure: assess purpose, rhetorical completeness, argument flow, precise terminology, concise technical language, scope/hedging, metric and figure context, source similarity and consistency; produce actionable issues with paragraph IDs and severity; verify edits do not introduce changed facts/citations; escalate suspected copying or unresolved scientific changes. Outputs: structured style report, originality report, actionable revision suggestions and verification invalidation flags. Acceptance: no unsupported strengthened claims, no unresolved substantive originality issues, all mandatory target guidelines checked, no automatic pass from score alone. Style improvements cannot override reviewers or approval gates. On insufficiency or uncertain semantic match, mark human inspection needed.

## Shared acceptance
Only typed, scoped tool calls. Respect current versions and approval gates; persist evidence IDs and failure states. Use the applicable detailed contract in chapter 38 plus chapters 28–39. Implement deterministic validation and negative tests; no self-activation or unsupported scientific claims.
