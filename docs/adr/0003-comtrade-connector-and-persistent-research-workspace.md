# 0003: Authenticated UN Comtrade Connector & Persistent Research Workspace

- **Status:** Accepted
- **Date:** 2026-12-07
- **Canonical Spec Alignment:** Sections 3 (Import Intelligence), 4 (Canonical Evidence Schema & Scoring), 6 (Backend Architecture & Persistence), 11 (Infrastructure & Verification)

## Context
Two architectural gaps remained after Agent 1 (Import Intelligence) verification and before starting Milestone 2.2:
1. The UN Comtrade client in Agent 1 used only the unauthenticated Public Preview endpoint (capped at 500 records per request) without free-tier rate limiting (500 calls/day, 1 call/sec), explicit `offset`/`maxRecords` pagination, or HS partitioning.
2. Core interactive research features—Research Canvas notes (`_RESEARCH_NOTES`), candidate promotions (`_PROMOTED_OPPORTUNITIES`), Ask Industria Q&A history, pinned evidence IDs, and Opportunity Explorer compare selections—relied on module-level Python lists or browser React state rather than PostgreSQL.

## Decision
1. **Dedicated UN Comtrade Connector (`backend/app/connectors/un_comtrade.py`):**
   - Prefer the authenticated Data API (`https://comtradeapi.un.org/data/v1/get/C/A/HS` using `Ocp-Apim-Subscription-Key` loaded from `UN_COMTRADE_SUBSCRIPTION_KEY` in backend settings) when a valid key is configured.
   - Automatically fall back to the Public Preview endpoint (`https://comtradeapi.un.org/public/v1/preview/C/A/HS`) when the key is unset or rejected (`HTTP 401/403`), and fall back cleanly to the curated snapshot if UN Comtrade is unreachable.
   - Enforce documented free-tier constraints (`ComtradeRateLimiter`: 1.0 s minimum spacing, 500 calls/UTC-day budget), retries with exponential backoff and `Retry-After` respect for `HTTP 429` / `5xx` / timeouts, explicit `maxRecords`/`offset` pagination (100,000 rows on Data API, 500 on Public Preview), HS code batch partitioning, and a `possibly_truncated` completeness warning whenever page ceilings are hit.
   - Log source endpoint, mode, query parameters, retrieval time, record count, and SHA-256 content hash while stripping subscription secrets via `redact_secrets`.

2. **PostgreSQL Research Workspace (`backend/app/services/research_store.py`, Migration `0003_persistent_workspace`):**
   - Extend `opportunities` with `owner_id`, `created_at`, and `updated_at` (`default="default_workspace"`).
   - Add `research_notes`, `pinned_evidence` (`uq_pinned_owner_finding`), `compare_selections` (`uq_compare_owner_opp`), and `research_history` tables via Alembic revision `0003_persistent_workspace` (extending `0002_agent_runs_trade_prov`).
   - Seed anchor opportunities idempotently into PostgreSQL via `ensure_anchor_workspace_seeded` and hydrate list/detail, Research Canvas, Command Centre, pins, compares, Q&A history, and candidate promotions inside SQLAlchemy transactions with rollback protection.
   - Support lightweight workspace/session isolation via optional `X-Workspace-Id` request header (defaulting to `"default_workspace"`).
   - Sync frontend Research Canvas (`/canvas`) and Opportunity Explorer (`/opportunities`) with the persistent REST endpoints while preserving existing API response contracts.

## Alternatives Considered
- **Redis or browser `localStorage` for pins and compare selections:** Rejected to avoid extra infrastructure (`AGENTS.md` modular monolith rule) and ensure cross-session durability and server-side auditability inside PostgreSQL.
- **Unpartitioned single-call `maxRecords=100000` fetch:** Rejected because silent truncation or rate-limit violations could drop trade records without surfaced completeness warnings.

## Consequences
- All core user-generated research artifacts (notes, pins, compare lists, Q&A history, promoted candidates) survive backend restarts in PostgreSQL cleanly.
- Live authenticated Data API access requires supplying a real `UN_COMTRADE_SUBSCRIPTION_KEY` in `backend/.env` before marking live authenticated throughput as production-verified.
