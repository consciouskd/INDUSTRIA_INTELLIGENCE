# INDUSTRIA INTELLIGENCE — Workspace Governance

## Canonical Specification
`INDUSTRIA_INTELLIGENCE_PROJECT_INSTRUCTIONS.md` at the repository root is the **canonical product specification and build constitution**.
- Never overwrite or contradict the canonical specification.
- All architecture, data-model, UI/UX, and agent-design decisions must align with it.
- Record material architectural decisions and deviations as Architecture Decision Records in `docs/adr/`.

## Platform Overview
An interactive AI-powered industrial opportunity intelligence platform for India (2035 horizon) covering import substitution, domestic manufacturing, advanced recycling, green energy, industrial AI/robotics, critical minerals, global tech scouting, financial feasibility, policy/regulation, and market intelligence.

## Core Architecture & Stack
- **Architecture**: Modular monolith (split services only when measured scale justifies it).
- **Frontend**: Next.js + React + TypeScript, Tailwind CSS, Motion, Apache ECharts, React Flow, MapLibre.
- **Backend**: Python + FastAPI, Pydantic v2, SQLAlchemy + migrations, local scheduler/worker (no Redis/Neo4j/LangGraph/microservices until justified).
- **Data**: PostgreSQL (system of record), pgvector (when semantic retrieval is needed), local object storage in dev / S3-compatible in deployment.
- **Model Independence**: Provider abstraction (`generate_structured`, `summarise_evidence`, `extract_entities`, `classify_finding`, `health_check`). Local development must run without paid model API keys using mock fixtures and deterministic code paths.

## Non-Negotiable Principles
1. **Evidence before opinion**: Every material claim requires traceable provenance (`source_url`, `publisher`, `publication_date`, `retrieved_at`).
2. **Facts and estimates stay separate**: Distinctly label `official_statistic`, `company_claim`, `research_result`, `estimate`, `assumption`, `forecast`, and `analyst_judgement`.
3. **No fabricated economics**: Never invent CAPEX, OPEX, yield, purity, price, margin, payback, or IRR; mark missing values `unknown`.
4. **Human approval**: Required for investment recommendations, major assumptions, destructive operations, external deployments, and paid API usage.
5. **Incremental vertical slices**: Follow Phases 0–6 in the canonical specification. Do not build all ten agents or static mockups at once.

## Architecture Separation: Dev Customizations vs. Runtime Agents
- **Antigravity Development Customizations** (`.agents/rules/`, `.agents/skills/`, `AGENTS.md`) govern *how coding assistants build and maintain this repository*.
- **Runtime Research Agents** (the 10 domain agents defined in Section 3 of the canonical specification) are *application-layer Python modules* (e.g., under `backend/app/agents/`) orchestrated by the platform's central intelligence engine.
- Never conflate Antigravity IDE skills/rules with the runtime application agents.

## Workspace Governance Layout
- `INDUSTRIA_INTELLIGENCE_PROJECT_INSTRUCTIONS.md` — Canonical product specification (read-only reference).
- `AGENTS.md` — Root workspace instructions (always active).
- `docs/adr/` — Architecture Decision Records (`README.md` + numbered ADRs).
- `.agents/rules/` — Workspace-scoped engineering, evidence, UI/UX, and security rules.
- `.agents/skills/` — On-demand domain skills for trade, recycling, feasibility, validation, ranking, and frontend dataviz.
