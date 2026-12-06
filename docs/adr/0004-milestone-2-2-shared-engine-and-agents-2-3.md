# 0004: Milestone 2.2 Shared Intelligence Engine, Agent 2 & Agent 3 Architecture

- **Status:** Accepted
- **Date:** 2026-12-07
- **Canonical Spec Alignment:** `INDUSTRIA_INTELLIGENCE_PROJECT_INSTRUCTIONS.md` v1.1 (Sections 2, 3, 4, 5D, 5E, 6, 7, 9), ADR 0001, ADR 0002, ADR 0003

## Context
With Agent 1 (Import Intelligence, live UN Comtrade Data API) and PostgreSQL workspace persistence verified, Milestone 2.2 introduces:
- **Agent 2 — Advanced Recycling Intelligence**
- **Agent 3 — Manufacturing Opportunity Intelligence**
- **Shared Intelligence Engine** linking Chinese import exposure (`Agent 1`) -> recycling feedstock & material recovery (`Agent 2`) -> domestic manufacturing & export opportunities (`Agent 3`).

Per v1.1 Section 9 and ADR 0002, implementation priority follows the flagship anchor corridor first:
1. Li-ion / LFP battery black-mass recycling (`HS 85076000`).
2. Connected cathode precursor & battery-material manufacturing (`HS 28369100`, `HS 28252000`).
3. Secondary expansion: Solar PV module recovery (`HS 85414300`, `HS 70071900`) and domestic glass/cell substitution.
4. Subsequent expansion: E-waste & PCB recycling.

## Decision
1. **Extend Canonical Entities & Schema (`0004`) Without Duplicating Models:**
   - Reuse `canonical_entities`, `entity_aliases`, `source_records`, `evidence_findings`, `process_routes`, `opportunities`, `opportunity_scores`, `financial_scenarios`, `agent_runs`, and `audit_events`.
   - Add additive metadata fields on `process_routes` (agent/run linkage, route category, reagents, machinery, emissions/effluent notes, unit economics basis) and introduce `material_market_links` to persist typed, evidence-linked relationships (`from_entity_id -> to_entity_id`) across Agents 1, 2, and 3.
2. **Enforce TRL Scale & Fact/Estimate Separation:**
   - Tag every recycling route and stage explicitly (`laboratory`, `pilot`, `demonstration`, `commercial`), preserve conflicting yields side-by-side, record measurement boundaries and recovery definitions, and emit blocking risk flags in `scoring.py` when TRL 1–3 claims lack pilot validation.
3. **Circular Feedstock Prioritisation in Agent 3:**
   - Score all manufacturing candidates through the single canonical 9-dimension `evaluate_opportunity_score` model (`scoring.py`), surfacing circular linkage to Agent 2 recovered outputs alongside Indian incumbents, Chinese cost drivers, and India policy levers (PLI, BCD/ADD/CVD, BIS QCOs, CPCB/EPR).
4. **Cost & Model Efficiency:**
   - Run all mass-balance, dependency, and scoring logic deterministically in Python using `MockModelProvider` by default, keeping optional Gemini API calls behind `ModelProvider` and budget guards.

## Alternatives Considered
- **Separate Agent 2 / Agent 3 databases or custom scoring weights per agent:** Rejected because canonical governance forbids competing schemas or independent scoring formulas.
- **Building all verticals simultaneously before validating the flagship corridor:** Rejected per v1.1 Section 9 and ADR 0002 vertical-slice discipline.

## Consequences
- Every UI view (`/imports`, `/journey`, `/opportunities`, `/observatory`, `/canvas`) traces claims seamlessly back to `source_records`, `evidence_findings`, and `material_market_links`.
- Missing CAPEX, OPEX, yield, purity, water, or energy parameters remain explicitly `unknown` (`None`) until primary sources or EPC quotes are ingested.
