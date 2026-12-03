---
name: advanced-recycling-tech-assessment
description: >-
  Evaluates waste-to-resource and circular-economy technologies, process routes,
  mass balances, purity, TRL maturity, and environmental impacts. Use when modelling
  recycling processes, Material Journey Studio routes, or technology comparisons.
---

# Advanced Recycling Technology Assessment

Use this skill when assessing recycling pathways, comparing separation/refining routes, or structuring Material Journey Studio data.

## Workflow
1. **Map the Material Journey**:
   - Model stages explicitly: `Waste source -> Collection -> Sorting -> Dismantling/Preprocessing -> Extraction/Separation -> Refining -> Recovered product -> End market`.
2. **Enforce TRL & Scale Separation**:
   - Tag every performance claim with scale: `laboratory`, `pilot`, `demonstration`, or `commercial`.
   - Never present laboratory yields as industrial performance.
3. **Normalize Process & Mass-Balance Boundaries**:
   - Record feedstock composition, test conditions, measurement boundary, and recovery definition before comparing two routes.
   - Capture recovered-product purity and downstream qualification requirements (e.g., battery-grade vs. technical-grade).
4. **Capture Environmental & Resource Footprints**:
   - Record energy, water, reagent consumption, emissions, effluent, and secondary residue generation where sourced; mark unmeasured items `unknown`.

## Validation Checks
- Confirm no route comparison mixes incompatible feedstock bases or recovery definitions without a documented warning.
- Verify scenario parameter overrides in Material Journey Studio do not mutate verified source records.
