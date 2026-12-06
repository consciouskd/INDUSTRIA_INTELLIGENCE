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

2. **Start PostgreSQL (pgvector) via Docker & Run Migrations**
   ```bash
   docker compose up -d postgres
   uv run --directory backend alembic upgrade head
   ```

3. **Run Backend (FastAPI)**
   ```bash
   cd backend
   uv sync
   uv run uvicorn app.main:app --reload
   ```
   - Optional live UN Comtrade Data API access (100,000 rows/request): set `UN_COMTRADE_SUBSCRIPTION_KEY` in `.env` (kept out of Git). When omitted, Agent 1 falls back to UN Comtrade Public Preview (500 rows/request) or the curated illustrative snapshot.
   - Research Canvas workspace state (opportunities, notes, pinned findings, Q&A history, compare selections, and promoted candidates) persists in PostgreSQL (`X-Workspace-Id` optional header, defaulting to `default_workspace`).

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
