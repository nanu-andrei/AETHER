# AETHER v4.1 reference / chapter 39

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 39. Publication-grade review, UI and release acceptance

### 39.1 Independent writing quality rubric

Use a human-reviewable 0–4 scale per category: 0 absent/invalid, 1 substantial problems, 2 incomplete, 3 clear/adequate, 4 precise and convincing. Review issues must cite draft paragraph/claim IDs and profile patterns; scores never certify scientific truth or predict acceptance.

| Category | Weight |
|---|---:|
| Problem framing and contribution clarity | 15 |
| Argument and section coherence | 15 |
| Methodological transparency and reproducibility | 20 |
| Evidence-grounded precision and qualification | 20 |
| Experimental reporting and figure/table integration | 15 |
| Original prose, terminology and concision | 10 |
| Target venue structure and formatting | 5 |

Proposed target >= 85/100 with no applicable dimension below 3/4; nonapplicable categories explicitly justified and weighted denominator adjusted, not silently dropped. Independent human review required for scientific publication. Any critical unsupported claim, missing required result verification, unauthorized processing, copied prose, fabricated citation or misrepresented rank is a hard failure regardless of score. Distinguish stylistic assessment from readiness to submit; target venue acceptance is unknowable in advance. Review all changes against prior accepted facts. For controlled learning, compare baseline and candidate style policies on at least 20 held-out section/revision scenarios (multiple paper topics if promoting beyond one project), paired blind rubric assessment, scientific fidelity and originality gates, predefined improvement criterion and uncertainty; no tuning to holdout. Require human approval of exact profile candidate and no factual or originality regressions. Persist outcomes in graph and enable rollback. An eloquent draft with weaker science must score as a failure, not an improvement.

### 39.2 UI additions (within existing nine screens)

Literature Vault adds `Research evidence` / `Writing exemplar` roles, ranked venue badge with snapshot/year tooltip, article-type and rights status, source links, eligibility reason and verified profile state. Manuscript Studio adds `Publication craft` inspector showing section intent, active rhetorical pattern cards, current approved profile, coverage and paragraph-level review issues; one-click request scoped revision with exact version comparison. Evidence Atlas keeps factual evidence and style cards visually/functionally distinct; clicking a style pattern opens sources and locators without injecting prose into the manuscript. Mnemosyne shows profile versions, successful/rejected editing attempts and evaluation trend. Review Tribunal adds style rubric, originality match locators, coverage and mandatory decisions; no fake similarity percentages. Do not add a tenth navigation screen. Use existing premium design language, responsive inspector, keyboard navigation, actual source-backed content and existing reduced-motion rules. Verify actual production UI and screenshot all states including insufficient corpus, unverified rank, rights blocked, pending approval and rejected style revision. Never confuse a ranked venue indicator with certification that AETHER's manuscript is A* quality.

### 39.3 Definition of done and debugging

Append to release requirement manifest and evaluator; mandatory gates extend REL-001..027 (including new graph gates):

| Gate | Required tests and artifacts |
|---|---|
| REL-028 | Official versioned rank provenance; valid A*/A/B fixtures accepted, C/unranked/unknown/workshop/poster/ambiguous identities rejected; actual live lookup for at least one eligible venue; published full-paper identity check |
| REL-029 | Real eligible exemplar processing, rights enforcement, profile observations traceable to page/paragraph; two-lane RAG isolation; 5 eligible profiled sources for calibrated reference project, or explicit blocker; authorized live discovery/acquisition/profile smoke |
| REL-030 | Originality and scientific fidelity: exact-copy and near-copy fixtures flagged; normal domain vocabulary handled; style-only citation misuse rejected; numeric/claim strengthening invalidates approval; final manuscript hash binding |
| REL-031 | Graph-aware manuscript revision preserves prior facts, recalls prior style findings, creates versioned profile/lesson, rejects regressions and requires approval; evaluated candidate never self-activates |
| REL-032 | Production UI style inspectors, source links, rank provenance, profile approval, scoped revisions, originality review and all degraded states; screenshot and browser interaction evidence; nine screens remain functional |

Test matrix: A* main-track paper versus co-located workshop with same acronym; exact title DOI mismatch; conference renamed/merged; unavailable rank snapshot; accessible PDF with disallowed external processing; two-column parser ordering failure; single-source pattern proposed as universal; style-only result in literature evidence query; copied abstract; paraphrase that changes numerical result; legitimate standard acronym; unsupported superlative; unverified ranking promoted through feedback; approved old style profile invalidated by a source rights/retraction change; profile version changed mid-run; graph retrieval from rejected draft; review score improved but claim fidelity fails. Use explicit golden fixtures and adversarial inputs. For live reference run, search at least two ranked venues, download authorized documents, compute profiles, run a style-aware revision using Gemini with consent and quota, compare against baseline draft and verify actual exported artifact. If full corpus, live calls, human judgment or rights are unavailable, label relevant gate BLOCKED/NOT_RUN rather than pretending success. No paid fallback.

Debug runbook: incorrect rank → inspect canonical venue, snapshot and official track evidence; reject ambiguity; inadequate style retrieval → inspect role/article type filters, profile version, graph eligibility, ranking snapshot and corpus coverage; do not let evidence search return style records; robotic prose → inspect paragraph move plan, remove template overfitting and ask independent reviewer; copied wording → isolate source match, discard affected draft and rewrite from verified claim plan without raw example prose; factual drift → diff claim AST and numerical IDs, invalidate approvals, rerun verification; style profile mismatch → re-pin valid profile and replan revision; quota failure → save checkpoint and resume. Every fix adds regression test; never lower guardrails to reach desired style score.

Add `ranked-exemplar-manifest.json`, `venue-rank-snapshot.json`, `writing-profile.json`, `style-pattern-registry.json`, `style-review.json`, `originality-review.json`, `style-revision-evaluation.json`, `style-ui-review.md` and exact profile/hash identifiers to release bundle. These contain metadata, original summaries and locators only; no unauthorized redistribution. Update `requirements.yaml`, release verifier skill, stage contracts, tool registry, README, setup and traceability matrix. The actual production release must satisfy all original and new gates. This specification provides researched seed sources and architecture, not a validated corpus or implemented app. The coding agent must perform full-text verification and demonstrate outcomes with actual artifacts.
