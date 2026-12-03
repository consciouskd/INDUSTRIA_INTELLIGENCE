---
name: evidence-research-validation
description: >-
  Validates structured research findings against the canonical evidence schema,
  checks provenance and dates, deduplicates entities, and flags contradictions or
  stale sources. Use when building the central validation engine or agent pipelines.
---

# Evidence and Research Validation

Use this skill when implementing finding ingestion, schema validation, deduplication, contradiction detection, or human-review queues.

## Workflow
1. **Validate Standard Finding Schema**:
   - Enforce required fields: `finding_id`, `agent_id`, `run_id`, `title`, `summary`, `category`, `geography`, `entities`, `claim_type`, `source_url`, `source_title`, `publisher`, `publication_date`, `retrieved_at`, `evidence_excerpt_or_location`, `confidence_score`, `limitations`, `conflicts`, `next_validation_step`, `status`.
2. **Verify Date & Claim Hygiene**:
   - Ensure `event_date`, `publication_date`, and `retrieved_at` are distinct.
   - Verify `claim_type` is one of `official_statistic`, `company_claim`, `research_result`, `estimate`, `assumption`, `forecast`, `analyst_judgement`.
3. **Resolve Aliases, Deduplicate & Check Freshness**:
   - Map synonyms, chemical names, HS revisions, CIN/LEI, DOIs, and patent IDs via canonical entity alias tables before deduplicating.
   - Compare against existing records to detect material changes without overwriting verified historical facts.
   - Flag records `stale_data` when age exceeds cadence SLAs (daily > 48h, weekly > 10d, monthly > 45d, annual > 14m), and store URL + content hash + bounded excerpt rather than redistributing paywalled full texts.
4. **Flag Conflicts & Route to Review**:
   - Preserve conflicting claims side-by-side with their respective sources.
   - Route material changes, stale sources, low-confidence findings, and investment-sensitive conclusions to the human-review queue and emit an immutable audit event.

## Validation Checks
- Run schema and deduplication tests with duplicate URLs, conflicting numerical claims, and missing provenance fields to confirm rejection/flagging.
