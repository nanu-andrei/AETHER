# AETHER v4.1 reference / chapter 07

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 7. Hybrid, evidence-grounded RAG

1. Preserve original files and SHA-256 checksums. Parse with section boundaries and page mapping; retain table headers, equations and captions with relevant context. Store extraction confidence/flags.
2. Build hierarchical document → section → paragraph → chunk relationships. Use tokenizer-aware chunks; preserve source spans and both zero-based PDF page index and printed page label if known. Keep source version, parser version and embedding version.
3. Use separate collections: `literature_chunks`, `original_research`, `experiment_summaries`, `writing_guidelines`. Exact numerical data remain authoritative in structured experiment results, not vector search.
4. Decompose queries by method, result, limitation and conflicting finding. Filter by source type, paper, section or date when appropriate. Retrieve dense and sparse candidates, combine with reciprocal rank fusion, deduplicate, rerank with a local cross-encoder and expand parent context. Preserve diverse sources; avoid allowing one paper to dominate.
5. Return evidence bundles containing exact source locators, passages and relevance scores, not merely generated summaries. Judge evidence sufficiency separately from similarity. Retry at most configured times, then return `insufficient_evidence`.
6. Validate retrieval against manually labeled questions and relevant passages; measure Recall@k, ranking quality, source diversity and citation traceability. Tune chunk size/model/top-k using results rather than assumptions.

Required normalized records (implement as Pydantic models):

```text
PaperRecord: paper_id, title, authors, year, doi?, publication_type,
             venue?, versions, source_urls, access_status, retraction_status
SourceArtifact: source_id, paper_id?, source_type, path, sha256, license?,
                acquired_at, origin_url?, full_text_status
ChunkRecord: chunk_id, source_id, source_hash, section, page_index?, page_label?,
             text, span_offsets, parent_id?, extraction_flags, index_version
EvidenceRecord: evidence_id, chunk_id, source_id, source_hash, exact_span,
                locator, relation(supports/contradicts/context), uncertainty
ClaimRecord: claim_id, atomic_text, claim_type(literature/original/inference),
             evidence_ids, result_ids, citation_keys, status, reviewer_notes
ExperimentResult: result_id, experiment_id, dataset_hashes, script_hash,
                  parameters, metric, value, units, uncertainty?, assumptions,
                  run_timestamp, environment, artifact_ids
ReviewIssue: issue_id, severity, category, section_id, claim_ids,
             description, recommended_action, status
```

Evidence must point to actual extracted or manually inspected spans. Never generate a supposed verbatim quotation. Numerical claims must reference a computed result and units; comparisons require compatible conditions. Inferences must be labeled as such. Store supporting AND conflicting evidence. Keep bibliographic identity verification separate from semantic support verification.
