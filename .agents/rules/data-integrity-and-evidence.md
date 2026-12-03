---
trigger: always_on
---
# Data Integrity, Research Evidence, and Source Validation

- **Evidence before opinion**: Every trade figure, market estimate, technology performance claim, and location must link to a canonical source record (`source_url`, `publisher`, `publication_date`, `retrieved_at`, `evidence_excerpt_or_location`).
- **Distinguish dates**: Record `event_date`, `publication_date`, and `retrieved_at` separately. Never imply real-time monitoring when data is refreshed monthly or manually.
- **Facts vs. estimates**: Label every claim with its `claim_type` (`official_statistic`, `company_claim`, `research_result`, `estimate`, `assumption`, `forecast`, `analyst_judgement`). Never mutate verified historical facts; store scenario assumptions separately.
- **No fabricated economics**: Never invent CAPEX, OPEX, yield, purity, selling price, margin, payback, or IRR. Display missing metrics as `unknown` and list required measurements. Label all Phase 0–1 demo data visibly as illustrative.
- **Conflict & deduplication**: Preserve conflicting claims rather than silently picking one. Deduplicate via canonical entity/alias IDs (HS code, DOI, patent ID, CIN/LEI, canonical URL).
- **Evidence-gated scoring**: Score opportunities using versioned models, keeping `confidence_score` separate from attractiveness. Lock to `insufficient_evidence` when >= 2 core or >= 3 total dimensions lack sourced data, and flag hard risks (negative benchmark margin, lab-only TRL).
- **Domain & ingestion controls**: For trade data, track HS revision, China vs. total imports, units/currency, BCD/ADD/CVD, QCOs, and EPR/PLI rules. For technology evidence, separate lab, pilot, demo, and commercial TRL with mass-balance and boundary conditions. Respect `robots.txt` and licensing; store hashes and bounded excerpts rather than redistributing copyrighted PDFs. Flag `stale_data` per cadence SLA (daily >48h, weekly >10d, monthly >45d).
