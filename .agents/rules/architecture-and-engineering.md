---
trigger: always_on
---
# Architecture and Engineering Standards

- **Canonical alignment**: Verify every architectural or schema change against `INDUSTRIA_INTELLIGENCE_PROJECT_INSTRUCTIONS.md`. Record material decisions in `docs/adr/`.
- **Modular monolith first**: Build with Next.js + React + TypeScript + Tailwind (frontend) and Python + FastAPI + Pydantic + SQLAlchemy + PostgreSQL (backend). Do not introduce microservices, Redis, Neo4j, or LangGraph unless measured workload or graph-traversal needs justify an ADR.
- **Typed contracts**: Define Pydantic models for all backend schemas and matching TypeScript types for API contracts. Keep ingestion, agent modules, validation, scoring, financial calculations, and API routes in separate modular packages.
- **Incremental vertical slices**: Follow Phases 0–6. Deliver working end-to-end slices (ingestion -> finding -> validation -> DB -> UI -> citations) rather than building all ten agents or static mockups upfront.
- **Runtime vs. dev separation**: Keep Antigravity IDE customizations (`.agents/`, `AGENTS.md`) strictly separate from the ten runtime research agent modules inside the application codebase.
- **Verification & hygiene**: Write automated unit/integration tests for calculations, schemas, scoring, and ingestion. Keep database migrations and `.env.example` synchronized with configuration changes.
- **Milestone reporting**: Before coding a milestone, state target files and intended behaviour. Afterward, report changes, run commands, test results, limitations, and the next smallest milestone.
- **Milestone Git checkpoints**: After verifying all tests, lints, and builds pass for a completed milestone, automatically stage, commit (clean conventional message, never `.env` or secrets), and push to `origin/main` (standing user approval). Never force-push or bypass verification.
