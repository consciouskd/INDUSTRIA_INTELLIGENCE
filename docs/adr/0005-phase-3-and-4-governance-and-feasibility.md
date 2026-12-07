# 0005: Phase 3 Governance Workflows & Phase 4 Feasibility Lab Engine

- **Status:** Proposed
- **Date:** 2026-12-07
- **Canonical Spec Alignment:** `INDUSTRIA_INTELLIGENCE_PROJECT_INSTRUCTIONS.md` v1.1 (Sections 4, 5E, 5F, 7, 8, 9), `ADR 0001`–`0004`

## Context
With Phase 2 (Agents 1, 2, and 3 connected over the Li-ion/LFP Material-to-Market graph) complete, the platform requires:
1. Phase 3 workflows for reviewing evidence findings, detecting duplicate entities/opportunities, auditing opportunity approvals, and simulating 9-dimension score weights without mutating baseline facts.
2. Phase 4 deterministic financial modelling (`Feasibility Lab`) operating in constant-price INR with USD/INR FX sensitivity, multi-year DCF (NPV/IRR/payback), working capital/GST/state tariff parameters, and tornado sensitivity while strictly separating `sourced_benchmark`, `user_input`, and `deterministic_output`.

## Decision
1. **Non-Destructive Deduplication & Audited Reviews (Phase 3):**
   - Persist evidence status changes (`validated`, `needs_validation`, `rejected`, `superseded`) and opportunity approval decisions in PostgreSQL with mandatory `AuditEventORM` trails.
   - Surface duplicate/overlapping candidates and findings via deterministic canonical-alias, HS-code, and URL/hash matching rather than silently deleting sourced records.
   - Enforce human-approval blocking rules whenever `insufficient_evidence` or hard risk flags remain active unless an audited explicit override rationale is provided.
2. **Deterministic Python Financial Engine (`feasibility.py`) + Migration `0005` (Phase 4):**
   - Extend `financial_scenarios` cleanly via Alembic revision `0005` (`owner_id`, extended user inputs, cash-flow schedule, and sensitivity JSON snapshots) while maintaining full backward compatibility with existing `FinancialScenarioSchema` consumers.
   - Return explicit `insufficient_data` with `required_measurements` whenever core user or benchmark inputs are missing—never fabricate default CAPEX, OPEX, or prices.
   - Connect Agents 1, 2, and 3 into Feasibility Lab as read-only contextual anchors (e.g., Agent 2 recovery yield, Agent 1 HS exposure, Agent 3 purity/polishing caveats).

## Alternatives Considered
- Running financial projections via LLM prompts or ad-hoc client-side JS formulas: rejected due to calculation nondeterminism, auditability requirements, and Specification v1.1 Section 5F.

## Consequences
- Every financial chart and scenario saved in `/feasibility` is 100% reproducible, unit-tested against analytical formulas, and isolated from verified Agent 1–3 evidence records.
