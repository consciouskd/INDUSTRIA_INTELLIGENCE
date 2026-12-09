# INDUSTRIA INTELLIGENCE — Final Data Quality Acceptance Review

**Review Date:** 2026-12-10  
**Baseline Audited:** Commit `c4f3a5c` against live PostgreSQL (`industria_postgres`), FastAPI (`http://localhost:8000`), and Next.js (`http://localhost:3000`).  
**Scope:** Independent verification of trade data integrity, financial/quantity normalization, trade analytics, external source provenance, and end-to-end application reliability to support industrial opportunity analysis.

---

## 1. Trade Data Integrity

- **Database Totals:** `1,399` `trade_observations` total (`1,384` live `is_illustrative=False`, `15` illustrative `is_illustrative=True`), **`0` duplicate keys** on `(hs_code, period, frequency, flow_direction, origin_country, is_illustrative)`.
- **Mirror Isolation Confirmed:** China-reported mirror exports (`mirror_reported_usd`, totaling **`$9,853.47M`** in `CY2024`) are stored strictly as a separate attribute on India's China-import rows and are **never added** to India's direct import totals (`$36,094.84M`). Aggregate `World (Total)` anchor rows are excluded from partner sums and Sankey links.

### Per-HS Live Coverage Matrix (All 29 Strategic HS 2022 Codes)

| HS 2022 | Vertical | Live Rows | Annual (`22/23/24`) | Monthly (`2407–09`) | Imports / Exports | Partners | China / Other Rows | Mirror Rows |
|---|---|---:|---|---|---|---|---|---|
| `25041090` | `li_ion_battery` | 51 | `16 / 18 / 17` | — | `26 / 25` | 11 | `6 / 45` | 6 |
| `28252000` | `li_ion_battery` | 44 | `13 / 13 / 14` | `2407(2), 2408(2)` | `24 / 20` | 11 | `5 / 39` | 3 |
| `28369100` | `li_ion_battery` | 48 | `13 / 15 / 18` | `2408(2)` | `19 / 29` | 12 | `7 / 41` | 6 |
| `28429090` | `li_ion_battery` | 55 | `18 / 19 / 18` | — | `19 / 36` | 12 | `6 / 49` | 6 |
| `38011000` | `li_ion_battery` | 60 | `19 / 20 / 21` | — | `26 / 34` | 12 | `6 / 54` | 6 |
| `85076000` | `li_ion_battery` | 81 | `23 / 22 / 24` | `2407(4), 2408(4), 2409(4)` | `40 / 41` | 12 | `12 / 69` | 6 |
| `85079090` | `li_ion_battery` | 69 | `23 / 23 / 23` | — | `33 / 36` | 12 | `6 / 63` | 6 |
| `85491100` | `li_ion_battery` | 27 | `9 / 8 / 10` | — | `23 / 4` | 8 | `0 / 27` | 0 |
| `85491300` | `li_ion_battery` | 2 | `— / 2 / —` | — | `0 / 2` | 2 | `0 / 2` | 0 |
| `28046100` | `solar_pv` | 14 | `6 / 4 / 4` | — | `11 / 3` | 8 | `1 / 13` | 1 |
| `39201099` | `solar_pv` | 71 | `23 / 24 / 24` | — | `35 / 36` | 12 | `6 / 65` | 6 |
| `70071900` | `solar_pv` | 77 | `22 / 22 / 21` | `2407(4), 2408(4), 2409(4)` | `35 / 42` | 12 | `12 / 65` | 6 |
| `85414200` | `solar_pv` | 44 | `14 / 16 / 14` | — | `27 / 17` | 11 | `6 / 38` | 6 |
| `85414300` | `solar_pv` | 65 | `17 / 18 / 18` | `2407(4), 2408(4), 2409(4)` | `34 / 31` | 12 | `12 / 53` | 6 |
| `28220010` | `critical_minerals` | 28 | `8 / 9 / 11` | — | `14 / 14` | 9 | `3 / 25` | 3 |
| `28254000` | `critical_minerals` | 36 | `9 / 13 / 14` | — | `20 / 16` | 9 | `3 / 33` | 3 |
| `28273990` | `critical_minerals` | 60 | `20 / 19 / 21` | — | `24 / 36` | 12 | `6 / 54` | 6 |
| `75012000` | `critical_minerals` | 20 | `6 / 6 / 8` | — | `11 / 9` | 8 | `1 / 19` | 0 |
| `28053000` | `copper_alu_silver_ree` | 22 | `8 / 6 / 8` | — | `12 / 10` | 7 | `3 / 19` | 3 |
| `28469090` | `copper_alu_silver_ree` | 49 | `16 / 17 / 16` | — | `18 / 31` | 11 | `6 / 43` | 6 |
| `71069100` | `copper_alu_silver_ree` | 27 | `11 / 6 / 10` | — | `20 / 7` | 8 | `3 / 24` | 1 |
| `74031100` | `copper_alu_silver_ree` | 38 | `9 / 16 / 13` | — | `21 / 17` | 12 | `5 / 33` | 3 |
| `74040012` | `copper_alu_silver_ree` | 65 | `21 / 21 / 23` | — | `34 / 31` | 12 | `6 / 59` | 2 |
| `76011010` | `copper_alu_silver_ree` | 54 | `17 / 19 / 18` | — | `24 / 30` | 11 | `6 / 48` | 6 |
| `76020010` | `copper_alu_silver_ree` | 59 | `18 / 21 / 20` | — | `33 / 26` | 12 | `6 / 53` | 4 |
| `85051190` | `copper_alu_silver_ree` | 70 | `24 / 23 / 23` | — | `34 / 36` | 12 | `6 / 64` | 6 |
| `85340000` | `ewaste_pcb` | 71 | `24 / 23 / 24` | — | `35 / 36` | 12 | `6 / 65` | 6 |
| `85423100` | `ewaste_pcb` | 71 | `24 / 23 / 24` | — | `35 / 36` | 12 | `6 / 65` | 6 |
| `85492100` | `ewaste_pcb` | 6 | `— / 2 / 4` | — | `4 / 2` | 4 | `1 / 5` | 0 |

---

## 2. Financial and Quantity Normalization

| Field | Live (`1,384` rows) | Illustrative (`15` rows) | Integrity Notes |
|---|---:|---:|---|
| Original `quantity` | **1,183** non-null (`1` reported `0`) | **0** non-null (`15` `NULL`) | `201` non-mass rows (`quantity_unit="unknown"`, e.g. `85414200`, `85340000`, `85423100`) stay `NULL` — never coerced to `0`. |
| `normalized_qty_tonnes` | **1,183** (`kg / 1000`) | **0** (`15` `NULL`) | Strictly `NULL` when unit is non-mass or missing. |
| USD value (`import_value_usd`) | **1,384** (`1` reported `0`) | **15** | Original source USD preserved immutably. |
| INR value (`import_value_inr_crore`) | **1,384** | **15** | Live rows converted via documented RBI/FBIL annual average reference rates (`CY2022`: `78.60`, `CY2023`: `82.57`, `CY2024`: `83.68`). |
| Unit value (`unit_value_usd_per_t`) | **1,182** | **0** (`15` `NULL`) | Computed as `USD / tonnes`; excludes the `1` zero-quantity row cleanly (`NULL`). |
| FX rate & `fx_source_id` | **1,384** (`src-fx-rbi-cy2022..2024`) | **0** (`15` `NULL`) | **Limitation:** `PERIOD_FX_RATES` is an explicit static RBI/FBIL annual reference table rather than a live RBI download. |

---

## 3. Trade Analytics

- **`CY2024` Scope Recalculation:** Independent summation across all `232` live `CY2024` import partner rows (covering `28` active HS codes; `85491300` has `CY2023` exports only) reproduces **`$36,094.84M`** total imports and **`$13,642.37M`** China-origin imports, yielding **`37.8%`** (`37.7959%`) exact China share. Top `CY2024` contributors: `85423100` (`$14,489.63M`), `76020010` (`$3,632.18M`), `85414300` (`$2,875.19M`), `85076000` (`$2,795.94M`), `74031100` (`$2,671.63M`).
- **Independent Indicator Verification:** API outputs matched independent Python recalculations to the decimal across tested corridors:
  - `28369100`: HHI `3168.9` (`full_partner_disaggregation`), CAGR `-20.12%` (`CY2022..CY2024`), Mirror Gap `-28.0%`.
  - `85076000`: HHI `8354.2` (`full_partner_disaggregation`), CAGR `4.4%` (`CY2022..CY2024`), Mirror Gap `18.29%`.
  - `85414300`: HHI `6715.4` (`full_partner_disaggregation`), CAGR `131.07%` (`CY2022..CY2024`), Mirror Gap `23.28%`.
- **Period & Provenance Discipline:** `compute_corridor_analytics` enforces chronological ordering, separates `live` from `illustrative`, and excludes `FY26-H1` and monthly `YYYYMM` from annual CAGR.
- **Metrics Kept Unavailable:** **`rca_index`** remains `None` across all `29` corridors (no India total merchandise export or world HS export denominator ingested); **`85491300`** retains `unknown` for China share, HHI (`insufficient_data`), CAGR, and mirror gap; **`85414200` / `85340000` / `85423100`** retain `unknown` `$/t` unit values.

---

## 4. External Sources

- **UN Comtrade (`LIVE_PARTIAL` / Public Preview Verified):** `UN_COMTRADE_SUBSCRIPTION_KEY` returned `HTTP 401` (`Access denied due to invalid subscription key`). The connector automatically fell back to the unauthenticated **Public Preview** endpoint (`https://comtradeapi.un.org/public/v1/preview/C/{A|M}/HS`, capped at `500` rows/call, `1` period/request), cleanly logging warnings in `external_sync_runs` (`42`, `429`, `441`, `472` upserted rows) without exposing secrets.
- **OpenAlex (`LIVE_VERIFIED` — Bounded Paging):** `20` live peer-reviewed studies persisted (`agent_id="global_tech_scout"`, `is_illustrative=False`, `status="needs_validation"`). Independent audit confirmed `100%` (`20/20`) carry valid `https://doi.org/...` URLs, `publication_date`, `retrieved_at`, and SHA-256 `content_hash`. Notes `OPENALEX_API_KEY` unset (uses bounded basic paging).
- **Remaining Adapter-Only / Manual / Reference Sources:** `EPO OPS / USPTO` (`ADAPTER_ONLY`, `EPO_OPS_KEY` unset); `Tradestat`, `DGCI&S`, `BSE/NSE` (`IMPORT_BASED`, manual CSV/document import); `CPCB`, `MNRE`, `MHI`, `CBIC`, `BIS` (`IMPORT_BASED` / `document_parse`, `6` baseline regulations); `RBI/FBIL FX` (`ILLUSTRATIVE` / static annual reference rates).

---

## 5. Application Verification

- **Backend Regression:** `ruff check .` passed (`All checks passed!`); `pytest -v` passed **`76 / 76`** against live PostgreSQL.
- **Live Browser Walkthrough (`http://localhost:3000` -> `:8000`):** Verified **0 console errors** and **0 HTTP 4xx/5xx responses** across all 5 routes:
  - `/imports`: Live `CY2024` banner (`is_illustrative: false`, `$36,094.84M`, `37.8%` China, `232` rows) visibly separated from `FY26-H1` illustrative mode; 29 corridors rendered with `unknown`/`n/a` preserved for missing fields.
  - `/observatory`: Rendered `80` findings (live UN Comtrade + OpenAlex `global_tech_scout` vs `[DEMO]` findings), `12` registry connectors, `6` recent sync runs, `121` duplicate clusters, and `6` policy regulations without freezing.
  - `/journey`: Rendered `Live UN Comtrade + Curated Tech Benchmarks` banner, 14-node React Flow chain (`All Agents 1 → 2 → 3`), and explicit `unknown` CAPEX/OPEX/Energy/Water gates.
  - `/opportunities`: Visibly separated `2` `[DEMO]` scored opportunities from `5` `Insufficient Evidence (Gated)` cards.
  - `/feasibility`: Separated Layer 1 sourced benchmarks from empty (`placeholder="unknown"`) Layer 2 inputs and saved `insufficient_data` scenario (`NPV: unknown`, `IRR: unknown`).

---

## 6. Final Decision

| Area | Classification | Rationale |
|---|---|---|
| **Trade Data Integrity** | **ACCEPTED WITH LIMITATIONS** | All 29 HS codes have live annual imports/exports & multi-partner disaggregation (`0` duplicates, mirror excluded); monthly data covers 5 flagship HS codes for Q3 2024 only. |
| **Financial & Quantity Normalization** | **ACCEPTED WITH LIMITATIONS** | Mass/USD/unit-value math and null preservation are verified across 1,384 live rows; FX relies on static RBI/FBIL annual averages rather than a live RBI download. |
| **Trade Analytics** | **ACCEPTED** | Chronological sorting, provenance isolation, `$36,094.84M` / `37.8%`, HHI, CAGR, and mirror gaps verified independently; missing RCA/denominators remain `unknown`. |
| **External Sources** | **ACCEPTED WITH LIMITATIONS** | OpenAlex (`20` DOI-backed studies) and UN Comtrade Public Preview (`1,384` rows) are live-verified; authenticated Comtrade Data API returned `401`, and patents/Tradestat/policy portals remain manual or adapter-only. |
| **Application & Persistence** | **ACCEPTED** | All 76 backend tests, `ruff`, and live 5-route browser verification passed with 0 errors and explicit live/illustrative/unknown separation. |

**Overall Readiness Conclusion:** The platform's **trade, material-chain, and baseline literature foundation is reliable for Li-ion, Solar PV, and critical-mineral import-substitution analysis**, provided analysts observe the documented limitations (annual RBI FX reference rates, Public Preview 500-row cap until `UN_COMTRADE_SUBSCRIPTION_KEY` is renewed, and missing India/world RCA export denominators).
