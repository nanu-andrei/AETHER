# AETHER v4.1 reference / chapter 08

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 8. Manuscript, verification and export

Write in this order (render in venue-required order): Related Work → Methodology → Experimental Setup → Results → Discussion → Limitations → Introduction → Conclusion → Abstract → Title/Keywords. Maintain one consistency record for definitions, abbreviations, units, experimental conditions, approved contributions, datasets and results. Write sections against evidence IDs; resolve actual citation keys deterministically from the verified paper registry. Generate figures from approved scripts and recorded metrics. Use original research results rather than another paper's numbers for our results section.

Review in separate contexts for science, methodology, statistics, citations, language and formatting. A second Gemini invocation is not independent scientific proof. Hard gates override any review score: unresolved fabricated/incorrect references, missing supporting evidence for substantive claims, unsupported numerical values, contradictory reported conditions, unresolved critical issues or missing human approval. Recheck all affected claims after every edit. Report limitations instead of forcing successful conclusions. Check venue-specific AI disclosure and authorship requirements before export.

Final deliverables:

```text
output/
├── manuscript.md
├── paper.tex
├── paper.pdf                 # if local compiler available and successful
├── references.bib
├── figures/
├── tables/
├── reports/                  # literature, contribution, experiment, review,
│                             # citation and validation reports
└── reproducibility/          # source/evidence/experiment manifests, config,
                              # hashes, software versions, execution history
```

Do not redistribute downloaded full text in an export without permission. Compile LaTeX with shell escape disabled, trusted templates, escaped user/model text and restricted file access; avoid raw agent-generated LaTeX commands. If the compiler is unavailable, retain the sources and clearly report that no PDF was built.
