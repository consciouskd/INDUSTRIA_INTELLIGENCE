---
name: manufacturing-feasibility-modeling
description: >-
  Builds deterministic unit-economics, CAPEX/OPEX, working capital, break-even,
  and sensitivity/tornado models for Indian manufacturing and recycling opportunities.
  Use when implementing Feasibility Lab calculations or financial schemas.
---

# Manufacturing Feasibility and Financial Modelling

Use this skill when implementing financial calculation engines, Feasibility Lab scenario models, or unit-economics schemas.

## Workflow
1. **Separate Data Provenance Layers**:
   - Strictly separate `sourced_benchmark`, `user_input`, and `deterministic_output` in both Pydantic schemas and UI payloads.
2. **Prohibit Fabricated Economics**:
   - Never invent CAPEX, OPEX, recovery yield, purity, commodity price, selling price, margin, payback, or IRR.
   - Represent missing inputs as explicit `unknown` / `None` and surface a list of required measurements.
3. **Implement Standardised Deterministic Calculations**:
   - Model in constant-price INR (base fiscal year) with an explicit USD/INR FX sensitivity toggle, Year 1/2/3 ramp-up, Year-3 steady-state unit economics, and 10-year project DCF (IRR/NPV/payback).
   - Include Indian operating parameters: working-capital days, GST lag where material, state industrial power tariffs (INR/kWh vs. RE open-access), land/lease benchmarks (GIDC/MIDC/SIPCOT), and corporate tax/depreciation.
   - Run sensitivity / tornado analysis across capacity, utilization, feedstock price, yield, purity, energy, reagent, logistics, FX, and selling price in Python (never via LLM arithmetic).
4. **Persist Named Scenarios**:
   - Allow saving named scenarios with explicit assumption diffs while keeping base evidence immutable.

## Validation Checks
- Write unit tests with known analytical examples (e.g., zero-margin break-even, sensitivity monotonicity) before integrating with the UI.
- Verify missing required inputs produce an explicit `insufficient_data` / `unknown` state instead of silent zeros.
