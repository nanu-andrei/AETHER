# AETHER v4.1 reference / chapter 37

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 37. Rhetorical profiling, style RAG and graph-assisted writing

### 37.1 What to extract from exemplars

Parse document with existing section-aware parser; exclude reference list, copyright boilerplate, affiliations and page headers from prose statistics. Preserve source section IDs and page/paragraph locators for every observation. Use paragraph role classification, section order and word counts, figure/table role classification, citation placement and claim-strength analysis. Separate descriptive observation from prescriptive recommendation. Every inferred pattern requires evidence from multiple eligible papers or is explicitly marked single-example/optional. Do not copy unusual section titles, paragraph sequences, distinctive phrases, diagrams or research ideas. No raw full paragraphs in writing skills or prompts. Learn transferable patterns and write original paragraphs. Numeric distributions are descriptive and not mandatory quotas; use robust median and IQR rather than a fabricated universal style target.

| Section | Extracted characteristics and resulting writing guidance |
|---|---|
| Title | Specific research object and task; method/constraint when relevant; avoid unsupported superlatives |
| Abstract | Rhetorical sequence: problem/context → specific gap → approach → actual evaluation → scoped outcome; omit unsupported results and unnecessary details |
| Introduction | Move from domain motivation to concrete unresolved challenge; explain why existing options are insufficient; name the approach and evidence-backed contributions; maintain logical transition |
| Related work | Organize by method/assumptions, not chronological paper dumping; compare evidence on common dimensions; explain limits of comparability |
| Background | Define technical terms, units, notation and assumptions before use; include only necessary theory; trace sourced statements |
| Methodology | Problem formulation, inputs/outputs, system architecture, signal/data processing, algorithm rationale, parameter values and reproducible steps |
| Experimental setup | Hardware/software, environment, sampling, ground truth, protocol, controls, baselines, splits, metrics, repetitions and missing-data handling; report only what is known |
| Results | Research-question-driven evaluation; name comparator and denominator, quantify actual outcomes, explain uncertainty; figures/tables with meaningful captions and units |
| Discussion | Explain plausible mechanisms while distinguishing observation from hypothesis; compare conditions, generalization, alternative explanations and negative results |
| Limitations | Specify failure cases, assumptions, external validity, unavailable experiments and measurement constraints; do not hide weaknesses to appear prestigious |
| Conclusion | Answer research question using established results and scope; future work is clearly future, not a claim of achievement |

Language: favor concrete verbs, technical nouns, explicit subjects and clear logical transitions. Use active voice when it clarifies authorship or action; passive voice when process is primary, not blanket prohibitions. Define acronyms once; consistently use notation; avoid redundant generic introductions, empty importance claims, unqualified 'robust', 'novel', 'state-of-the-art', 'significant', 'real-time' and 'first'. Statistical significance requires appropriate analysis. Avoid excessive rhetorical flourish; formal does not mean inflated vocabulary. No arbitrary banned-word list or attempt to evade AI detectors. Target journal/conference author guidelines and venue template take precedence over exemplar-derived formatting habits. Record official author guideline source/version and whether the article uses IEEE, ACM or another template; never copy an ACM page layout into an IEEE manuscript merely because the exemplar is prestigious.

### 37.2 Typed profiles and local style analysis

```python
from typing import Literal
from pydantic import BaseModel, Field

Move = Literal['context', 'gap', 'question', 'challenge', 'method',
               'rationale', 'contribution', 'evaluation_setup', 'result',
               'interpretation', 'limitation', 'transition', 'other']

class MoveObservation(BaseModel):
    exemplar_id: str
    section_id: str
    paragraph_id: str
    page: int = Field(ge=1)
    role: Move
    abstract_description: str  # original summary, not copied text
    confidence: float = Field(ge=0, le=1)

class StylePattern(BaseModel):
    pattern_id: str
    version: int = Field(ge=1)
    article_type: str
    section_role: str
    ordered_moves: list[Move]
    recommendation: str
    counterexamples: list[str] = Field(default_factory=list)
    observations: list[MoveObservation]
    eligible_exemplar_ids: list[str]
    status: Literal['proposed', 'verified', 'active', 'stale', 'rejected']
```

Build a local metrics extractor using deterministic tokenization (document the tokenizer), section boundaries, sentence segmentation, paragraph count, median sentence length and IQR, presence of metric units/denominators, citations per section, figure callouts and section transitions. Handle math/abbreviations and two-column extraction carefully; low-confidence parse cannot become trusted metrics. Optional Gemini rhetorical classifier returns only roles, short paraphrased descriptions and source IDs through structured output; supply permitted minimal context, not unauthorized full text. Validate role labels, locator, eligible exemplar IDs and nonempty support. A default active transferable pattern requires at least 3 independent eligible exemplars; record exceptions and differences between subfields. Keep descriptive `observed_style_profile.json`, validated `style_pattern_registry.json`, and derived `writing_playbook.md` as immutable versioned artifacts. Human approves initial profile and material changes; newly found examples do not silently alter active writing policy.

### 37.3 Two-lane RAG — strictly separated purposes

```mermaid
flowchart LR
    A[Scientific writing request] --> B[Section intent and constraints]
    B --> C[Evidence RAG]
    B --> D[Style RAG]
    B --> E[Graph memory recall]
    C --> F[Verified facts, claims, results, citations]
    D --> G[Abstracted rhetorical moves and style constraints]
    E --> H[Prior accepted/rejected revisions and active lessons]
    F --> I[Section plan + original draft]
    G --> I
    H --> I
    I --> J[Independent scientific verification]
    I --> K[Style and originality review]
    J --> L[Human review and versioned manuscript]
    K --> L
```

Use a fifth scientific content collection `writing_style_profiles` (plus separate longitudinal memory indices from part IV). Index **only abstracted, rights-cleared profiles/patterns**, not verbatim exemplar paragraphs in this collection. Raw paper text stays under permitted scientific-source retrieval, with its own provenance and access constraints. Style retrieval filters by project/approved shared scope, article type, section role, profile version, current eligibility and `status=active`. Do not let style patterns pass as scientific evidence or show up in bibliography. A paper can be explicitly dual-purpose, but claims require independent evidence retrieval and citation verification from the scientific lane. Qdrant/FTS for pattern candidate retrieval and graph for relationships and prior outcomes. Limit to 3–5 high-relevance pattern cards per section and 2k style-context tokens initially. Profile version/hash is pinned for the run and persisted on each draft snapshot. The master agent can recall a prior effective pattern and its evaluation, but must not retrieve rejected or stale examples as active recommendations.

Add graph node types `VenueRankingSnapshot`, `VenueRecord`, `WritingExemplar`, `RhetoricalObservation`, `StylePatternVersion`, `WritingProfileVersion`, `StyleReviewFinding`, `OriginalityCheck`; typed relations `PUBLISHED_IN`, `RANKED_BY`, `OBSERVED_IN`, `ABSTRACTS_PATTERN`, `INCLUDES_PATTERN`, `USED_PROFILE`, `ADDRESSES_STYLE_FINDING`, `SUPERSEDES_PROFILE`, `EVALUATED_BY`. Integrate with canonical SQLite events, outbox and graph rebuild. For a revision request such as 'make Results read like an A* paper', graph recalls base draft, actual issues, accepted profile, prior attempts and source-grounded results. It selects transferable techniques (e.g., question-led results, clear figure linkage and explicit uncertainty), not wording of a particular paper. A request to strengthen a result never authorizes fabricating a comparator or a numerical improvement. Store new feedback and evaluate any candidate policy/style profile via chapter 31.

### 37.4 Writer input contract and revision procedure

```python
from pydantic import BaseModel, Field

class SectionWritingContext(BaseModel):
    project_id: str
    base_snapshot_id: str | None = None
    section_id: str
    approved_outline_id: str
    approved_claim_ids: list[str] = Field(default_factory=list)
    verified_result_ids: list[str] = Field(default_factory=list)
    evidence_bundle_id: str
    memory_context_id: str
    writing_profile_version_id: str
    style_pattern_ids: list[str] = Field(default_factory=list)
    target_guidelines_id: str
    required_moves: list[str] = Field(default_factory=list)
    unresolved_limitations: list[str] = Field(default_factory=list)
```

Hydrate only current, scoped, validated artifacts. Style cards cannot contain claim IDs unless independently linked via evidence; writer must use claim IDs in manuscript AST, not free-form made-up citations. Outline agent plans rhetorical moves and dependencies per section. Writing agent drafts from canonical facts, results and original research first, then revises for flow, concision and formality using abstracted style cards. Re-extract claims and compare numerical/citation deltas after each rewrite; any changed meaning invalidates affected verification. Preserve existing accepted facts and author choices unless a revision explicitly supersedes them. Review agent receives a separate context and scores semantic coherence, not merely similarity to exemplars. Final abstract/title generated after results, discussion and contributions are locked; if the results change, invalidate and regenerate affected summary sections. Do not require literal conformity to a single IMRaD template when research type differs. Document the rationale for deviations.

Example original, evidence-dependent rewrite pattern for CSI (not a statement of achieved results):

- Weak: 'Our system is a revolutionary and highly accurate solution for all indoor human detection problems.'
- Better, if methodology supports it: 'We evaluate a router-based CSI motion detector under empty-room and occupied-room conditions, focusing on its ability to distinguish movement from stationary occupancy.'
- Results template: 'Under [verified condition], [metric] was [verified result with units/denominator]. In [comparison condition], [verified result]. These observations support [bounded interpretation] but do not establish [unmeasured capability].'

The agent must resolve placeholders through actual result IDs or remove/mark incomplete the claim. Do not publish bracketed fake values. A high-quality negative result is acceptable; the system must not rewrite it into a positive outcome.
