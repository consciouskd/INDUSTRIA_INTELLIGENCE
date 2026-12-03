---
name: interactive-frontend-dataviz
description: >-
  Builds interactive industrial intelligence views (Command Centre, Atlas, Import
  Flow Sankey, Material Journey Studio, Opportunity Explorer, Feasibility Lab,
  Technology Radar, Agent Observatory) with Next.js, Tailwind, ECharts, React Flow,
  and MapLibre. Use when implementing frontend pages or data visualisations.
---

# Interactive Frontend and Data Visualisation

Use this skill when building UI components, interactive charts, maps, or process flows in the Next.js + TypeScript frontend.

## Workflow
1. **Follow Aesthetic & Semantic Tokens**:
   - Use a light-first industrial-editorial layout with generous whitespace and Tailwind design tokens.
   - Apply semantic colour tokens consistently (import exposure, validated evidence, emerging technology, environmental impact, financial risk, freshness) paired with text labels or icons—never colour alone.
2. **Choose the Right Visualisation Library**:
   - **Apache ECharts**: Import Flow Sankey, time series, and Feasibility Lab sensitivity/tornado charts.
   - **React Flow**: Material Journey Studio process routes and Agent Observatory workflow graphs.
   - **MapLibre**: India Industrial Atlas (plot only source-grounded locations; never invent coordinates).
   - **Motion**: Restrained, meaningful state transitions respecting `prefers-reduced-motion`.
3. **Wire Real Interactive Behaviour**:
   - Connect every chart/control to application state (hover, click drill-down, filtering, side-by-side comparison, context breadcrumbs).
   - Provide explanatory tooltips (definitions + units), chart export, and clear `loading`, `empty`, `error`, `stale_data`, and `no_evidence` states.

## Validation Checks
- Verify keyboard navigation, ARIA labels, contrast, and reduced-motion behavior.
- Confirm Phase 0–1 demo/sample data carries a visible illustrative badge and cannot be mistaken for live verified data.
