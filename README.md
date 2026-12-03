# INDUSTRIA INTELLIGENCE — INDIA 2035

An interactive AI-powered industrial opportunity intelligence platform for India covering import substitution, domestic manufacturing, advanced recycling, critical minerals, policy/regulation, and deterministic financial feasibility.

## Governance & Specifications
- **Canonical Specification:** [`INDUSTRIA_INTELLIGENCE_PROJECT_INSTRUCTIONS.md`](INDUSTRIA_INTELLIGENCE_PROJECT_INSTRUCTIONS.md) (v1.1)
- **Workspace Governance:** [`AGENTS.md`](AGENTS.md) & [`.agents/`](.agents/)
- **Architecture Decision Records:** [`docs/adr/`](docs/adr/README.md)

## Local Development Quickstart (Zero Paid API Keys Required)

1. **Copy environment template**
   ```bash
   cp .env.example .env
   ```

2. **Start PostgreSQL (pgvector) via Docker**
   ```bash
   docker compose up -d postgres
   ```

3. **Run Backend (FastAPI)**
   ```bash
   cd backend
   uv sync
   uv run uvicorn app.main:app --reload
   ```

4. **Run Frontend (Next.js)**
   ```bash
   cd frontend
   pnpm install
   pnpm dev
   ```

5. **Run Checks**
   ```bash
   cd backend && uv run pytest && uv run ruff check .
   cd frontend && pnpm lint && pnpm build
   ```
