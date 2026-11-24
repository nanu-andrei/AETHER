# AETHER v4.1 reference / chapter 38

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 38. Writing skills, tools and controlled improvement

Add **two auxiliary runtime skills** to the three memory skills: `publication-style-analysis` and `academic-style-review`. Total after this extension: **20 core scientific stage skills + 5 auxiliary runtime skills + 1 development release-verification skill = 26 skills**. No change to original stable stage IDs. The style subgraph is mandatory for calibrated writing and revisions, using the existing quota manager and persisted artifact contracts.

### 38.1 `skills/publication-style-analysis/SKILL.md`

Front matter `name: publication-style-analysis`; description: discover, verify and abstract rhetorical patterns from relevant ranked full research papers without copying text or weakening claim standards. Inputs: research domain, target venue/article type, selected papers, approved ranking snapshot, rights settings and prior profile version. Tools: `search_ranked_exemplars`, `verify_venue_rank`, `verify_publication_track`, authorized discovery/acquisition tools, `get_exemplar_metrics`, `record_move_observation`, `propose_style_profile`, `get_applicable_lessons`. Procedure: search actual publications, validate identity/rank/track/access, parse full text, annotate rhetorical roles, aggregate across independent author groups, identify counterexamples and target-guideline constraints, produce original transferable guidance, request approval of exact version. Outputs: verified exemplar manifest, observations, metrics, profile version, rejected candidates, limitations and approval ID. Acceptance: each active pattern traces to eligible sources and locators, no copied exemplar prose, no rights violations, insufficient evidence produces explicit `limited` state. Failure: use bounded search/retry, pause for rights/track ambiguity, retain previous valid profile on interrupted update. Never invent rankings, article types, styles or observations.

### 38.2 `skills/academic-style-review/SKILL.md`

Inputs: section AST and approved claims, evidence IDs, active style profile, prior review history, target guidelines and exact manuscript hash. Tools: `get_section_style_patterns`, `get_writing_profile`, `get_revision_diff`, `find_recurring_issues`, `check_originality`, `record_style_review`, read-only source/claim tools. Procedure: assess purpose, rhetorical completeness, argument flow, precise terminology, concise technical language, scope/hedging, metric and figure context, source similarity and consistency; produce actionable issues with paragraph IDs and severity; verify edits do not introduce changed facts/citations; escalate suspected copying or unresolved scientific changes. Outputs: structured style report, originality report, actionable revision suggestions and verification invalidation flags. Acceptance: no unsupported strengthened claims, no unresolved substantive originality issues, all mandatory target guidelines checked, no automatic pass from score alone. Style improvements cannot override reviewers or approval gates. On insufficiency or uncertain semantic match, mark human inspection needed.

### 38.3 Tool registry extension and orchestration

| Tool | Typed result / boundary |
|---|---|
| `search_ranked_exemplars` | Candidate bibliographic records and source URLs, no implicit eligibility |
| `verify_venue_rank` | Canonical venue and snapshot ID, rank, verification status |
| `verify_publication_track` | Main full-paper track verification or explicit unknown |
| `get_exemplar_metrics` | Locally computed document/section metrics with locators and parser version |
| `record_move_observation` | Validated proposed observation, not active policy |
| `propose_style_profile` | Versioned candidate, source provenance, approval required |
| `get_writing_profile` | Current approved or run-pinned valid profile, status and source IDs |
| `get_section_style_patterns` | Scoped abstracted pattern cards, no raw exemplar paragraphs |
| `check_originality` | Local overlap candidates, source locators and review status, not proof of plagiarism absence |
| `record_style_review` | Validated version-bound findings, not an approval authority |

Use existing deterministic acquisition and RAG tools as appropriate. Extend stage 04 with exemplar search plan, 05/06 with rank/track eligibility, 07–09 with permitted processing and pattern collection, 11 with independent style analysis subgraph, 14 with approved playbook and section moves, 15 with separate style/evidence lanes, 17 with independent academic-style reviewer, 18 with scientific and originality gates, 19 with graph-assisted targeted revision, 20 with manifest/report export. Before stage 14, LangGraph verifies profile status and exact approval or recorded limited-profile drafting decision. Before stage 20, check current profile and originality report hash against manuscript; changing any relevant paragraph reruns overlap and scientific verification. The style profile cannot create/approve citations. Persist all work and revision outcomes in Mnemosyne. A previous valid profile can be reused for same domain/article type only after rights/rank/current status validation. Do not search/download on every edit when the pinned corpus remains valid. All tools need registry mapping, permissions and tests. Add `style.*` events to SSE with no raw copyrighted paragraphs.

### 38.4 Originality checks and wording review

Implement local deterministic comparison using normalized word n-grams, exact long-sequence matching and optional near-duplicate similarity (e.g. MinHash for candidate retrieval); compare draft against all lawfully processable source texts and prior drafts. Preserve source locators for human inspection. Starting heuristics: flag exact matches of 12 consecutive normalized words, and flag strong paragraph-level n-gram overlap for manual review; calibrate on labeled examples including common technical terms, definitions, citations, quoted material and method names. Do not equate a threshold with proof of copying or no plagiarism. A similarity score alone cannot validate originality; semantic close paraphrases need independent reviewer inspection. Distinguish matches to author's own prior text and third-party work; flag possible duplicate-publication concerns where relevant. Proper attribution does not authorize copying long text. Never optimize for evading a similarity checker; revise from underlying evidence and your own argument, or quote briefly only when necessary, authorized and cited.

```python
import re
from collections.abc import Iterable

def normalized_words(text: str) -> list[str]:
    return re.findall(r"\b\w+\b", text.casefold())

def ngrams(words: list[str], n: int) -> Iterable[tuple[str, ...]]:
    if n < 1:
        raise ValueError('n must be positive')
    for i in range(max(0, len(words) - n + 1)):
        yield tuple(words[i:i+n])

def shared_exact_sequences(draft: str, exemplar: str, n: int = 12):
    return set(ngrams(normalized_words(draft), n)) & set(
        ngrams(normalized_words(exemplar), n)
    )
```

This small example is a screening primitive, not the production check. Implement offset-preserving normalization, indexed source candidate retrieval, merged overlapping matches, math/boilerplate-aware adjudication, permission constraints and local-only processing. Do not expose matching copyrighted passages in logs, public reports or graph exports. Record source ID/locator, matched lengths and reviewer decision; resolve false positives explicitly. Use rights-cleared fixtures for tests. No internet-wide originality guarantee; report checked corpus coverage and limitations. Never upload entire draft to an external plagiarism service without informed user consent. Compare after all final edits; unresolved likely copying blocks export. If a source is unavailable for comparison, report coverage gap and seek review rather than stating it was checked.
