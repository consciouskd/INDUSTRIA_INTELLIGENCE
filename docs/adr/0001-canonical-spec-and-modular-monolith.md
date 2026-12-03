# 0001: Canonical Specification, Modular Monolith, and Governance Separation

- **Status:** Accepted
- **Date:** 2026-12-04
- **Canonical Spec Alignment:** Sections 2, 3, 6, 8, 9, 11

## Context
INDUSTRIA INTELLIGENCE is a multi-domain industrial intelligence platform with ten planned runtime research agents, complex evidence provenance, deterministic financial modelling, and rich interactive visualisations. Without clear governance, development risks premature microservice/graph-database complexity, paid-API lock-in, fabricated sample metrics, or conflating Antigravity IDE coding customizations with runtime application agents.

## Decision
1. **Canonical Spec**: `INDUSTRIA_INTELLIGENCE_PROJECT_INSTRUCTIONS.md` is the immutable baseline product specification. All code, schemas, and ADRs must conform to it.
2. **Modular Monolith**: Start with Next.js + React + TypeScript (frontend) and Python + FastAPI + Pydantic + SQLAlchemy + PostgreSQL (backend). Defer Redis, Neo4j, LangGraph, and microservices until measured bottlenecks justify them.
3. **Model Independence & Zero Paid Lock-in**: All AI calls go through a provider-agnostic interface. Local development must function with mock fixtures and deterministic code paths without requiring paid Claude, OpenAI, or Gemini API keys.
4. **Strict Separation of Concerns**: Antigravity development governance (`AGENTS.md`, `.agents/rules/`, `.agents/skills/`) is strictly separated from the ten runtime research agents implemented in application code.

## Alternatives Considered
- **Microservices / 10 standalone agent services from Day 1**: Rejected due to operational overhead and premature complexity before Phase 1–2 validation.
- **Single-vendor AI SDK coupling**: Rejected per Principle 5 (Model independence) and Principle 6 (Claude optional).

## Consequences
- Faster Phase 0–2 vertical-slice delivery with low infrastructure cost.
- Clear audit trail for future infrastructure additions (any new service, paid dependency, or database requires a new ADR).
