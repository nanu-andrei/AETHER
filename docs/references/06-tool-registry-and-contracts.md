# AETHER v4.1 reference / chapter 06

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 6. Tool registry and contracts

Implement the stage-table functions as small reusable modules, not necessarily one LLM tool per helper. Expose only the actions that require model choice. Common infrastructure: `save_checkpoint`, `load_checkpoint`, `get_pipeline_status`, `validate_output`, `record_error`, `register_artifact`, `request_human_review`. Retrieval also exposes `semantic_search` and `keyword_search` for diagnostics. Every tool declares its input/output Pydantic schemas, permissions, timeout, side effects, retry classification and error codes. No generic unrestricted shell, URL fetch, filesystem write or Python execution tool.

Suggested public contracts:

```python
search_papers(query, provider, filters, limit) -> list[PaperRecord]
resolve_paper(identifier) -> PaperRecord
acquire_paper(paper_id) -> SourceArtifact
parse_document(source_id) -> ParsedDocument
hybrid_search(query, collection, filters, top_k) -> EvidenceBundle
get_source_page(source_id, page_index) -> SourcePage
run_approved_analysis(analysis_id, dataset_ids, parameters) -> ExperimentResult
write_section(section_id, content, claim_ids) -> SectionDraft
verify_claim(claim_id) -> VerificationResult
request_human_review(artifact_ids, reason) -> ApprovalRequest
```

Provider adapters must implement pagination, rate limiting, timeout, caching and normalized metadata. Log search queries, date, filters, result IDs, acquisition URLs and inclusion/exclusion decisions. A search provider outage should degrade to other providers rather than invent results. Known retraction checks are best-effort and should report unknown status. Preserve preprint/published-version distinctions. Never treat metadata or an abstract as proof of a full-text claim.
