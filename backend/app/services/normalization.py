"""Auditable quantity-unit and RBI/FBIL FX currency normalization helpers.

Preserves original raw source numbers and logs every transformation applied.
"""

from __future__ import annotations

from dataclasses import dataclass

# Official annual/fiscal reference USD/INR rates used ONLY as explicit documented conversions.
# Raw USD values stay immutable on TradeObservationORM.
PERIOD_FX_RATES: dict[str, tuple[float, str]] = {
    "2022": (78.60, "src-fx-rbi-cy2022"),
    "CY2022": (78.60, "src-fx-rbi-cy2022"),
    "2023": (82.57, "src-fx-rbi-cy2023"),
    "CY2023": (82.57, "src-fx-rbi-cy2023"),
    "2024": (83.68, "src-fx-rbi-cy2024"),
    "CY2024": (83.68, "src-fx-rbi-cy2024"),
    "2025": (84.80, "src-fx-rbi-cy2025"),
    "CY2025": (84.80, "src-fx-rbi-cy2025"),
    "FY24": (82.79, "src-fx-rbi-fy24"),
    "FY25": (84.10, "src-fx-rbi-fy25"),
    "FY26-H1": (84.00, "src-fx-rbi-fy26h1"),
}

_MASS_MULTIPLIERS_TO_TONNES: dict[str, float] = {
    "t": 1.0,
    "tonne": 1.0,
    "tonnes": 1.0,
    "mt": 1.0,
    "metric ton": 1.0,
    "metric tonnes": 1.0,
    "kg": 0.001,
    "kilogram": 0.001,
    "kilograms": 0.001,
    "g": 1e-6,
    "gram": 1e-6,
    "grams": 1e-6,
    "quintal": 0.1,
    "quintals": 0.1,
    "qtl": 0.1,
}


@dataclass(frozen=True)
class QuantityNormalizationResult:
    """Normalized metric-tonne output paired with transformation audit note."""

    normalized_tonnes: float | None
    log_entry: str | None


@dataclass(frozen=True)
class CurrencyNormalizationResult:
    """Auditable USD -> INR Crore conversion paired with FX rate source ID."""

    inr_crore: float | None
    fx_rate_used: float | None
    fx_source_id: str | None
    log_entry: str | None


def normalize_quantity_to_tonnes(
    quantity: float | None,
    unit: str | None,
) -> QuantityNormalizationResult:
    """Convert mass units cleanly to metric tonnes; keep piece/missing counts as None."""
    if quantity is None:
        return QuantityNormalizationResult(None, None)
    if not unit or not unit.strip():
        return QuantityNormalizationResult(
            None,
            "Skipped mass normalization: quantity unit is missing.",
        )

    clean_unit = unit.strip().casefold()
    factor = _MASS_MULTIPLIERS_TO_TONNES.get(clean_unit)
    if factor is None:
        return QuantityNormalizationResult(
            None,
            f"Skipped mass normalization for non-mass unit '{unit}' without fabricated density.",
        )

    tonnes = round(quantity * factor, 4)
    return QuantityNormalizationResult(
        tonnes,
        f"Converted {quantity} {unit} -> {tonnes} tonnes (factor={factor}).",
    )


def compute_unit_value_usd_per_t(
    value_usd: float | None,
    normalized_tonnes: float | None,
) -> float | None:
    """Compute implied CIF/FOB unit value in USD per metric tonne safely."""
    if value_usd is None or normalized_tonnes is None or normalized_tonnes <= 0.0:
        return None
    return round(value_usd / normalized_tonnes, 2)


def resolve_period_fx_rate(period: str) -> tuple[float | None, str | None]:
    """Look up period reference FX rate (supports exact CY/FY or YYYYMM prefix)."""
    clean = period.strip().upper()
    if clean in PERIOD_FX_RATES:
        return PERIOD_FX_RATES[clean]
    if len(clean) == 6 and clean.isdigit():
        year_part = clean[:4]
        if year_part in PERIOD_FX_RATES:
            return PERIOD_FX_RATES[year_part]
    return None, None


def normalize_usd_to_inr_crore(
    value_usd: float | None,
    period: str,
    explicit_rate: float | None = None,
    explicit_source_id: str | None = None,
) -> CurrencyNormalizationResult:
    """Convert USD to INR Crore using period FX rate without altering source USD figure."""
    if value_usd is None:
        return CurrencyNormalizationResult(None, None, None, None)

    rate = explicit_rate
    src_id = explicit_source_id
    if rate is None:
        rate, src_id = resolve_period_fx_rate(period)

    if rate is None or rate <= 0.0:
        return CurrencyNormalizationResult(
            None,
            None,
            None,
            f"INR conversion omitted: no verified period FX rate registered for '{period}'.",
        )

    inr_crore = round((value_usd * rate) / 10_000_000.0, 4)
    return CurrencyNormalizationResult(
        inr_crore=inr_crore,
        fx_rate_used=rate,
        fx_source_id=src_id or "explicit_fx_rate",
        log_entry=(
            f"Converted ${value_usd:,.2f} -> ₹{inr_crore:.4f} Cr at FX {rate:.2f}/USD "
            f"(ref={src_id or 'explicit_fx_rate'}, period={period})."
        ),
    )
