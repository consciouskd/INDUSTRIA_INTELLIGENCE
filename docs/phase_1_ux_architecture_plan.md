# INDUSTRIA INTELLIGENCE — Phase 1 UX Architecture & Product Experience Plan

**Status:** Planning Deliverable (Architecture & UX Design Only — No Code/Schema Changes)  
**Date:** 2026-12-11  
**Approved Product Direction:** **Option C — Simple trade intelligence at the front, sophisticated industrial intelligence underneath**  
**Canonical Alignment:** `INDUSTRIA_INTELLIGENCE_PROJECT_INSTRUCTIONS.md` (v1.1), `AGENTS.md`, ADRs `0001`–`0005`

---

## 1. Executive Assessment of the Current Experience

### What Already Works Well
INDUSTRIA INTELLIGENCE already has a remarkably strong analytical and data-integrity foundation:
- **Evidence-grounded governance:** Every finding carries provenance (`source_url`, `publisher`, `publication_date`, `retrieved_at`), `claim_type` separation, and explicit `insufficient_evidence` gates (`backend/app/services/scoring.py`) that prevent unverified ideas from appearing investment-ready.
- **Real trade & minerals data:** Live UN Comtrade 29-corridor analytics (`/api/v1/trade/analytics`), HS 2012/2017 ↔ HS 2022 concordance (`/api/v1/trade/concordance/{code}`), USGS Critical Minerals matrix (`/api/v1/minerals/matrix`), and IBM Indian Mineral Intelligence (`/api/v1/minerals/india-status`) are wired end-to-end.
- **Deterministic financial & process modelling:** Feasibility Lab (`/feasibility`) enforces 3-layer separation (`sourced_benchmark`, `user_input`, `deterministic_output`) in constant FY26 INR with 10-year DCF and tornado sensitivity. Material Journey (`/journey`) connects Agent 1 (Imports) → Agent 2 (Recycling) → Agent 3 (Manufacturing) over a persistent PostgreSQL entity graph.
- **Light-first industrial-editorial tokens:** `frontend/src/app/globals.css` establishes a clean `#f8f7f4` canvas, `#ffffff` surfaces, semantic colour tokens, and `prefers-reduced-motion` support.

### Why First-Time Visitors Struggle Today
Live browser inspection (`http://localhost:3000`) and source-code review show that the current UI exposes internal engineering, audit, and agent-orchestration scaffolding directly on the front door:
1. **Ops-console homepage (`/`):** Instead of helping a visitor discover what India imports and what can be manufactured or recovered, `/` leads with `Signal triage, import exposure, and review gates`, `536 findings awaiting validation`, `Evidence-Gated Ideas`, `Conflicting Claims`, and `[DEMO]` / `[ILLUSTRATIVE FIXTURE]` prefixes.
2. **Flat, overloaded navigation (`AppShell.tsx`):** All 7 routes (`Command Centre`, `Import Flows`, `Material Journey`, `Opportunities`, `Feasibility Lab`, `Observatory`, `Research Canvas`) sit in one horizontal row with no mobile menu. At `663×1003`, `Opportunities` clips and 3 routes overflow offscreen.
3. **Jargon & raw backend identifiers:** Snake_case enums (`insufficient_evidence`, `lab_only_trl_without_pilot`, `needs_validation`, `stale_data`, `full_partner_disaggregation`), internal IDs (`find-imp-live-85079090-cy2022`), and literal markdown backticks leak into cards, tables, and tooltips.
4. **Monolithic, slow pages:** `/observatory` stacks 8–9 heavy audit/registry/mineral sections in a 1,546-line page (~15–20s initial load). `/journey` (716 lines) and `/canvas` (611 lines) take >8–10s on initial load.
5. **Blank-slate friction in Feasibility Lab (`/feasibility`):** Starting with blank `unknown` inputs and zero initial charts makes the page look empty until a user discovers `Load Illustrative Planning Case` + `Calculate Deterministic Model`.
6. **Split user journeys:** Manufacturing and recycling opportunities are mixed together inside `/opportunities` and buried inside `/journey` below a dense 14-node dark React Flow graph.

---

## 2. Existing Navigation & Information Architecture

### Current Structure (`frontend/src/components/AppShell.tsx`)
- **Brand:** `India 2035 Ecosystem / INDUSTRIA INTELLIGENCE` → `/`
- **Primary Nav (7 flat links):**
  1. `Command Centre` (`/`)
  2. `Import Flows` (`/imports`)
  3. `Material Journey` (`/journey`)
  4. `Opportunities` (`/opportunities`, plus `/opportunities/[id]`)
  5. `Feasibility Lab` (`/feasibility`)
  6. `Observatory` (`/observatory`)
  7. `Research Canvas` (`/canvas`)
- **Right Utility Slot:** Single provenance pill (`Illustrative Benchmarks` on most routes; `Live Verified Data` on `/journey`).

### Structural Critique
- **System-centric, not user-centric:** The IA mirrors internal architecture (Command Centre, Observatory, Material Journey, Research Canvas) rather than the user's business questions (*What does India import? What can we make? What can we recycle? Does it pencil out?*).
- **No progressive disclosure:** First-time visitors land on the same density of controls (`Run Import Intelligence Agent`, `Sync Agents 1 -> 2 -> 3`, 48-page findings table) as internal analysts.
- **No responsive fallback:** `AppShell.tsx` uses `flex-wrap` on the outer header but `lg:flex-nowrap` on `<nav>` without a mobile drawer/menu, causing horizontal clipping on tablet/narrow panes.

---

## 3. Route-by-Route UX Assessment

> **Observation Basis Note:** All 7 routes were tested live against `http://localhost:3000` (with backend at `http://localhost:8000` reporting `Online`, `Spec v1.1`, `Illustrative Phase 0 Mode`, `mock` AI provider). Deeper structural details (line counts, component props, and API bindings) were verified via source-code inspection.

### 3.1 `/` — Command Centre (`frontend/src/app/page.tsx`, 359 lines)
- **Live Observations:** Loaded cleanly (HTTP 200). Displays 4 KPI cards (`Tracked Opportunities: 8`, `Evidence-Gated Ideas: 6`, `Conflicting Claims: 4`, `Stale Sources (SLA): 1` / `536 findings awaiting validation`), an 8-item `Priority Human-Review Queue`, 2 `Import Exposure Anchor (HS 8507.60)` cards (CY2024 China `$2,553.2M` / `91.3%` vs All Partners `$2,795.9M`), 8 opportunity cards, and `Modular Monolith Runtime Check`.
- **Key Friction:** Feels like an internal QA/triage dashboard. No search bar, no category explorer, no product discovery table, and heavy prominence of `[DEMO]` / `[ILLUSTRATIVE FIXTURE]` tags and `536 findings awaiting validation`.

### 3.2 `/imports` — Import Flows (`frontend/src/app/imports/page.tsx`, 874 lines)
- **Live Observations:** Loaded cleanly (HTTP 200). Features a 5-layer ECharts Sankey (`Origin Country -> HS Chapter -> Product (HS) -> Industrial Application -> Indian Buyer Sector`), `Underlying Trade Observations (10)`, `Strategic Corridor Analytics (29 HS Corridors)`, and `HS 2012 / 2017 <-> HS 2022 Concordance Lookup`.
- **Key Friction:**
  - Defaults `Reporting Period` to `FY26-H1`, which triggers an amber `Illustrative Fallback Snapshot` banner even though live UN Comtrade CY2024 data is already loaded in the 29-corridor table below.
  - Sankey node labels truncate (`Lithium-...`, `Indian EV OEMs ...`).
  - Corridor table mixes `$31,096` and `$42.2M` formatting and exposes raw strings (`full_partner_disaggregation`, `lower_bound_china_vs_row`, `insufficient_data`).
  - Agent execution buttons (`Run Import Intelligence Agent`, `Fetch Live UN Comtrade`) sit at the top alongside visitor filters.

### 3.3 `/journey` — Material Journey (`frontend/src/app/journey/page.tsx`, 716 lines)
- **Live Observations:** Slow initial load (>8s). Header badge flips to `Live Verified Data`. Renders a 14-node React Flow graph + provenance side panel, Agent 2 recycling route comparison chart (Direct LFP TRL 5, Hydromet TRL 8, Pyromet + Slag TRL 9), 8-stage stepper, 3 scenario sliders, and 4 Agent 3 manufacturing cards.
- **Key Friction:** Very high vertical and cognitive density; dark React Flow canvas with small node text; raw metric keys (`total_import_usd_million`, `china_share_pct`) in inspector; combines three distinct jobs (graph exploration, recycling process comparison, manufacturing evaluation) onto one long page.

### 3.4 `/opportunities` & `/opportunities/[id]` (`402` & `831` lines)
- **Live Observations:** Loaded cleanly (HTTP 200), showing 8 opportunities with keyword/HS search, Sector, TRL Scale, and Evidence Gate filters, plus up-to-3 Compare Mode.
- **Key Friction:** Card 3's longer corridor subtitle wraps the `Compare` button to a second line, breaking grid alignment. Descriptions show literal markdown backticks (`` `insufficient_evidence` ``), raw snake_case flags (`lab_only_trl_without_pilot`), and duplicated promotion prefixes (`Promoted candidate from find-imp-live-85079090-cy2022: Candidate generated from finding ...`).

### 3.5 `/feasibility` — Feasibility Lab (`frontend/src/app/feasibility/page.tsx`, 1,093 lines)
- **Live Observations:** Loaded cleanly (HTTP 200). Shows opportunity selector, `Sourced Benchmarks Snapshot`, scrollable 11-item `Traceable Signals from Agents 1, 2 & 3`, 4-column input form (16 numeric fields defaulting to `unknown`), and `Saved Scenarios (1)`.
- **Key Friction:** No chart or output summary is visible on initial load until the user clicks `Load Illustrative Planning Case` and `Calculate Deterministic Model`. Unquoted snake_case field keys (`capex_inr_crore`, `zld_effluent_cost_inr_per_tonne`) and unexplained acronyms (`GST ITC Lag Days`, `WACC`, `TPA`) intimidate non-financial visitors.

### 3.6 `/observatory` — Observatory (`frontend/src/app/observatory/page.tsx`, 1,546 lines)
- **Live Observations:** Very slow initial load (~15–20s). Stacks 8 major sections: Agent Runs (286), Structured Findings (573), Duplicate Audit (17 clusters), Canonical Sources (44), External Source Governance Registry (18), Official Policy Registry (6), USGS Critical Minerals Matrix (14), and IBM Indian Mineral Intelligence (0 rows).
- **Key Friction:** Extreme page length and latency; empty `(0)` IBM table; raw backend statuses (`stale_data`, `needs_validation`, `auto_merged_count = 0`) everywhere.

### 3.7 `/canvas` — Research Canvas (`frontend/src/app/canvas/page.tsx`, 611 lines)
- **Live Observations:** Slow initial load (>10s). Shows `Ask against the evidence database` input, 4 preset prompts, Q&A history (including a leftover `battery` test query), `Pinned Evidence (0)`, and `Research Notes (0)`.
- **Key Friction:** Slow load; inline technical tags (`[official_statistic]`, `find-imp-live-...`, monospace `insufficient_evidence`) clutter answers.

---

## 4. Proposed Navigation Structure

### Evaluation of the Prompt's Proposed Structure
The prompt proposes:
- **Primary:** `Explore Imports`, `Manufacturing`, `Recycling`, `Feasibility`
- **Advanced Intelligence:** `Material Journey`, `Research Canvas`, `Evidence Observatory`, `Critical Minerals`, `Agent Intelligence`

**Assessment:** This 2-tier split directly solves the horizontal nav overflow and aligns the front door with the four core user questions. However, three refinements make it cleaner and eliminate dead ends:
1. **Explicit Home / Overview anchor:** Keep the brand mark (`INDUSTRIA INTELLIGENCE`) as the home link (and optionally a compact `Home` icon/pill on mobile) so users can always return to the discovery homepage (`/`).
2. **Preserve `/opportunities/[id]` as the shared deep-dive:** Both `Manufacturing` (`/manufacturing`) and `Recycling` (`/recycling`) should link into `/opportunities/[id]` for full evidence, 9-dimension scoring, and human approval, while keeping `/opportunities` accessible as a unified cross-sector index/compare route (linked from search and Compare Mode).
3. **Unify `Advanced Intelligence` in a clean dropdown/popover:** Instead of 9 top-level links, place an `Advanced Intelligence ▾` menu in the header containing:
   - `Material Journey` (`/journey`) — End-to-end value chain & process route studio
   - `Critical Minerals` (`/minerals` or `/observatory?tab=minerals`) — USGS & IBM mineral supply intelligence
   - `Research Canvas` (`/canvas`) — Evidence-grounded Q&A, pinning & notes
   - `Evidence Observatory` (`/observatory?tab=evidence`) — Findings review, duplicates, sources & policy
   - `Agent Intelligence` (`/observatory?tab=agents`) — Agent runs, pipeline triggers & system health

### Recommended Navigation Map
```
Header Bar (Single row on desktop, collapsible drawer on <1024px)
├── Brand: INDUSTRIA INTELLIGENCE  ──▶  / (Discovery Homepage)
├── Primary Navigation (4 User Pillars)
│   ├── Explore Imports     ──▶  /imports
│   ├── Manufacturing       ──▶  /manufacturing (or /opportunities?focus=manufacturing)
│   ├── Recycling           ──▶  /recycling (or /opportunities?focus=recycling)
│   └── Feasibility         ──▶  /feasibility
├── Secondary Menu: Advanced Intelligence ▾
│   ├── Material Journey    ──▶  /journey
│   ├── Critical Minerals   ──▶  /observatory?tab=minerals (or dedicated /minerals)
│   ├── Research Canvas     ──▶  /canvas
│   ├── Evidence Observatory──▶  /observatory?tab=evidence
│   └── Agent Intelligence  ──▶  /observatory?tab=agents
└── Trust & Freshness Pill (Clickable summary popover)
    └── "Official Trade Data · Updated [date]" / "Includes Illustrative Models"
```
*(Note: `India Industrial Atlas` using MapLibre is specified in `INDUSTRIA_INTELLIGENCE_PROJECT_INSTRUCTIONS.md` Section 5B and `.agents/skills/interactive-frontend-dataviz/SKILL.md` as a future grounded-location map; it should slot into `Advanced Intelligence` once facility/cluster coordinates are ingested.)*

---

## 5. Proposed Homepage Wireframe (`/`)

The homepage shifts from an internal ops triage console to a **Search + Exploration-First Trade & Opportunity Discovery** experience.

```
+-----------------------------------------------------------------------------------+
| INDUSTRIA INTELLIGENCE   [Explore Imports] [Manufacturing] [Recycling] [Feasibility]  [Advanced ▾]  [Data Trust Pill] |
+-----------------------------------------------------------------------------------+
| HERO: "Discover what India imports, what we can manufacture locally,              |
|        and what valuable materials we can recover."                               |
|                                                                                   |
| [ Search products, materials, or HS codes (e.g. "Lithium batteries", "Solar glass") ] [Search] |
| Popular: [Li-ion Batteries] [Solar PV Cells] [Cathode Precursors] [Copper & REE]  |
+-----------------------------------------------------------------------------------+
| CATEGORY EXPLORATION (5 clickable sector pills / cards)                           |
| [Batteries & Storage] [Solar & Clean Tech] [Critical Minerals] [Metals & REE] [E-Waste & PCB] |
+-----------------------------------------------------------------------------------+
| INDIA IMPORT EXPOSURE & SUBSTITUTION TABLE (Top Strategic Products)               |
| Filter: [All Sectors ▾]  [Min China Share: Any ▾]  [View Full Import Flows →]     |
|-----------------------------------------------------------------------------------|
| Product (Plain Name)     | Import Value | China Share | Dependency | Next Step    |
|--------------------------|--------------|-------------|------------|--------------|
| Lithium-ion Batteries    | $2,795.9M    | 91.3%       | High Risk  | [Mfg] [Recyc]|
|   HS 85076000 · CY2024   | ₹23,765 Cr   | (Official)  |            |              |
| Solar PV Cells/Modules   | $2,111.8M    | 68.4%       | High Risk  | [Mfg] [Recyc]|
|   HS 85414300 · CY2024   | ...          | (Official)  |            |              |
| Lithium Carbonate        | $42.2M       | 74.0%       | Elevated   | [Mfg] [Feas] |
|   HS 28369100 · CY2024   | ...          | (Official)  |            |              |
+-----------------------------------------------------------------------------------|
| OPPORTUNITY DISCOVERY (Two side-by-side curated tracks)                           |
| +--------------------------------------+ +--------------------------------------+ |
| | MANUFACTURING OPPORTUNITIES          | | RECYCLING & RECOVERY OPPORTUNITIES     | |
| | • LFP Cathode Precursor Production   | | • Li-ion Black Mass Hydrometallurgy  | |
| |   Score 77.3 · Commercial-ready      | |   Score 67.9 · Commercial TRL 8      | |
| |   [Inspect Business Case →]          | |   [Compare Process Routes →]         | |
| | • Solar Tempered Glass Substitution  | | • Direct LFP Relithiation            | |
| |   Early Research (Evidence Needed)   | |   Pilot Validation Needed (TRL 5)    | |
| | [Explore All Manufacturing →]        | | [Explore All Recycling →]            | |
| +--------------------------------------+ +--------------------------------------+ |
+-----------------------------------------------------------------------------------+
| TRANSPARENT DATA TRUST FOOTER BAR (Collapsed by default / expandable details)     |
| Source Status: UN Comtrade CY2024 Official Data + Curated Research Benchmarks.    |
| Estimates & illustrative models are clearly badged. [Open Evidence Observatory →] |
+-----------------------------------------------------------------------------------+
```

### Design Rationale
- **Balanced Search + Exploration:** A first-time visitor who doesn't know what to type can immediately scan the Category chips and the top Product Discovery Table; a domain user can search directly by product or HS code.
- **Plain Names First:** Product names (`Lithium-ion Batteries`) appear as the primary label; `HS 85076000 · CY2024` sits quietly underneath as secondary metadata.
- **Zero Ops Noise:** The `536 findings awaiting validation`, `Modular Monolith Runtime Check`, and `Priority Human-Review Queue` move to `Agent Intelligence` / `Evidence Observatory`, keeping `/` clean and approachable.

---

## 6. First-Time Visitor Journey

| Step | User Goal | Surface & Interaction | Progressive Disclosure (Hidden Until Needed) |
|---|---|---|---|
| **1. Discover Imports** | See what India imports most and where China dependency is concentrated. | Homepage `/` Product Discovery Table or `/imports` Sector/Country view. | HS revision (`HS2022`), raw partner disaggregation flags, UN Comtrade sync logs. |
| **2. Explore a Product** | Understand import value, trend, origin mix, and policy levers for one product. | Click row → `/imports?hs_code=...` Sankey + plain-language product summary. | HS 2012/2017 ↔ 2022 concordance lookup, raw observation table. |
| **3. Identify Manufacturing** | See which imported products India could make locally, required inputs, and incumbents. | Click `Manufacturing` (`/manufacturing`) or row CTA. | Agent 3 run metadata, 9-dimension score weights, canonical entity IDs. |
| **4. Discover Recycling** | See what discarded products yield recoverable materials and which tech works. | Click `Recycling` (`/recycling`) to compare routes (Yield vs. Purity, TRL stage). | Stoichiometric mass-balance sliders, stage-by-stage reagent/effluent notes (`/journey`). |
| **5. Explore Downstream Markets** | Trace recovered materials into Indian battery/industrial buyers. | Contextual link to `/journey` Material-to-Market flow. | Full 14-node React Flow graph, edge provenance IDs. |
| **6. Evaluate Feasibility** | Test if a plant pencils out in India (CAPEX, OPEX, tariffs, payback, IRR). | Click `Evaluate Feasibility` → `/feasibility?opportunity_id=...` pre-loaded with planning baseline + clear output summary. | 16 granular DCF/tax/working-capital inputs grouped in expandable sections; 3-layer JSON audit. |
| **7. Understand Evidence Gaps & Risks** | Know what is verified vs. assumed vs. missing before making decisions. | Plain-language `Evidence & Risk Summary` on `/opportunities/[id]` and `/feasibility`. | Full findings registry, conflicting claims side-by-side, and human approval gate (`/observatory`). |

---

## 7. Page-by-Page Redesign Recommendations

Every major recommendation below follows the required structure: Current problem, Proposed change, User benefit, Existing implementation to reuse, and Implementation complexity.

### 7.1 Homepage (`/`)
- **Current problem:** Acts as an internal ops triage console (`536 findings awaiting validation`, review queue, runtime health panel) with `[DEMO]` prefixes and no product search or discovery table.
- **Proposed change:** Replace the top KPI/review-queue layout with a mission-focused hero + search bar, 5 sector category chips, a plain-language **India Import & Substitution Discovery Table** (product name, import value, China share, dependency level, quick links to Manufacturing/Recycling), and two curated opportunity tracks (Manufacturing vs. Recycling). Move `SystemHealthPanel` and the review queue to `Agent Intelligence` / `Evidence Observatory`.
- **User benefit:** First-time visitors immediately grasp the platform's purpose in <10 seconds without encountering internal QA queues or technical jargon.
- **Existing implementation to reuse:** `fetchCommandCentre()`, `fetchTradeAnalytics()`, `fetchOpportunities()`, `SemanticBadge`, `InfoTooltip`, `StateFeedback`.
- **Implementation complexity:** `Medium`

### 7.2 Explore Imports (`/imports`)
- **Current problem:** Defaults to `FY26-H1` (triggering an illustrative fallback warning despite live CY2024 UN Comtrade data being available), truncates Sankey labels, mixes `$31,096` and `$42.2M` formatting, exposes raw snake_case strings, and places agent-run buttons in the primary header.
- **Proposed change:** Default to the latest official live period (`CY2024` when present in DB) with a plain-language period selector. Shorten/wrap Sankey node labels cleanly. Standardize currency display (`$2,795.9M` / `$0.03M` or consistent `$M` with tooltip). Replace raw method strings (`full_partner_disaggregation`) with plain badges (`Official Partner Breakdown`). Move `Run Import Intelligence Agent` and `HS Concordance Lookup` into a collapsible `Analyst Tools` drawer.
- **User benefit:** Visitors see live, trustworthy import flows immediately without being distracted by fallback warnings or raw database enums.
- **Existing implementation to reuse:** `ImportSankeyChart.tsx`, `fetchImportFlows()`, `fetchTradeAnalytics()`, `fetchStrategicHsCatalog()`, `resolveHsConcordance()`.
- **Implementation complexity:** `Low`

### 7.3 Manufacturing (`/manufacturing` — or focused `/opportunities?track=manufacturing`)
- **Current problem:** Manufacturing opportunities are split between `/opportunities` (mixed with recycling) and the bottom of `/journey` (buried under a 14-node graph and recycling routes).
- **Proposed change:** Provide a dedicated `Manufacturing` view presenting domestic import-substitution candidates, target imported products, required feedstocks/capabilities, Indian policy levers (PLI, BCD, QCO), and evidence status in plain business language—with a clean `Evaluate Feasibility` CTA and `Compare` toggle.
- **User benefit:** Entrepreneurs and analysts can immediately answer *"What imported products can we manufacture in India?"* without navigating through a recycling process graph.
- **Existing implementation to reuse:** `fetchManufacturingOpportunities()`, `fetchOpportunities()`, `ScoreStatusBadge`, `TrlBadge`, `EmptyState`, `/opportunities/[id]` detail page.
- **Implementation complexity:** `Medium`

### 7.4 Recycling (`/recycling` — or focused view over Agent 2 + Recycling Opportunities)
- **Current problem:** Recycling route comparisons (yield vs. purity, TRL 5 vs. TRL 8 vs. TRL 9, stage-by-stage breakdown) are buried inside `/journey` rather than having a dedicated front-door home.
- **Proposed change:** Create a dedicated `Recycling` view featuring waste-stream/vertical selection (Li-ion/LFP, Solar PV, E-waste/PCB), the side-by-side route comparison chart (`ProcessRouteCompareChart`), plain-language TRL maturity warnings (Lab vs. Pilot vs. Commercial), recovered outputs & downstream markets, and links to `/journey` for full mass-balance simulation.
- **User benefit:** Visitors can explore circular-economy recovery routes and realistic technology maturity in one focused workspace.
- **Existing implementation to reuse:** `fetchRecyclingRoutes()`, `ProcessRouteCompareChart.tsx`, `fetchOpportunities()`, `TrlBadge`.
- **Implementation complexity:** `Medium`

### 7.5 Opportunity Explorer & Detail (`/opportunities`, `/opportunities/[id]`)
- **Current problem:** Card grid alignment breaks on long corridor labels; descriptions leak markdown backticks, snake_case flags, and duplicated `Promoted candidate from find-...` prefixes.
- **Proposed change:** Normalize card layout with fixed header/footer slots, translate gate flags into human-readable chips (`Missing Financial Data`, `Pilot Validation Needed`), strip internal ID prefixes from display titles (keep IDs in a collapsible `Provenance` drawer), and retain 3-way Compare Mode and 9-dimension weight simulation on `/opportunities/[id]`.
- **User benefit:** Clean, scannable comparison of opportunities with honest risk and evidence-gap visibility.
- **Existing implementation to reuse:** `opportunities/page.tsx`, `opportunities/[id]/page.tsx`, `fetchCompareSelection()`, `saveCompareSelection()`, `simulateScoreScenario()`, `reviewOpportunity()`.
- **Implementation complexity:** `Low`

### 7.6 Feasibility Lab (`/feasibility`)
- **Current problem:** Opens with blank `unknown` inputs and no visible charts/outputs; exposes raw snake_case keys (`capex_inr_crore`, `zld_effluent_cost_inr_per_tonne`) and unexplained acronyms.
- **Proposed change:** On initial load of an opportunity, auto-populate/preview the saved baseline or clearly labelled `Illustrative Planning Case` (with an explicit amber `Illustrative Planning Assumptions — Not Verified Economics` banner) so the 10-year Cash Flow & Tornado Sensitivity charts render immediately. Group the 16 inputs into `Essential Assumptions (5 core drivers)` (visible) and `Advanced Indian Plant & Tax Parameters` (collapsible accordion). Add `InfoTooltip` definitions for `WACC`, `ZLD`, `GST ITC Lag`, and `TPA`.
- **User benefit:** Visitors immediately see how unit economics and sensitivity work, while experts retain full 3-layer deterministic DCF control.
- **Existing implementation to reuse:** `FeasibilityCharts.tsx` (`CashFlowBreakEvenChart`, `TornadoSensitivityChart`), `fetchFeasibilityContext()`, `evaluateFeasibilityScenario()`, `deleteFeasibilityScenario()`.
- **Implementation complexity:** `Medium`

### 7.7 Material Journey (`/journey`) — Moved to Advanced Intelligence
- **Current problem:** >8s initial load; mixes 3 agents on one dense page; dark React Flow node text is small and exposes raw keys.
- **Proposed change:** Position `/journey` under `Advanced Intelligence` as the interactive value-chain explorer (`Imports -> Recovery -> Manufacturing`). Add progressive loading/skeletons per section, simplify node labels to plain names + key metric, and move raw metric keys into the right-hand provenance inspector.
- **User benefit:** Faster perceived load and clearer visual storytelling of circular-economy linkages.
- **Existing implementation to reuse:** `MaterialChainFlow.tsx`, `fetchMaterialToMarketChain()`, `runSharedIntelligencePipeline()`.
- **Implementation complexity:** `Medium`

### 7.8 Observatory Split: Evidence Observatory, Critical Minerals, Agent Intelligence (`/observatory`)
- **Current problem:** 1,546-line monolith with ~15–20s load time, 8 stacked tables/panels, and an empty `(0)` IBM table.
- **Proposed change:** Split `/observatory` into tabbed/lazy-loaded sub-views (each fetching only its own APIs when active):
  1. **Evidence Observatory:** Findings review queue, Duplicate/Conflict Audit, Canonical Sources, Policy Registry.
  2. **Critical Minerals:** USGS Supply Matrix + IBM Indian Mineral Intelligence (show a helpful `No IBM records ingested yet` empty state with an optional import trigger instead of a 0-row table).
  3. **Agent Intelligence:** Runtime Agent Execution Trail (286 runs), pipeline run controls, External Source Governance Registry, and `SystemHealthPanel`.
- **User benefit:** Cuts initial page load dramatically (from ~15–20s to single-endpoint loads) and separates governance review from minerals research and system operations.
- **Existing implementation to reuse:** All existing `/observatory` sections, `SystemHealthPanel.tsx`, `EmptyState`, and corresponding API functions.
- **Implementation complexity:** `High` (due to decomposing the 1,546-line page and lazy-loading tabs cleanly)

### 7.9 Research Canvas (`/canvas`) — Moved to Advanced Intelligence
- **Current problem:** >10s initial load; leftover test query (`battery`) in history; inline technical tags clutter answers.
- **Proposed change:** Load history/notes/pins progressively, format citation cards with plain source title + publisher + date (putting `finding_id` and `claim_type` in subtle badges), and allow filtering or clearing workspace history cleanly.
- **User benefit:** Faster, cleaner research synthesis experience.
- **Existing implementation to reuse:** `askResearchCanvas()`, `fetchResearchNotes()`, `fetchPinnedEvidence()`, `promoteFindingToCandidate()`.
- **Implementation complexity:** `Low`

---

## 8. Existing Component & API Reuse Matrix

| Proposed View / Feature | Existing Frontend Components Reused | Existing Backend APIs & Engines Reused |
|---|---|---|
| **Homepage (`/`)** | `AppShell`, `SemanticBadge`, `InfoTooltip`, `StateFeedback` | `/api/v1/command-centre`, `/api/v1/trade/analytics`, `/api/v1/opportunities` |
| **Explore Imports (`/imports`)** | `ImportSankeyChart`, `FreshnessBadge`, `InfoTooltip`, `EmptyState` | `/api/v1/trade/flows`, `/api/v1/trade/analytics`, `/api/v1/trade/catalog`, `/api/v1/trade/concordance/{code}`, Agent 1 |
| **Manufacturing (`/manufacturing`)** | `ScoreStatusBadge`, `TrlBadge`, `StateFeedback` | `/api/v1/manufacturing/opportunities`, `/api/v1/opportunities`, Agent 3 |
| **Recycling (`/recycling`)** | `ProcessRouteCompareChart`, `TrlBadge`, `FreshnessBadge` | `/api/v1/recycling/routes`, `/api/v1/opportunities`, Agent 2 |
| **Opportunity Detail (`/opportunities/[id]`)** | `ScoreStatusBadge`, `TrlBadge`, `FreshnessBadge` | `/api/v1/opportunities/{id}`, `/api/v1/opportunities/{id}/score-scenario`, `/api/v1/opportunities/{id}/review`, `scoring.py` |
| **Feasibility Lab (`/feasibility`)** | `CashFlowBreakEvenChart`, `TornadoSensitivityChart`, `InfoTooltip` | `/api/v1/feasibility/context/{id}`, `/api/v1/feasibility/evaluate`, `/api/v1/feasibility/scenarios`, `feasibility.py` |
| **Material Journey (`/journey`)** | `MaterialChainFlow`, `ProcessRouteCompareChart`, `TrlBadge` | `/api/v1/intelligence/material-chain`, `/api/v1/intelligence/pipeline/run`, Orchestrator |
| **Critical Minerals** | `FreshnessBadge`, `EmptyState` | `/api/v1/minerals/matrix`, `/api/v1/minerals/india-status`, `/api/v1/ingestion/minerals/*`, Agent 6 |
| **Evidence Observatory** | `FreshnessBadge`, `StateFeedback` | `/api/v1/findings`, `/api/v1/findings/{id}/review`, `/api/v1/intelligence/duplicates`, `/api/v1/sources`, `/api/v1/policy/regulations`, `governance.py`, `deduplication.py` |
| **Agent Intelligence** | `SystemHealthPanel`, `StateFeedback` | `/api/v1/agents/runs`, `/api/v1/sources/registry`, `/api/v1/sources/sync-runs`, `/api/v1/system/status` |
| **Research Canvas (`/canvas`)** | `StateFeedback` | `/api/v1/research/ask`, `/api/v1/research/history`, `/api/v1/research/pins`, `/api/v1/research/notes`, `/api/v1/research/promote-candidate` |

---

## 9. Technical Capabilities to Retain in Advanced Views

Option C simplifies the **front door**, not the **analytical engine**. All existing capabilities remain intact and accessible:
- **HS Concordance & Partner Disaggregation:** HS 2012/2017 ↔ HS 2022 mapping and China-vs-RoW share methodology in `/imports` (`Analyst Tools` drawer).
- **9-Dimension Scoring & Weight Simulation:** Interactive weight sliders and `insufficient_evidence` lock rules on `/opportunities/[id]`.
- **Lab vs. Commercial TRL Boundaries:** Strict separation of TRL 1–3 lab claims from TRL 8–9 commercial routes in `/recycling` and `/journey`, including stoichiometric mass-balance sliders.
- **3-Layer Financial Separation:** `sourced_benchmark` vs. `user_input` vs. `deterministic_output` in `/feasibility`, plus 10-year DCF, working capital, GST ITC lag, and state cluster tariffs.
- **Governance, Deduplication & Audit Trails:** Side-by-side conflicting claim preservation, canonical entity deduplication clusters, policy review workflows, and immutable `AuditEvent` trails in `Evidence Observatory`.
- **Critical Minerals & Agent Execution:** USGS/IBM supply matrices, live agent run logs, and source-freshness SLAs in `Critical Minerals` and `Agent Intelligence`.

---

## 10. Data Trust & Illustrative-Data Presentation Requirements

To uphold Section 2 of the canonical spec without overwhelming visitors with `[DEMO]` prefixes:
1. **Six Distinct Evidence Badges (Human-Readable):**
   - `official_statistic` → **Official Data** (e.g., UN Comtrade, USGS)
   - `research_result` → **Research-Backed** (peer-reviewed / patent / pilot)
   - `company_claim` → **Company Reported**
   - `estimate` → **Analyst Estimate**
   - `assumption` → **User Assumption**
   - `is_illustrative: true` → **Illustrative Model** (never presented as verified commercial reality)
   - `null` / `insufficient_evidence` → **Evidence Needed** (with a concise list of missing measurements)
2. **Global Trust Pill in Header:** Replace the static `Illustrative Benchmarks` pill with a clickable status pill (`Official Trade Data · Illustrative Models Included`) that opens a concise legend explaining what is live vs. illustrative on the current page.
3. **Never Fabricate Economics:** Missing CAPEX, OPEX, yield, or IRR values continue to render as `Unknown (Measurement Required)` rather than `0` or guessed defaults.

---

## 11. Accessibility & Responsive Design Considerations

- **Fix Navigation Overflow:** Add a responsive mobile/tablet menu drawer (`< 1024px`) in `AppShell.tsx` so zero links clip at `663×1003` or `375px` mobile widths.
- **Mobile Triage vs. Desktop Analysis:** Ensure `/`, `/imports` table, `/manufacturing`, `/recycling`, and `/opportunities` stack cleanly on mobile for reading and triage, while dense charts (Sankey, React Flow, Tornado) provide horizontal scroll containers or tabular fallbacks.
- **Keyboard & Screen Readers:** Maintain `aria-current="page"`, keyboard-accessible dropdowns (`Advanced Intelligence ▾`), focus-visible rings, and descriptive `aria-label` attributes on all chart containers and icon-only buttons.
- **Motion & Contrast:** Preserve `prefers-reduced-motion` rules in `globals.css` and ensure all semantic text badges meet WCAG AA contrast against `#f8f7f4` and `#ffffff`.

---

## 12. Prioritised Implementation Roadmap

| Phase | Scope | Key Deliverables | Complexity |
|---|---|---|---|
| **Phase 1A** | **Navigation & Trust Shell** | Refactor `AppShell.tsx` to 4 primary links + `Advanced Intelligence ▾` dropdown + mobile drawer + clickable Trust Pill. | Low–Medium |
| **Phase 1B** | **Homepage Redesign (`/`)** | Mission hero + search bar, 5 category chips, Product Discovery Table, Manufacturing & Recycling tracks; move ops panels out. | Medium |
| **Phase 1C** | **Dedicated Manufacturing & Recycling Views** | Launch `/manufacturing` and `/recycling` views reusing existing APIs & charts; clean up `/opportunities` card alignment and jargon. | Medium |
| **Phase 1D** | **Imports & Feasibility Polish** | Default `/imports` to latest live period (`CY2024`), clean Sankey/table formatting; auto-load illustrative planning preview + progressive input groups in `/feasibility`. | Medium |
| **Phase 1E** | **Observatory Split & Latency Optimization** | Split `/observatory` into tabbed/lazy-loaded `Evidence Observatory`, `Critical Minerals`, and `Agent Intelligence`; add progressive loading on `/journey` and `/canvas`. | High |

---

## 13. Risks, Dependencies & Unresolved Decisions

1. **Initial Load Latency (`/observatory` ~15–20s, `/journey` >8s, `/canvas` >10s):** Splitting `/observatory` into lazy-loaded tabs fixes front-end over-fetching, but `/journey` and `/canvas` latency may also require inspecting backend query performance (separate from UX work).
2. **Period Default Mismatch on `/imports`:** `/api/v1/trade/flows` currently defaults to `FY26-H1` (illustrative snapshot) while `/api/v1/trade/analytics` serves `CY2024` live UN Comtrade data. UX should default `/imports` to `CY2024` (or the latest live period returned by the backend).
3. **Product Naming for HS Codes:** Many HS descriptions are bureaucratic customs strings. Maintaining clean, human-readable product names (e.g., `Lithium-ion Batteries` for `HS 85076000`) in the frontend display layer or catalog metadata is needed for the homepage table.
4. **Routing Decision (`/manufacturing` & `/recycling` vs. `/opportunities`):** Confirm whether `/manufacturing` and `/recycling` should be standalone routes (recommended for clarity) while `/opportunities` remains as the unified cross-sector compare index.
5. **India Industrial Atlas (MapLibre):** Remains unimplemented in the current codebase; schedule after Phase 1E once grounded facility/cluster coordinates are populated.
