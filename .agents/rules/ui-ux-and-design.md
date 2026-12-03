---
trigger: always_on
---
# Interactive UI/UX and Design Consistency

- **Industrial-editorial aesthetic**: Build a light-first interface with generous whitespace, clear typographic hierarchy, and restrained semantic colour. Support dark mode only as a future optional enhancement.
- **Semantic colour, never colour alone**: Assign consistent meanings for import exposure, validated evidence, emerging technology, environmental impact, financial risk, and data freshness. Always pair colour with labels, icons, or patterns.
- **Interactive exploration over static KPIs**: Every chart, map, and flow must support meaningful click, hover, filter, drill-down, or comparison behaviour connected to real application state. Avoid walls of cards, excessive gradients, decorative gauges, and ornamental 3D.
- **Required UI states**: Every data-driven view must implement explicit loading, empty, error, `stale_data`, and `no_evidence` / `insufficient_evidence` states. Tooltips must explain terms and units rather than repeating labels.
- **Core library discipline**: Use Tailwind CSS for design tokens, Motion for restrained transitions, Apache ECharts for Sankey/time-series/sensitivity charts, React Flow for process and agent graphs, and MapLibre for grounded industrial cluster maps.
- **Accessibility & context**: Preserve navigation context so users can return to prior exploration views. Ensure keyboard navigation, readable contrast, ARIA labels, exportable charts, and `prefers-reduced-motion` support.
