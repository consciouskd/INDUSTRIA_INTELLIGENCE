# 0002: Canonical Specification Upgrade to v1.1

- **Status:** Accepted
- **Date:** 2026-12-04
- **Canonical Spec Alignment:** `INDUSTRIA_INTELLIGENCE_PROJECT_INSTRUCTIONS.md` (v1.0 -> v1.1)

## Context
Before initializing the repository scaffold and database schema in Phase 0, review of the v1.0 baseline specification revealed seven architectural and domain ambiguities that would affect schema design, scoring calibration, Feasibility Lab comparability, and Phase 1–2 vertical-slice cohesion.

## Decision
With explicit user approval, `INDUSTRIA_INTELLIGENCE_PROJECT_INSTRUCTIONS.md` was upgraded in place from **v1.0** to **v1.1**, adding:
1. **Canonical Domain & Entity Graph Model** (Section 3): Typed PostgreSQL entity core (`HSCode`, `Material`, `Product`, `ProcessRoute`, `ProcessStage`, `FacilityOrCluster`, `Company`, `PolicyInstrument`, `EvidenceFinding`, `Opportunity`, `FinancialScenario`, `AuditEvent`) and canonical aliasing rules.
2. **Scoring Calibration, Gates & Dealbreakers** (Section 4): Standardised 0–100 anchor bands, `insufficient_evidence` gate when >= 2 core or >= 3 total dimensions lack evidence, and blocking risk flags.
3. **Standardised Financial Modelling Rules** (Section 5F): Constant-price INR + USD/INR FX toggle, Year-3 steady-state + multi-year DCF, ramp-up, working capital days, Indian state utility/land/tax inputs, and strict 3-layer separation (`sourced_benchmark`, `user_input`, `deterministic_output`).
4. **India Industrial & Policy Primitives** (Section 7): BCD/ADD/CVD, FTA rules of origin, BIS QCOs, PLI/state incentives, and CPCB/SPCB/EPR compliance.
5. **Source Access, Licensing & Ingestion Ethics** (Section 7): `robots.txt` / rate-limit compliance, no paywall bypass, and storing hashes + bounded excerpts rather than redistributing copyrighted full texts.
6. **Operational, Freshness & Cost Baselines** (Section 8): Cadence-based `stale_data` SLAs (`daily > 48h`, `weekly > 10d`, `monthly > 45d`, `annual > 14m`), HTTP timeouts/retries, cost ceilings, and UI responsiveness targets.
7. **Flagship Vertical-Slice Anchor** (Section 9): Cohesive Phase 0–2 anchor corridor (Li-ion/LFP black-mass recycling & cathode precursor import substitution, plus optional Solar PV module recovery).

## Alternatives Considered
- Creating separate companion markdown specs under `docs/specs/` while leaving v1.0 unchanged. Rejected per user preference for keeping one unified, authoritative specification document.

## Consequences
- Phase 0 database migrations, Pydantic schemas, and TypeScript contracts can be derived directly from one unified v1.1 specification.
- Workspace rules and domain skills in `.agents/` must stay synchronized with v1.1.
