# AETHER v4.1 reference / chapter 11

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 11. Acceptance tests / definition of done

| Test | Required result |
|---|---|
| Selected paper discovery | Correct identity or explicit unresolved/access status; no silent substitution |
| Source provenance | All indexed passages traceable to file hash and locator |
| Retrieval | Initial Recall@10 target ≥ 85% on manually labeled benchmark; report actual result |
| References | Verified bibliographic identity for every exported reference; DOI checked where present |
| Claim support | Every substantive claim has inspectable support or is qualified/removed; no unresolved critical issues |
| Experimental accuracy | Every reported metric matches deterministic stored output; results reproducible |
| Recovery | Interrupt during acquisition/indexing/writing, resume without duplicate committed work |
| Quota and outages | Simulated 429/503/daily exhaustion produce bounded retries or a resumable pause |
| Invalidation | Changing a PDF, dataset, config or approved draft invalidates affected results/approvals |
| Security | Reject traversal, malicious redirects, unsafe tools, prompt injection and cross-project retrieval |
| Export | References resolve; valid LaTeX/PDF when compiler installed; missing dependencies reported |
| Human approval | No publication-ready export without approval tied to current artifact hashes |

Use the Wi-Fi CSI project as the first real benchmark: original router observations, recordings, detection algorithms, baseline calibration and occupied-room logs. Treat stationary-occupancy failures as limitations; do not claim reliable presence detection, truly monostatic operation or novelty unless the available evidence establishes them. Keep the implementation domain-neutral; no CSI-specific assumptions in generic agents.

**Deliver the working repository, all 20 actual `SKILL.md` files, the working premium UI, tests, locked dependencies, setup instructions, example project, and a verified sample run.** Document any unsupported provider features, unresolved issues and actual benchmark results. The architectural choices and thresholds above are initial defaults; validate them in implementation rather than claiming guaranteed scientific correctness.

---

# Part II — Detailed engineering contract
