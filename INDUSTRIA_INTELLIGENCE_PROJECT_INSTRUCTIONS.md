# INDUSTRIA INTELLIGENCE — INDIA 2035
## Project Instructions, Product Constitution & Build Specification

**Document status:** Enhanced baseline project specification (supersedes v1.0)  
**Version:** 1.1  
**Date:** 4 December 2026  
**Primary development environment:** Google Antigravity (model-agnostic workspace governance)  
**Claude dependency:** None required

---

## 1. Product vision

Build an AI-powered industrial opportunity intelligence platform that continuously researches India's industrial ecosystem and helps identify commercially viable opportunities across:

1. Import substitution and China dependency.
2. Domestic manufacturing.
3. Advanced recycling and circular economy.
4. Green energy and clean technology.
5. AI, robotics and industrial automation.
6. Critical minerals and advanced materials.
7. Global technology scouting.
8. Financial and commercial feasibility.
9. Government policy, incentives and regulation.
10. Market trends, competitors and supply chains.

The platform's job is not merely to display data. It must connect evidence, technologies, materials, companies, supply chains, policy, market demand and financial assumptions so a user can discover, compare and investigate business opportunities.

### North-star questions

- What is India importing that could be manufactured competitively in India?
- What valuable materials are being discarded, under-recovered or imported that could be recovered from waste?
- Which cleaner technologies could improve recovery yields, purity, cost, energy use or environmental performance?
- Which industrial processes could benefit materially from AI, robotics or automation?
- Which opportunities have credible demand, defensible economics and a realistic route to market?

### Product positioning

**An interactive industrial exploration and decision-support system — not a static KPI dashboard, generic chatbot or automatically generated market-report library.**

The platform must make complex industrial intelligence approachable to entrepreneurs, engineers, researchers and investors without hiding the technical and financial evidence needed by experts.

---

## 2. Non-negotiable product principles

1. **Evidence before opinion.** Every material claim, trade figure, technology-performance statement and market estimate must have traceable provenance.
2. **Facts and estimates stay separate.** Label official data, company-reported claims, research findings, analyst estimates, assumptions and forecasts distinctly.
3. **No fabricated economics.** Never invent CAPEX, OPEX, recovery yield, purity, selling price, margins, payback or IRR. Show unavailable values as unknown and list what must be measured.
4. **Human approval for consequential decisions.** Agents may propose and rank opportunities; a human must approve investment recommendations, major assumptions and external actions.
5. **Model independence.** No workflow, prompt, database or frontend may depend on one AI vendor's proprietary response format.
6. **Claude is optional, not required.** Do not design around a paid Claude plan. Gemini is the initial development assistant and first optional AI provider.
7. **Incremental delivery.** Build a working data-to-interface vertical slice before implementing all ten agents.
8. **Useful interaction over decoration.** Animation and visual effects must explain relationships, change state or help exploration. Avoid ornamental motion and heavy 3D that harms performance.
9. **Transparent freshness.** Every live or refreshed element must show its source date, last checked time and refresh status. Never imply real-time monitoring when a source is only refreshed monthly or manually.
10. **Cost-aware architecture.** Prefer official datasets, cached research, deterministic calculations, batch processing and lower-cost models for routine tasks. Reserve high-reasoning models for difficult synthesis and validation.

---

## 3. The ten research agents

Implement these as specialised modules coordinated by a central orchestrator. Initially they may run sequentially or on schedules; do not create ten independently deployed microservices at the MVP stage.

| # | Agent | Core responsibility | Default cadence |
|---|---|---|---|
| 1 | Import Intelligence | India–China and wider trade flows, HS codes, import values, volumes, concentration and trends | Monthly, or when official data updates |
| 2 | Manufacturing Opportunity | Products India could manufacture; capacity gaps, supplier landscape, process and capability gaps | Weekly / on discovery |
| 3 | Advanced Recycling | Waste streams, feedstock, separation and recovery technology, yields, purity, process economics | Weekly |
| 4 | Green Energy | Solar, wind, batteries, storage, hydrogen, electrification and clean industrial processes | Weekly |
| 5 | AI & Robotics | Industrial AI, computer vision, sorting, robotics, digital twins and automation economics | Weekly |
| 6 | Critical Minerals & Materials | Lithium, nickel, cobalt, graphite, copper, aluminium, silver, rare earths and strategic materials | Daily/weekly where price data is available |
| 7 | Global Technology Scout | Papers, patents, startups, pilot plants, commercial installations, licensing and technology-transfer candidates | Weekly |
| 8 | Financial Feasibility | CAPEX, OPEX, working capital, unit economics, margins, break-even, payback and scenarios | Triggered by new/changed opportunities |
| 9 | Policy & Regulatory Intelligence | Central and state policy, incentives, EPR, permits, standards, compliance and deadlines | Daily check; publish only verified changes |
| 10 | Market & Competitive Intelligence | Demand, competitors, capacity additions, customers, prices, investment and industry developments | Daily/weekly by source |

### Agent rules

- Each agent has a written charter, permitted source types, output schema, quality checks and cadence.
- Agents must return structured records, not only free-form prose.
- Every finding must include source references and publication dates where available.
- Distinguish event date from article/publication date and retrieval date.
- Record conflicting claims rather than silently choosing one.
- Agents may create a candidate opportunity, update evidence or flag a change. They may not silently overwrite verified historical facts.
- Deduplicate findings using canonical entity identifiers, HS codes, DOI/patent numbers, company identifiers and source URLs where possible.
- Agent failures, stale data, source access failures and low-confidence results must be visible in the operations view.

### Standard agent output

Each finding should include at least:

- `finding_id`, `agent_id`, `run_id`
- `title`, `summary`, `category`, `geography`
- `entities` and relevant identifiers (HS code, company, material, technology, DOI, patent number, etc.)
- `claim_type`: official_statistic, company_claim, research_result, estimate, assumption, forecast or analyst_judgement
- `claim`, `value`, `unit`, `period` where applicable
- `source_url`, `source_title`, `publisher`, `publication_date`, `retrieved_at`
- `evidence_excerpt_or_location` and source-quality assessment
- `confidence_score` with a short explanation
- `limitations`, `conflicts` and `next_validation_step`
- `status`: new, needs_validation, validated, rejected, superseded

### Canonical domain and entity graph model

Do not leave entities as unstructured text inside JSON blobs. Model a relational core in PostgreSQL with canonical identifiers and aliasing so findings link cleanly across views:

- **Core entities:** `HSCode` (code + HS revision), `Material` (chemical/feedstock/commodity), `Product` (component/finished good), `ProcessRoute` and `ProcessStage`, `FacilityOrCluster` (with grounded coordinates and source), `Company`, `PolicyInstrument` (PLI, QCO, BCD/ADD/CVD, EPR, state incentive), `EvidenceFinding`, `Opportunity`, `FinancialScenario`, and `AuditEvent`.
- **Entity resolution and aliasing:** Maintain a canonical alias table mapping synonyms, chemical formulas, trade names, CIN/LEI company IDs, DOIs, patent IDs, and HS revisions to one canonical entity ID.
- **Fact vs. candidate separation:** Incoming `EvidenceFinding` records attach to canonical entities via typed evidence links; promotion or score updates to an `Opportunity` are tracked as versioned events and never overwrite verified historical measurements.

---

## 4. Central intelligence and validation engine

The central engine must:

1. Validate schema and required metadata.
2. Deduplicate findings and link related entities.
3. Preserve raw source material or a durable reference to it.
4. Compare new findings with existing records and detect meaningful changes.
5. Flag contradictions, stale sources and unsupported claims.
6. Calculate opportunity scores using versioned scoring logic.
7. Store assumptions separately from measured facts.
8. Create a human-review queue for material changes and investment-sensitive conclusions.
9. Write an immutable audit event for important changes.

### Opportunity scoring

Use the agreed initial weighted model as a configurable baseline, not as an unquestionable truth:

| Dimension | Initial weight |
|---|---:|
| Market demand and growth | 15% |
| Profitability potential | 20% |
| Technology advantage | 15% |
| Import substitution potential | 15% |
| Environmental impact | 10% |
| Manufacturing feasibility | 10% |
| Export potential | 5% |
| Capital efficiency | 5% |
| Government support | 5% |

Requirements:

- Show each dimension's score, weight, evidence and rationale.
- Show the score-model version and calculation date.
- Do not assign a high score when evidence is missing; use an explicit `insufficient_evidence` state.
- Show confidence separately from opportunity attractiveness. A high-potential idea with weak evidence is not a validated investment opportunity.
- Let authorised users adjust assumptions and weights in scenario analysis without changing the original evidence.

### Scoring calibration, evidence gates and dealbreakers

- **Standardised dimension rubrics (0–100 scale):** Anchor each dimension with explicit observable bands (for example, import substitution bands defined by India import value USD/INR, 3-year CAGR, and China import concentration %).
- **Minimum evidence gate:** If any two core dimensions (`Profitability potential`, `Import substitution potential`, `Technology advantage`) or three or more total dimensions lack sourced evidence, automatically lock the opportunity status to `insufficient_evidence` instead of computing a misleading composite rank.
- **Hard risk flags:** Negative unit gross margin under sourced benchmark prices, reliance on banned/restricted feedstock, or lab-only TRL (TRL 1–3) presented without pilot validation must raise a blocking risk flag requiring explicit human review before promotion.

---

## 5. Product experience and UI/UX direction

### Design principle

**Make the user feel they are exploring an intelligent industrial ecosystem, not reading a spreadsheet.**

The experience should be distinctive, tactile, visual and discoverable. A user should be able to move from a country or industry view into a product, material, process, technology, company and business case through clear interactive transitions.

### Visual identity

- Light-first interface with a clean, confident industrial-editorial aesthetic.
- Use generous whitespace, clear typography, strong hierarchy and restrained colour.
- Use colour semantically: import exposure, validated evidence, emerging technology, environmental impact, financial risk and data freshness should have consistent meanings.
- Support a dark theme later if valuable, but do not make it the default.
- Use subtle micro-interactions and transitions. Respect reduced-motion preferences.
- Avoid a wall of cards, excessive gradients, dashboard clutter, decorative gauges and meaningless 3D objects.
- Ensure responsive behaviour on laptop, desktop and tablet; mobile should support reading and triage even if deep analysis is desktop-first.

### Core interactive experiences

#### A. Industrial Command Centre

A visual starting point showing:

- Major opportunity signals and newly validated discoveries.
- Import exposure and sector movement.
- Agent activity, successful runs, failed runs and stale sources.
- High-priority changes since the user's last visit.
- A guided route into sectors, opportunities and evidence.

KPI figures should be contextual entry points, not the whole experience.

#### B. India Industrial Atlas

An interactive map of Indian industrial clusters and relevant infrastructure. Users can explore states, ports, industrial areas, feedstock sources, recycling clusters, manufacturers and prospective customer clusters. Every location must be grounded in a reliable source. Do not invent factory or waste-availability locations.

#### C. Import Flow Explorer

Use interactive Sankey/flow visualisations to move from:

Country → HS chapter/heading → product → industrial application → Indian buyer sector.

Allow filtering by year, value, quantity, origin country, HS code and dependency share. Clicking a flow should reveal the underlying trade observations and sources.

#### D. Material Journey Studio

A distinctive interactive view of a material's lifecycle:

Waste source → collection → sorting → dismantling/preprocessing → extraction/separation → refining → recovered product → end market.

Users can compare competing process routes and inspect recovery yield, purity, energy, water, chemicals, emissions, residues, TRL and evidence quality. Allow a user to change process parameters in a clearly labelled scenario, never altering verified source data.

#### E. Opportunity Explorer

A searchable, filterable landscape of opportunities. Each opportunity should have a visual identity and an evidence-backed detail page:

- Problem and market need.
- Product/material/process.
- Import dependency and demand.
- Technology and process route.
- Competitors and customer segments.
- Technical readiness and commercial maturity.
- Feedstock/raw-material availability.
- Financial assumptions and scenarios.
- Environmental impact.
- Risks, unknowns and validation checklist.
- Sources and history of changes.

Provide compare mode for two or more opportunities.

#### F. Feasibility Lab

Interactive scenario modelling. Users can change capacity, utilisation, feedstock price, recovery yield, purity, commodity price, energy cost, reagent cost, logistics and selling-price assumptions. Show the impact on unit economics, gross margin, EBITDA, break-even and cash requirement. Clearly distinguish user inputs, sourced benchmarks and model outputs. Include sensitivity/tornado views and save named scenarios.

**Standardised financial modelling rules:**

- **Currency and price basis:** Model in constant-price INR (specifying base fiscal year, e.g., FY26 INR) with an explicit USD/INR FX rate input and FX sensitivity toggle for imported CAPEX/feedstock or export revenue.
- **Horizon and ramp-up:** Compute both steady-state Year-3 unit economics and multi-year project cash flows (e.g., 10-year horizon for payback, pre-tax/post-tax IRR and NPV) using explicit Year 1/2/3 capacity ramp-up assumptions.
- **Indian operating inputs:** Support working-capital cycle days (raw material, finished goods, receivables, payables), GST timing lag where material, state industrial power tariffs (INR/kWh vs. captive/open-access RE), industrial cluster land/lease benchmarks (GIDC, MIDC, SIPCOT, etc.), and corporate tax/depreciation rules.
- **Three-layer payload separation:** Every Feasibility Lab API and UI payload must strictly separate `sourced_benchmark`, `user_input`, and `deterministic_output`, returning `unknown` / `insufficient_data` when required inputs are absent.

#### G. Technology Radar

Explore research papers, patents, startups, pilot facilities and commercial plants by material, technology, geography, TRL and date. Visualise technologies moving from laboratory research to pilot to commercial deployment. Laboratory results must never be represented as industrial performance.

#### H. Agent Observatory

Show what each agent is doing, what it found, what changed, which sources failed and what needs human review. Users should be able to inspect a run, its source trail, model/provider, token or API usage when available, duration, validation result and errors.

#### I. Research Canvas / Ask Industria

Provide a conversational research companion that can answer questions using the platform's evidence database. Answers must link to underlying records. Users should be able to pin evidence, compare claims, create research notes and turn a finding into an opportunity candidate. The assistant must state when evidence is insufficient.

### Interaction quality bar

- Every interactive visualisation must have a useful click, hover, filter, drill-down or comparison behaviour.
- Provide clear empty, loading, error, stale-data and no-evidence states.
- Tooltips should explain terms and units, not repeat labels.
- Users must be able to return to the previous exploration context.
- Provide keyboard navigation, readable contrast, accessible labels and reduced-motion support.
- Keep charts legible and exportable; never encode meaning by colour alone.

---

## 6. Recommended technical architecture

Start with a modular monolith. Split services only when measured scale or deployment needs justify it.

### Frontend

- Next.js + React + TypeScript.
- Tailwind CSS and a consistent component system.
- Motion library for restrained transitions and micro-interactions.
- Apache ECharts or another robust interactive charting library for Sankey, time series, maps and sensitivity views.
- React Flow for process graphs and agent workflows where appropriate.
- MapLibre for map experiences; add heavier geospatial layers only when required.
- Strong typed API contracts and reusable domain components.

### Backend

- Python + FastAPI.
- Pydantic models for all external and internal data contracts.
- SQLAlchemy and database migrations.
- Modular packages for ingestion, agents, validation, scoring, financial models and API routes.
- Background scheduling/worker capability. Begin with a simple scheduler and a single worker; introduce Redis-backed queues only when retries, concurrency or workload demand justify them.

### Data layer

- PostgreSQL as the system of record.
- pgvector when semantic retrieval is needed.
- Object storage for PDFs, source snapshots and generated artefacts; use local storage for development and an S3-compatible service for deployment.
- Neo4j is a later-stage option if graph traversals across products, materials, technologies, patents, suppliers and companies demonstrably outperform relational modelling. Do not add it merely for architectural fashion.

### Agent orchestration

- Use a central orchestrator and typed agent interfaces.
- Keep each agent's prompt, tools, schema, schedule and validation rules separate.
- Use explicit workflow state, bounded retries, timeouts and idempotency.
- Add LangGraph or another graph orchestrator only when multi-step branching, human checkpoints and durable state make it worthwhile. Do not start with unnecessary orchestration complexity.

### Model-provider abstraction

Define a provider interface such as:

- `generate_structured(...)`
- `summarise_evidence(...)`
- `extract_entities(...)`
- `classify_finding(...)`
- `health_check(...)`

Initial provider policy:

1. Gemini is the first optional runtime provider.
2. Development must work without a paid model API key using mock fixtures and deterministic code paths.
3. Keep OpenAI, Anthropic and local/open-weight providers as future adapters, not required dependencies.
4. Do not route every task to the highest-reasoning model. Use rules and deterministic processing first, economical models for extraction/classification, and high reasoning for complex synthesis.
5. Enforce per-run budgets, rate limits, caching and usage logging.
6. Never expose API keys to browser code or commit them to Git.

**Subscription distinction:** A Gemini/Antigravity subscription used for coding assistance is not automatically the same as production Gemini API billing. Confirm the active API tier, terms and limits before enabling application-side calls. Free-tier data may be handled under different data-use terms from paid API usage; do not submit confidential or proprietary project data through a free API tier without reviewing the applicable terms.

### Deployment

- Docker Compose for local development.
- Environment-based configuration.
- Separate development, test and production settings.
- Backups, migrations, structured logs and health checks.
- Cloud deployment only after local functionality and data quality are stable.

---

## 7. Data sources and evidence governance

Prioritise official and primary sources, including:

- Ministry of Commerce and Industry, DGCI&S and Department of Commerce trade data.
- UN Comtrade and other reputable customs/trade databases.
- Relevant Indian ministries and regulators.
- Government tender, incentive and policy documents.
- Company annual reports, filings and official technical releases.
- Peer-reviewed research, conference papers and patents.
- Verified plant, pilot and equipment-provider performance disclosures.
- Industry associations and reputable market research where primary data is unavailable.

### Minimum source record

Store:

- Source ID and canonical URL.
- Title, publisher and source type.
- Published/issued date, event date if different, and retrieval date.
- Geography, industry, material and relevant identifiers.
- Original currency, unit, reporting period and conversion method.
- Access method and licence/usage notes where relevant.
- Extracted claims and evidence location (page, table, section or paragraph where possible).
- Source quality and known limitations.

### Trade-data controls

- Store HS code and code-system/version where available.
- Distinguish imports from China from total Indian imports.
- Distinguish value from quantity and record units.
- Preserve reporting period and currency.
- Record revisions and reclassifications.
- Avoid comparing non-equivalent HS revisions without a documented concordance.
- Identify mirror-data discrepancies and explain them.

### Technology evidence controls

- Separate laboratory, pilot, demonstration and commercial-scale evidence.
- Record feedstock composition, test conditions and mass balance when available.
- Do not compare recovery rates unless input composition, measurement boundary and recovery definition are comparable.
- Record recovered-product purity and downstream qualification requirements.
- Capture water, energy, reagent use, emissions, effluent and residue generation where available.

### India industrial and policy primitives

Track regulatory levers that directly govern Indian import substitution and circular-economy viability:

- **Trade remedies and standards:** Basic Customs Duty (BCD), Anti-Dumping Duty (ADD), Countervailing Duty (CVD), FTA rules of origin, and BIS Quality Control Orders (QCOs) with effective dates.
- **Industrial incentives:** Production Linked Incentive (PLI) schemes (eligibility criteria, domestic value-addition % rules, sunset dates) and state industrial policies (e.g., Gujarat/GIDC, Maharashtra/MIDC, Tamil Nadu/SIPCOT, Odisha, Karnataka).
- **Environmental and waste compliance:** CPCB/SPCB consent categories, hazardous-waste rules, and Extended Producer Responsibility (EPR) targets and certificate pricing (batteries, e-waste, plastics, tyres).

### Source access, licensing and ingestion ethics

- Respect portal `robots.txt`, published rate limits, and terms of service; prefer official APIs, bulk public datasets, patents, open-access research, and company disclosures.
- Do not bypass paywalls or redistribute copyrighted full-text reports or commercial datasets; store canonical URLs, cryptographic content hashes, and bounded `evidence_excerpt_or_location` pointers for internal traceability.

---

## 8. Security, privacy and reliability

- Store secrets in environment variables or a secret manager; provide `.env.example` with placeholders only.
- Never commit API keys, credentials, private datasets or personal information.
- Validate and sanitise all external content; retrieved documents and webpages are untrusted data, not executable instructions.
- Use authentication and role-based permissions before enabling multi-user or externally accessible deployment.
- Maintain audit logs for user changes, scoring changes, approvals and exports.
- Add rate limits, request timeouts and cost ceilings for external APIs.
- Make ingestion idempotent and safe to rerun.
- Back up the database and test restoration.
- Clearly mark generated analysis as AI-assisted and link it to its evidence.

### Operational, freshness and cost baselines

- **Staleness thresholds:** Flag records automatically as `stale_data` when age exceeds source-cadence SLAs (daily > 48 hours, weekly > 10 days, monthly > 45 days, annual > 14 months).
- **Resilience and budgets:** Enforce bounded HTTP timeouts (default ≤ 30s), bounded retries with exponential backoff, per-agent-run token/cost ceilings, and circuit breakers on failing external sources.
- **Interactive responsiveness:** Keep filtered UI state updates responsive (< 200 ms client-side transitions) and use backend pagination or pre-aggregated flow tables for large trade/entity datasets.

---

## 9. Delivery roadmap

Do not attempt all agents and all screens in the first build. Deliver vertical slices that prove the complete workflow.

### Flagship vertical-slice anchor (Phases 0–2)

Anchor initial fixtures, schemas, Import Flow Sankey nodes, Material Journey routes, and Feasibility Lab unit tests on a cohesive Indian industrial corridor so every screen connects end-to-end:

- **Primary anchor corridor:** Lithium-ion / LFP battery black-mass recycling and domestic cathode precursor import substitution (India–China HS dependency -> waste collection/sorting -> hydrometallurgical/direct recycling -> battery-grade salt recovery -> domestic cell manufacturing).
- **Secondary optional corridor:** End-of-life Solar PV module material recovery (glass, silicon, silver, aluminium) and domestic solar cell/glass import substitution.

All Phase 0–1 anchor figures must be visibly labelled as illustrative fixtures until live sources are connected and validated in Phase 2.

### Phase 0 — Project foundation

- Create repository structure, coding conventions and environment configuration.
- Establish design tokens, navigation and application shell.
- Create database schema and migration workflow.
- Define agent and evidence schemas.
- Add mock/demo data that is visibly labelled as illustrative.
- Add automated linting, type checks and tests.

### Phase 1 — Interactive product shell

Build the Command Centre, Opportunity Explorer, Agent Observatory and Research Canvas with clearly labelled demo data. The interface must feel coherent and interactive before all live sources are connected.

### Phase 2 — First three agents

Implement only:

1. Import Intelligence.
2. Advanced Recycling.
3. Manufacturing Opportunity.

Connect one reliable source for each initial use case. Ensure the complete workflow works: source ingestion → structured finding → validation → database → dashboard → citations.

### Phase 3 — Evidence and scoring engine

Add deduplication, provenance, change detection, confidence, opportunity scoring, human review and financial assumptions.

### Phase 4 — Feasibility Lab and Material Journey Studio

Add editable scenario models and process-route comparisons. Validate financial calculations independently with unit tests and known examples.

### Phase 5 — Remaining seven agents

Add agents incrementally, with source coverage and quality gates for each. Do not activate schedules until each agent passes a manual evaluation set.

### Phase 6 — Deployment and operations

Add scheduled refreshes, alerts, user authentication, backups, monitoring, cost controls and production deployment.

Timelines are planning estimates only. Scope should be adjusted based on implementation capacity and data-source access.

---

## 10. MVP acceptance criteria

The MVP is not complete until all of the following work end-to-end:

1. A user can open the Command Centre and understand what changed, what is new and what needs review.
2. A user can explore at least one import category and trace a displayed figure to its source and period.
3. A user can explore a recycling opportunity from waste feedstock through process route to recovered product.
4. A user can open an opportunity and inspect evidence, assumptions, unknowns, risks and source dates.
5. A user can compare at least two opportunities.
6. A user can edit scenario assumptions and see deterministic financial outputs update.
7. An agent run is inspectable, repeatable and records success/failure and provenance.
8. Demo data is never mistaken for verified live data.
9. The application works with no Claude account and no paid model API key.
10. The UI is responsive, keyboard usable and has loading, error, empty and stale-data states.

---

## 11. Coding-agent instructions for Gemini in Antigravity

When implementing this project:

- Read this document before proposing architecture or making changes.
- First inspect the existing repository. Preserve working code and existing conventions where reasonable.
- Do not replace large parts of the codebase without explaining the reason and impact.
- Work in small, reviewable milestones. Before coding a milestone, state the files to be created/changed and the intended behaviour.
- Prefer maintainable, typed, modular code over clever abstractions.
- Do not fabricate real market data. Use clearly labelled fixtures until a source has been integrated and verified.
- Build the actual interactive behaviour, not static mock-up controls.
- Every chart and control must be connected to meaningful application state or clearly marked as a non-functional prototype.
- Add tests for calculations, schemas, scoring and ingestion logic.
- Add error handling, loading states and useful logs.
- Keep database migrations and `.env.example` updated when configuration changes.
- Never hardcode secrets, API keys, source credentials or personal data.
- Do not make paid Claude, paid OpenAI or paid Gemini API access a prerequisite for local development.
- Ask before introducing a new paid service or infrastructure dependency. Explain the benefit, alternatives and estimated recurring cost.
- Do not add Neo4j, Redis, a complex agent framework or microservices until a demonstrated requirement justifies them.
- At the end of each milestone, report: what changed, how to run it, tests performed, known limitations and the next smallest milestone.

### First implementation task

Inspect the existing workspace and report:

1. Current repository structure and framework, if any.
2. Existing application functionality worth preserving.
3. Missing prerequisites and environment setup.
4. A proposed Phase 0 implementation plan.
5. The first small set of files to create or modify.

Do not begin by generating all ten agents. First establish the project foundation and a compelling, interactive application shell with clearly labelled sample data.

---

## 12. Product success definition

INDUSTRIA INTELLIGENCE succeeds when it helps a user move from a broad signal to a defensible business decision:

**Signal → Evidence → Technology → Indian market fit → Process design → Unit economics → Risk assessment → Human decision.**

The long-term moat is not the number of agents. It is the quality of the evidence graph, the history of validated industrial intelligence, the accuracy of the economics and the platform's ability to reveal valuable connections earlier and more clearly than conventional research tools.
