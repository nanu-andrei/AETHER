# AETHER v4.1 reference / chapter 36

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 36. AETHER Scriptorium — learn from published B/A/A* papers (mandatory)

**Revision 4.1 extension.** AETHER shall build a separate, evidence-traceable corpus of high-quality published scientific papers and learn reusable scientific argumentation, structure, terminology conventions, experimental reporting and editorial craft. This is a normative enhancement to stages 04–09, 11, 13–19 and the master agent's graph memory. It does not require model fine-tuning, paid APIs or verbatim copying. The writer must produce original prose grounded in the project's own evidence; prestige and elegance do not certify a claim. The agent must not optimize for imitating an individual author, disguising copied text, defeating plagiarism detection or promising acceptance at a ranked conference. Use multi-source abstracted patterns, not sentence-by-sentence rewrites of papers. All generated artifacts and scientific claims retain existing provenance requirements.

### 36.1 Ranked venue policy and source eligibility

Use the official ICORE/CORE conference rankings, not informal tier lists or the model's memory. The default ranking snapshot for this specification is **ICORE2026, checked 2026-11-24**, with official record URLs. Accept B, A and A*; prioritize A and A*. Store ranking year independently of publication year. A venue's current rank does not prove its historical rank; when the user specifies publication-era ranking, use the matching archived list and do not substitute today's rank. Do not infer rankings from journal impact factors, citation counts, association with a parent conference, or keywords in venue names. Unranked, merged, unknown, national labels, journal-published entries and venues absent from the chosen list are not eligible for this conference-style corpus unless another authorized ranking system is explicitly configured and documented. A journal or unranked work can still be valid **scientific evidence**. This threshold applies to writing exemplars, not all relevant literature or user-selected scientific papers.

Verify the exact published paper against a publisher's proceedings, official program, DBLP or institutional record. Filter to peer-reviewed full research papers comparable to the intended article type; exclude posters, demos, abstracts, keynotes, workshop papers, tutorials and short papers unless an explicitly separate article-type profile is selected and the venue itself is independently ranked. A workshop co-located with MobiCom is not MobiCom main-track research. Verify title, DOI, author list, year, track/type and proceedings; resolve exact venue ID; log ambiguities and require resolution rather than assuming. Record full-text source, version, access/license, allowed processing purposes, file hash and metadata verification evidence. Public accessibility is not a blanket license for redistribution, model training, or sending text to a third-party model. Follow applicable licenses, publisher terms and user's external processing consent. Where external transmission is not permitted, use locally computed structural metrics and human-created abstract annotations; never send restricted full text to Gemini. Do not commit copyrighted PDFs to public repositories or bundle them in application fixtures unless licensed to do so.

Default acquisition goal: 8–15 relevant eligible full research papers per project, preferably from multiple author groups and venues, with at least 5 verified and successfully profiled before calling the style corpus calibrated. At least 3 should be A/A* if available; include at least 2 reasonably recent papers when the domain offers them. No arbitrary inclusion to meet quota: record gaps, use additional search within budget, or show uncalibrated/limited-corpus status; a user can approve an explicitly labeled generic writing profile for drafting, but cannot falsely mark ranked calibration complete. Use user-selected papers first when eligible; avoid duplicates/preprint/published version double counting. Rank by task/domain relevance and article type before recency or rank; reserve diversity across systems, evaluation techniques and author groups. No hard-coded DOI assumptions for future projects.

### 36.2 Verified starter catalog for Wi-Fi sensing research

These are real published references located for the first CSI project. Venue ranks below are current ICORE2026 snapshot values, not claims about rank in each historical publication year. MobiCom A*: https://portal.core.edu.au/conf-ranks/27/ ; MobiSys A: https://portal.core.edu.au/conf-ranks/45/ . Official program for 2024: https://sigmobile.org/mobicom/2024/program.html . This catalog is a seed, not an automatically downloaded or approved corpus. Verify exact track, rights, final file and identity during ingestion. These works address different sensing tasks; never assume that tracking or gesture recognition establishes stationary occupancy performance.

| Seed | Published paper and venue | Identifier / source | Writing craft to investigate |
|---|---|---|---|
| S01 | Song et al., *SiWiS: Fine-grained Human Detection Using Single WiFi Device*, MobiCom 2024 (A*) | DOI https://doi.org/10.1145/3636534.3690703 ; author/institution PDF https://inss.egr.msu.edu/papers/song24_mobicom_siwis.pdf | Abstract organizes motivation, practical bottleneck, proposed hardware/software solution, prototype and evaluation; early schematic makes system contribution concrete. Hardware add-on is not equivalent to our router-only CSI method. |
| S02 | Qian et al., *Widar2.0: Passive Human Tracking with a Single Wi-Fi Link*, MobiSys 2018 (A) | DOI https://doi.org/10.1145/3210240.3210314 ; author PDF https://cswu.me/papers/mobisys18_widar2.0_paper.pdf | Early comparative table connects deployment constraints to design rationale; technical challenges are paired with solution components. A single link uses a transmitter/receiver pair; it is not proof of monostatic operation. |
| S03 | Pu et al., *Whole-home gesture recognition using wireless signals* (WiSee), MobiCom 2013 (A*) | DOI https://doi.org/10.1145/2500423.2500436 ; university page https://ubicomplab.cs.washington.edu/publications/whole-home-gesture/ ; PDF https://ubicomplab.cs.washington.edu/pdfs/whole-home-gesture.pdf | Concrete use cases establish motivation; challenge-led technical introduction, prototype-specific evaluation and a compact abstract. Historical best-paper award is documented by https://www.ece.uw.edu/spotlight/wisee-receives-best-paper-award-at-mobicom-2013/ . |
| S04 | Wang et al., *E-eyes: Device-free location-oriented activity identification using fine-grained WiFi signatures*, MobiCom 2014 (A*) | DOI https://doi.org/10.1145/2639108.2639143 ; university record https://www.researchwithrutgers.org/en/publications/e-eyes-device-free-location-oriented-activity-identification-usin/ ; candidate author PDF https://personal.stevens.edu/~ychen6/papers/eyes%20mobicom14%20wang.pdf | Candidate for experimental scope, adaptation and bounded performance reporting; full-text rhetorical analysis pending. |
| S05 | Wang et al., *Understanding and Modeling of WiFi Signal Based Human Activity Recognition* (CARM), MobiCom 2015 (A*) | DOI https://doi.org/10.1145/2789168.2790093 ; DBLP https://dblp.org/rec/conf/mobicom/WangLSLL15 | Candidate for model-driven methodology and evaluation structure; obtain authorized full text and profile it before use. DBLP marks publisher access closed. |

Initial observations S01–S03 are derived from inspected public PDF pages and metadata, not an exhaustive structural analysis of all papers. S04–S05 have bibliographic verification but not full-text structural review in this specification. The coding agent must do the actual complete extraction, section and paragraph profiling and verification. Add recent domain-specific A/A* exemplars through the discovery tools; don't limit the corpus to these older classics. In particular, the CSI case must include recent work on fine-grained sensing and distinguish motion detection, occupancy detection, stationary-presence detection, localization, tracking, single-link and monostatic sensing. Exclude unrelated work even if rank is high. Do not cite a style-only exemplar merely because it informed writing style; cite it only if it supports an actual scholarly statement.

### 36.3 Acquisition and typed eligibility implementation

Create `src/aether/writing_style/{ranking.py,selection.py,profiles.py,retrieval.py,validation.py,similarity.py}` plus `config/style_sources.yaml`, versioned ranking snapshots, source manifest, per-project `style_profiles/` and `style_evaluations/`. The ranking service imports a verified official data export or user-provided snapshot with source URL, version and SHA-256; use official permitted access routes, cache locally, never assume an undocumented scraping API. Provide an explicit manual-verification workflow if official machine-readable data is unavailable. Validate rank against canonical conference record ID. On an ambiguous venue, return `UNVERIFIED`; no automatic promotion. Resolve OpenAlex/Crossref/DBLP records to canonical identifiers; use a verified publication identity, not OpenAlex source type alone.

```python
from enum import StrEnum
from pydantic import BaseModel, ConfigDict

class Rank(StrEnum):
    A_STAR = 'A*'
    A = 'A'
    B = 'B'
    OTHER = 'OTHER'
    UNKNOWN = 'UNKNOWN'

class ExemplarRecord(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    paper_id: str
    canonical_venue_id: str
    doi: str | None = None
    publication_year: int
    ranking_snapshot_id: str
    rank: Rank
    full_research_track_verified: bool
    publication_verified: bool
    retracted: bool
    rights_reviewed: bool
    local_processing_allowed: bool
    external_processing_allowed: bool
    fulltext_verified: bool
    source_sha256: str | None = None

def eligible_for_profile(r: ExemplarRecord, expected_snapshot: str) -> bool:
    return (
        r.ranking_snapshot_id == expected_snapshot
        and r.rank in {Rank.A_STAR, Rank.A, Rank.B}
        and r.full_research_track_verified and r.publication_verified
        and not r.retracted and r.rights_reviewed
        and r.local_processing_allowed and r.fulltext_verified
        and bool(r.source_sha256)
    )
```

The predicate is a reduction of independently verified canonical metadata, not an LLM authorization check; validate actual file hash and rights record separately. Never trust model-supplied booleans for approval. `external_processing_allowed` gates external calls separately; eligible local exemplars can be profiled with local code or manually approved annotations. Invalidation when retraction/ranking/rights status changes must mark dependent profiles stale, remove them from active retrieval and record reason. Preserve historical audit records consistent with retention rights. A cached snapshot is labeled with date; offline use requires explicit policy allowing that snapshot.

```yaml
writing_style:
  enabled: true
  ranking_system: ICORE
  ranking_snapshot: ICORE2026
  allowed_ranks: ['A*', A, B]
  preferred_ranks: ['A*', A]
  required_article_type: full_research
  min_profiled_exemplars: 5
  target_profiled_exemplars: 10
  min_preferred_rank_exemplars: 3
  prefer_recent_years: 5
  max_exemplars: 15
  min_distinct_author_groups: 3
  require_rights_review: true
  allow_uncalibrated_draft_with_explicit_label: true
  style_only_context: abstracted_profiles
  raw_example_prose_in_writer_prompt: false
  require_originality_review: true
  profile_version: 1
```

Separate eligibility status (publication, rank, track, rights) from profile quality status and profile activation. Store rejected/blocked candidates and why. All thresholds configurable within approved policy; cannot relax rank floor or scientific requirements through self-learning. If a user needs another field or article type, build a separate profile and explicitly re-evaluate.
