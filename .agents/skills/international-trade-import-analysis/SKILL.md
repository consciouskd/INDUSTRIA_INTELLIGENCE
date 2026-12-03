---
name: international-trade-import-analysis
description: >-
  Analyzes Indian import flows, China dependency concentration, HS code mappings,
  and trade-data provenance (DGCI&S, UN Comtrade). Use when building or testing
  import-substitution pipelines, HS concordance tables, or Import Flow Explorer data.
---

# International Trade and Import Analysis

Use this skill when implementing trade ingestion, import dependency metrics, or Sankey flow data for India's industrial ecosystem.

## Workflow
1. **Verify Source & Identifiers**:
   - Prioritize official sources (DGCI&S, Ministry of Commerce, UN Comtrade).
   - Record HS code (4/6/8-digit) alongside the HS revision/version (e.g., HS 2022) and reporting period.
2. **Separate Origin & Metrics**:
   - Always distinguish **imports from China** from **total Indian imports** to compute concentration share accurately.
   - Store **value** (original currency + conversion method) separately from **quantity** (explicit physical unit).
3. **Capture Trade Remedies & Revisions**:
   - Never compare across different HS revisions without a documented concordance table.
   - Record mirror-data discrepancies, provisional/revised flags, and India policy levers (BCD, ADD, CVD, FTA rules of origin, BIS QCOs) affecting import substitution.
4. **Shape for Import Flow Explorer**:
   - Structure output along the drill-down path: `Country -> HS Chapter/Heading -> Product -> Industrial Application -> Indian Buyer Sector`.
   - Attach `source_url`, `publisher`, `publication_date`, and `retrieved_at` to every flow node/edge.

## Validation Checks
- Confirm every trade observation has non-null `hs_code`, `hs_version`, `period`, `value`, `unit`, and `source_id`.
- Verify concentration percentages sum and bound within `[0, 100]`.
