"""USGS Mineral Commodity Summaries (MCS) ScienceBase CSV connector & deterministic parser.

Handles UTF-8 BOM headers, trailing header/cell whitespace, mass-unit normalization,
and strict NULL preservation for withheld ('W'), not-applicable ('XX'), 'NA', and '—' tokens.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Literal

import httpx

USGS_MCS_2025_ITEM_ID = "6798fd34d34ea8c18376e8ee"
USGS_MCS_2025_ITEM_URL = f"https://www.sciencebase.gov/catalog/item/{USGS_MCS_2025_ITEM_ID}"
USGS_MCS_2025_PUB_DATE = date(2025, 1, 31)

TokenFlag = Literal[
    "numeric",
    "withheld_W",
    "not_applicable_XX",
    "not_available_NA",
    "zero_dash",
    "missing",
    "estimated",
]

# Core strategic minerals relevant to India's battery, solar PV, REE & base-metal corridors
STRATEGIC_USGS_COMMODITIES: dict[str, str] = {
    "Lithium": "lithium",
    "Cobalt": "cobalt",
    "Nickel": "nickel",
    "Graphite (natural)": "natural_graphite",
    "Rare earths": "rare_earths",
    "Copper": "copper",
    "Silicon": "silicon",
    "Aluminum": "aluminium",
    "Silver": "silver",
    "Tungsten": "tungsten",
    "Manganese": "manganese",
    "Vanadium": "vanadium",
}

_UNIT_FACTORS_TO_TONNES: dict[str, float] = {
    "metric tons": 1.0,
    "metric ton": 1.0,
    "tonnes": 1.0,
    "t": 1.0,
    "thousand metric tons": 1000.0,
    "million metric tons": 1_000_000.0,
    "kilograms": 0.001,
    "kilogram": 0.001,
    "kg": 0.001,
}


@dataclass(frozen=True)
class UsgsTokenResult:
    """Parsed numeric token paired with USGS special-token & estimation flags."""

    value: float | None
    token_flag: TokenFlag
    is_estimated: bool
    raw_repr: str


@dataclass(frozen=True)
class UsgsParsedRow:
    """Normalized USGS MCS country-level production, capacity, and reserve record."""

    source_edition: str
    commodity: str
    mineral_slug: str
    country: str
    series_type: str
    raw_unit: str
    prod_2023: UsgsTokenResult
    prod_2023_tonnes: float | None
    prod_2024_est: UsgsTokenResult
    prod_2024_est_tonnes: float | None
    cap_2023: UsgsTokenResult
    cap_2023_tonnes: float | None
    cap_2024_est: UsgsTokenResult
    cap_2024_est_tonnes: float | None
    reserves_2024: UsgsTokenResult
    reserves_2024_tonnes: float | None
    prod_notes: str
    cap_notes: str
    reserve_notes: str


@dataclass(frozen=True)
class UsgsFetchResult:
    """Result of fetching and parsing a USGS MCS World Data CSV."""

    source_url: str
    publication_date: date
    retrieved_at: datetime
    content_hash: str
    rows: list[UsgsParsedRow]
    total_csv_rows: int
    error: str | None = None


def parse_usgs_numeric_token(
    raw_val: str | None,
    note_text: str | None = None,
    *,
    force_estimated: bool = False,
) -> UsgsTokenResult:
    """Parse USGS MCS numeric cell + notes without converting W/XX/NA to zero."""
    raw_clean = (raw_val or "").strip()
    note_clean = (note_text or "").strip()
    note_low = note_clean.casefold()
    has_e_marker = bool(re.search(r"(?:\d\s*e\b|\be\b)", raw_clean.casefold()))
    is_est = force_estimated or ("estimated" in note_low) or has_e_marker

    upper = raw_clean.upper()
    if upper == "W" or (not raw_clean and re.search(r"\bW\b", note_clean)):
        return UsgsTokenResult(None, "withheld_W", is_est, raw_clean or f"note:{note_clean}")
    if upper == "XX" or (not raw_clean and re.search(r"\bXX\b", note_clean)):
        return UsgsTokenResult(None, "not_applicable_XX", is_est, raw_clean or f"note:{note_clean}")
    if upper == "NA" or (not raw_clean and re.search(r"\bNA\b", note_clean)):
        return UsgsTokenResult(None, "not_available_NA", is_est, raw_clean or f"note:{note_clean}")
    if raw_clean in {"—", "--", "-", "\u2013"}:
        # USGS uses em-dash/hyphen for zero/negligible; keep None unless explicitly numeric
        return UsgsTokenResult(None, "zero_dash", is_est, raw_clean)
    if not raw_clean:
        return UsgsTokenResult(None, "missing", is_est, "")

    # Strip trailing 'e' estimate marker or commas if present (e.g. "1,250e")
    num_candidate = raw_clean.replace(",", "").rstrip("eE ").strip()
    try:
        val = float(num_candidate)
        return UsgsTokenResult(
            val,
            "estimated" if is_est else "numeric",
            is_est,
            raw_clean,
        )
    except ValueError:
        return UsgsTokenResult(None, "missing", is_est, raw_clean)


def normalize_usgs_unit_to_tonnes(value: float | None, unit_meas: str) -> float | None:
    """Convert USGS mass unit to metric tonnes without fabricating non-mass densities."""
    if value is None:
        return None
    factor = _UNIT_FACTORS_TO_TONNES.get(unit_meas.strip().casefold())
    if factor is None:
        return None
    return round(value * factor, 4)


def _canonical_mineral_slug(commodity: str) -> str | None:
    clean = commodity.strip()
    for name, slug in STRATEGIC_USGS_COMMODITIES.items():
        if clean.casefold() == name.casefold():
            return slug
    return None


def parse_usgs_mcs_csv(
    csv_text: str,
    *,
    strategic_only: bool = True,
) -> tuple[list[UsgsParsedRow], int]:
    """Parse USGS MCS_World_Data.csv cleanly (handles UTF-8 BOM & spaced headers)."""
    clean_text = csv_text.lstrip("\ufeff")
    reader = csv.DictReader(io.StringIO(clean_text))
    if not reader.fieldnames:
        return [], 0

    parsed_rows: list[UsgsParsedRow] = []
    total_rows = 0
    for raw_row in reader:
        total_rows += 1
        row = {
            (k.lstrip("\ufeff").strip() if k else ""): (v.strip() if isinstance(v, str) else "")
            for k, v in raw_row.items()
        }
        commodity = row.get("COMMODITY", "").strip()
        slug = _canonical_mineral_slug(commodity)
        if strategic_only and slug is None:
            continue
        if slug is None:
            slug = re.sub(r"[^a-z0-9]+", "_", commodity.casefold()).strip("_")

        unit_meas = row.get("UNIT_MEAS", "").strip()
        series_type = row.get("TYPE", "").strip()
        series_est = "estimated" in series_type.casefold()
        prod_notes = row.get("PROD_NOTES", "").strip()
        cap_notes = row.get("CAP_NOTES", "").strip()
        res_notes = row.get("RESERVE_NOTES", "").strip()

        prod_2023 = parse_usgs_numeric_token(
            row.get("PROD_2023"), prod_notes, force_estimated=series_est
        )
        prod_2024_est = parse_usgs_numeric_token(
            row.get("PROD_EST_ 2024") or row.get("PROD_EST_2024"),
            prod_notes,
            force_estimated=True,
        )
        cap_2023 = parse_usgs_numeric_token(row.get("CAP_2023"), cap_notes)
        cap_2024_est = parse_usgs_numeric_token(
            row.get("CAP_EST_ 2024") or row.get("CAP_EST_2024"),
            cap_notes,
            force_estimated=True,
        )
        reserves_2024 = parse_usgs_numeric_token(
            row.get("RESERVES_2024") or row.get("RESERVES"),
            res_notes,
        )

        parsed_rows.append(
            UsgsParsedRow(
                source_edition=row.get("SOURCE", "MCS2025").strip() or "MCS2025",
                commodity=commodity,
                mineral_slug=slug,
                country=row.get("COUNTRY", "").strip(),
                series_type=series_type,
                raw_unit=unit_meas,
                prod_2023=prod_2023,
                prod_2023_tonnes=normalize_usgs_unit_to_tonnes(prod_2023.value, unit_meas),
                prod_2024_est=prod_2024_est,
                prod_2024_est_tonnes=normalize_usgs_unit_to_tonnes(prod_2024_est.value, unit_meas),
                cap_2023=cap_2023,
                cap_2023_tonnes=normalize_usgs_unit_to_tonnes(cap_2023.value, unit_meas),
                cap_2024_est=cap_2024_est,
                cap_2024_est_tonnes=normalize_usgs_unit_to_tonnes(cap_2024_est.value, unit_meas),
                reserves_2024=reserves_2024,
                reserves_2024_tonnes=normalize_usgs_unit_to_tonnes(reserves_2024.value, unit_meas),
                prod_notes=prod_notes,
                cap_notes=cap_notes,
                reserve_notes=res_notes,
            )
        )
    return parsed_rows, total_rows


def fetch_and_parse_usgs_mcs(
    *,
    item_id: str = USGS_MCS_2025_ITEM_ID,
    csv_text: str | None = None,
    strategic_only: bool = True,
    timeout_seconds: float = 25.0,
    client: httpx.Client | None = None,
) -> UsgsFetchResult:
    """Download ScienceBase MCS World Data CSV (or parse provided CSV text) cleanly."""
    retrieved_at = datetime.now(UTC)
    if csv_text is not None:
        rows, total = parse_usgs_mcs_csv(csv_text, strategic_only=strategic_only)
        content_hash = "sha256:" + hashlib.sha256(csv_text.encode("utf-8")).hexdigest()
        return UsgsFetchResult(
            source_url=f"https://www.sciencebase.gov/catalog/item/{item_id}",
            publication_date=USGS_MCS_2025_PUB_DATE,
            retrieved_at=retrieved_at,
            content_hash=content_hash,
            rows=rows,
            total_csv_rows=total,
        )

    owns_client = client is None
    active = client or httpx.Client(timeout=timeout_seconds, follow_redirects=True)
    meta_url = f"https://www.sciencebase.gov/catalog/item/{item_id}?format=json"
    try:
        meta_resp = active.get(meta_url)
        meta_resp.raise_for_status()
        meta = meta_resp.json()
        csv_url: str | None = None
        for f in meta.get("files", []):
            name = str(f.get("name", ""))
            if name.lower().endswith(".csv") and "world" in name.lower():
                csv_url = str(f.get("url"))
                break
        if not csv_url:
            return UsgsFetchResult(
                source_url=meta_url,
                publication_date=USGS_MCS_2025_PUB_DATE,
                retrieved_at=retrieved_at,
                content_hash="",
                rows=[],
                total_csv_rows=0,
                error="ScienceBase item contains no matching World Data CSV file.",
            )

        csv_resp = active.get(csv_url)
        csv_resp.raise_for_status()
        raw_csv = csv_resp.text
        rows, total = parse_usgs_mcs_csv(raw_csv, strategic_only=strategic_only)
        content_hash = "sha256:" + hashlib.sha256(raw_csv.encode("utf-8")).hexdigest()
        return UsgsFetchResult(
            source_url=csv_url,
            publication_date=USGS_MCS_2025_PUB_DATE,
            retrieved_at=retrieved_at,
            content_hash=content_hash,
            rows=rows,
            total_csv_rows=total,
        )
    except httpx.HTTPError as exc:
        return UsgsFetchResult(
            source_url=meta_url,
            publication_date=USGS_MCS_2025_PUB_DATE,
            retrieved_at=retrieved_at,
            content_hash="",
            rows=[],
            total_csv_rows=0,
            error=f"USGS ScienceBase request failed: {exc}",
        )
    finally:
        if owns_client:
            active.close()
