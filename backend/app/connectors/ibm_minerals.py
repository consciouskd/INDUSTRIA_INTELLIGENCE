"""IBM Indian Minerals Yearbook (IMYB) & National Mineral Inventory (NMI) connector.

Supports controlled ingestion from structured rows, CSV, XLSX, and PDF documents.
Enforces strict 8-stage separation, UNFC E/F/G safeguards (111/121/122 reserves vs.
211-334 resources), Indian FY vs. USGS CY separation, ore vs. contained-metal basis
separation, NULL preservation for missing/suppressed tokens, and manual-review routing
for scanned or malformed PDFs.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from openpyxl import load_workbook
from pypdf import PdfReader

UNFC_RESERVE_CODES = frozenset({"111", "121", "122"})
UNFC_RESOURCE_CODES = frozenset({"211", "221", "222", "331", "332", "333", "334"})
ALL_UNFC_CODES = UNFC_RESERVE_CODES | UNFC_RESOURCE_CODES

VALID_STAGES = frozenset(
    {
        "occurrence",
        "exploration_resource",
        "classified_resource",
        "recoverable_reserve",
        "mine_production",
        "installed_capacity",
        "announced_capacity",
        "commercial_output",
    }
)

STAGE_TO_CATEGORY: dict[str, str] = {
    "occurrence": "indian_mineral_occurrence",
    "exploration_resource": "indian_mineral_resource",
    "classified_resource": "indian_mineral_resource",
    "recoverable_reserve": "indian_mineral_reserve",
    "mine_production": "indian_mine_production",
    "installed_capacity": "indian_processing_capacity",
    "announced_capacity": "indian_announced_capacity",
    "commercial_output": "indian_commercial_output",
}

VALID_BASES = frozenset(
    {"ore_tonnes", "contained_metal_tonnes", "concentrate_tonnes", "unspecified"}
)

_SUPPRESSED_TOKENS = frozenset(
    {"", "w", "withheld", "xx", "na", "n.a.", "n/a", "suppressed", "-", "--", "—", "..."}
)

# Canonical mineral mapping aligned to Agent 6 entity IDs (ent-mat-usgs-<slug>)
_MINERAL_ALIAS_MAP: dict[str, tuple[str, str]] = {
    "lithium": ("lithium", "Lithium"),
    "lithium ore": ("lithium", "Lithium"),
    "cobalt": ("cobalt", "Cobalt"),
    "nickel": ("nickel", "Nickel"),
    "nickel ore": ("nickel", "Nickel"),
    "graphite": ("natural-graphite", "Natural Graphite"),
    "natural graphite": ("natural-graphite", "Natural Graphite"),
    "rare earths": ("rare-earths", "Rare Earths"),
    "rare earth elements": ("rare-earths", "Rare Earths"),
    "monazite": ("rare-earths", "Rare Earths"),
    "copper": ("copper", "Copper"),
    "copper ore": ("copper", "Copper"),
    "copper concentrate": ("copper", "Copper"),
    "bauxite": ("aluminum", "Aluminum / Bauxite"),
    "aluminium": ("aluminum", "Aluminum / Bauxite"),
    "aluminum": ("aluminum", "Aluminum / Bauxite"),
    "quartz": ("silicon", "Silicon / Quartz"),
    "quartzite": ("silicon", "Silicon / Quartz"),
    "silica sand": ("silicon", "Silicon / Quartz"),
    "silicon": ("silicon", "Silicon / Quartz"),
    "ferro-silicon": ("silicon", "Silicon / Quartz"),
    "silver": ("silver", "Silver"),
    "tungsten": ("tungsten", "Tungsten"),
    "tungsten ore": ("tungsten", "Tungsten"),
    "vanadium": ("vanadium", "Vanadium"),
    "manganese": ("manganese", "Manganese"),
    "manganese ore": ("manganese", "Manganese"),
}

_UNIT_MULTIPLIERS: dict[str, float] = {
    "t": 1.0,
    "tonne": 1.0,
    "tonnes": 1.0,
    "metric ton": 1.0,
    "metric tons": 1.0,
    "metric tonne": 1.0,
    "metric tonnes": 1.0,
    "'000 t": 1_000.0,
    "'000 tonnes": 1_000.0,
    "000 t": 1_000.0,
    "000 tonnes": 1_000.0,
    "thousand tonnes": 1_000.0,
    "thousand metric tons": 1_000.0,
    "million tonnes": 1_000_000.0,
    "million metric tons": 1_000_000.0,
    "mt": 1_000_000.0,
    "kg": 0.001,
    "kilogram": 0.001,
    "kilograms": 0.001,
}


@dataclass(frozen=True)
class ParsedPeriod:
    normalized_period: str
    raw_period: str
    period_type: str  # "indian_fiscal_year" | "nmi_inventory_date" | "ambiguous"
    as_on_date: date | None
    warning: str | None = None


@dataclass(frozen=True)
class ParsedNumericValue:
    numeric_value: float | None
    normalized_value_tonnes: float | None
    normalized_unit: str | None
    raw_value_text: str
    raw_unit: str | None
    is_estimated: bool
    is_suppressed_or_missing: bool
    suppression_flag: str | None
    warning: str | None = None


@dataclass(frozen=True)
class IbmNormalizedRecord:
    source_key: str
    mineral_slug: str
    mineral_label: str
    entity_id: str
    stage: str
    category: str
    claim_type: str
    geography: str
    period: str
    raw_period: str
    period_type: str
    as_on_date: date | None
    material_basis: str
    unfc_code: str | None
    unfc_e: str | None
    unfc_f: str | None
    unfc_g: str | None
    raw_value_text: str
    raw_unit: str | None
    normalized_value_tonnes: float | None
    normalized_unit: str | None
    page_number: int | None
    table_identifier: str | None
    extraction_method: str
    manual_review_required: bool
    warnings: list[str] = field(default_factory=list)


@dataclass
class IbmExtractionBundle:
    source_key: str
    document_title: str
    source_url: str
    publication_year: int | None
    extraction_method: str
    content_hash: str
    records: list[IbmNormalizedRecord]
    warnings: list[str]
    rejected_rows: list[dict[str, Any]]
    extraction_status: str  # "completed" | "partial" | "manual_review_required" | "failed"


def resolve_ibm_mineral(raw_mineral: str) -> tuple[str, str, str] | None:
    """Resolve an IBM mineral name to (slug, label, canonical_entity_id) or None if ambiguous."""
    cleaned = re.sub(r"\s+", " ", (raw_mineral or "").strip().casefold())
    if not cleaned:
        return None
    hit = _MINERAL_ALIAS_MAP.get(cleaned)
    if hit is None:
        return None
    slug, label = hit
    return slug, label, f"ent-mat-usgs-{slug}"


def parse_indian_reporting_period(raw_period: str) -> ParsedPeriod:
    """Parse Indian FY (FY2023-24 / 2023-24) or NMI as-on dates without conflating with CY."""
    raw = (raw_period or "").strip()
    if not raw:
        return ParsedPeriod(
            normalized_period="unknown",
            raw_period=raw,
            period_type="ambiguous",
            as_on_date=None,
            warning="Missing reporting period.",
        )

    # Reject CY-prefixed period on Indian IBM data to prevent CY/FY mixing
    if re.match(r"^CY\s*\d{4}$", raw, re.I):
        return ParsedPeriod(
            normalized_period=raw.upper(),
            raw_period=raw,
            period_type="ambiguous",
            as_on_date=None,
            warning=(
                f"Calendar-year label '{raw}' supplied for IBM Indian data; "
                "requires explicit Indian FY or NMI as-on date verification."
            ),
        )

    # NMI as-on date: e.g. "as on 01.04.2020", "01.04.2020", "2020-04-01"
    m_dmy = re.search(r"(\d{2})[./-](\d{2})[./-](\d{4})", raw)
    if m_dmy:
        dd, mm, yyyy = int(m_dmy.group(1)), int(m_dmy.group(2)), int(m_dmy.group(3))
        try:
            d_obj = date(yyyy, mm, dd)
            return ParsedPeriod(
                normalized_period=f"as_on_{d_obj.isoformat()}",
                raw_period=raw,
                period_type="nmi_inventory_date",
                as_on_date=d_obj,
            )
        except ValueError:
            pass

    m_iso = re.search(r"(\d{4})-(\d{2})-(\d{2})", raw)
    if m_iso:
        yyyy, mm, dd = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
        try:
            d_obj = date(yyyy, mm, dd)
            return ParsedPeriod(
                normalized_period=f"as_on_{d_obj.isoformat()}",
                raw_period=raw,
                period_type="nmi_inventory_date",
                as_on_date=d_obj,
            )
        except ValueError:
            pass

    # Indian FY: "FY2023-24", "FY 2023-24", "2023-24", "2023-2024"
    m_fy_full = re.match(r"^(?:FY\s*)?(\d{4})\s*[-/]\s*(\d{2,4})$", raw, re.I)
    if m_fy_full:
        y1 = int(m_fy_full.group(1))
        y2_raw = m_fy_full.group(2)
        y2 = int(y2_raw) if len(y2_raw) == 4 else (y1 // 100) * 100 + int(y2_raw)
        if y2 == y1 + 1:
            return ParsedPeriod(
                normalized_period=f"FY{y1}-{str(y2)[-2:]}",
                raw_period=raw,
                period_type="indian_fiscal_year",
                as_on_date=date(y2, 3, 31),
            )

    # Short FY: "FY24" -> "FY2023-24"
    m_fy_short = re.match(r"^FY\s*(\d{2})$", raw, re.I)
    if m_fy_short:
        y2 = 2000 + int(m_fy_short.group(1))
        y1 = y2 - 1
        return ParsedPeriod(
            normalized_period=f"FY{y1}-{str(y2)[-2:]}",
            raw_period=raw,
            period_type="indian_fiscal_year",
            as_on_date=date(y2, 3, 31),
        )

    return ParsedPeriod(
        normalized_period=raw,
        raw_period=raw,
        period_type="ambiguous",
        as_on_date=None,
        warning=f"Unrecognized Indian reporting period '{raw}'; flagged for manual review.",
    )


def validate_unfc_and_stage(
    *,
    stage: str,
    unfc_code: str | None,
    unfc_e: str | None,
    unfc_f: str | None,
    unfc_g: str | None,
) -> tuple[str, bool, list[str]]:
    """Enforce strict UNFC and 8-stage safeguards; never auto-promote resource to reserve."""
    warnings: list[str] = []
    manual_review = False
    clean_stage = (stage or "").strip().casefold()
    if clean_stage not in VALID_STAGES:
        raise ValueError(f"Invalid mineral stage '{stage}'. Allowed: {sorted(VALID_STAGES)}")

    code = (unfc_code or "").strip() or None
    e_ax = (unfc_e or "").strip().upper() or None
    f_ax = (unfc_f or "").strip().upper() or None
    g_ax = (unfc_g or "").strip().upper() or None

    if code and code not in ALL_UNFC_CODES:
        warnings.append(f"Non-standard UNFC code '{code}'; sent to manual review.")
        manual_review = True

    if clean_stage == "recoverable_reserve":
        if code and code in UNFC_RESOURCE_CODES:
            warnings.append(
                f"UNFC safeguard: code '{code}' is a Remaining Resource, not an economically "
                "recoverable Reserve (111/121/122). Routed to manual review."
            )
            manual_review = True
        elif not code and (e_ax != "E1" or f_ax != "F1" or g_ax in {"G3", "G4"}):
            warnings.append(
                "UNFC safeguard: recoverable_reserve requires explicit UNFC 111/121/122 "
                "or E1+F1+(G1/G2); missing or incompatible axes routed to manual review."
            )
            manual_review = True
    elif clean_stage in {"exploration_resource", "classified_resource"}:
        if code and code in UNFC_RESERVE_CODES:
            warnings.append(
                f"Stage/UNFC mismatch: stage='{clean_stage}' paired with reserve code '{code}'; "
                "routed to manual review."
            )
            manual_review = True

    return clean_stage, manual_review, warnings


def parse_ibm_numeric_and_unit(
    *,
    raw_value: str | int | float | None,
    raw_unit: str | None,
    material_basis: str,
) -> ParsedNumericValue:
    """Parse raw IBM numeric token and normalize valid mass units preserving basis."""
    basis = (material_basis or "unspecified").strip().casefold()
    if basis not in VALID_BASES:
        basis = "unspecified"

    if raw_value is None:
        return ParsedNumericValue(
            numeric_value=None,
            normalized_value_tonnes=None,
            normalized_unit=None,
            raw_value_text="",
            raw_unit=raw_unit,
            is_estimated=False,
            is_suppressed_or_missing=True,
            suppression_flag="missing_NULL",
        )

    raw_text = str(raw_value).strip()
    low = raw_text.casefold()
    if low in _SUPPRESSED_TOKENS:
        flag = "withheld_W" if low in {"w", "withheld"} else "suppressed_or_missing"
        return ParsedNumericValue(
            numeric_value=None,
            normalized_value_tonnes=None,
            normalized_unit=None,
            raw_value_text=raw_text,
            raw_unit=raw_unit,
            is_estimated=False,
            is_suppressed_or_missing=True,
            suppression_flag=flag,
        )

    is_est = bool(
        re.search(r"(?:\(p\)|\(e\)|provisional|estimated|\be\b|\d\s*e$)", low)
    )
    num_clean = re.sub(r"[,()\sepPE]|provisional|estimated", "", raw_text, flags=re.I).strip()
    try:
        val = float(num_clean)
    except ValueError:
        return ParsedNumericValue(
            numeric_value=None,
            normalized_value_tonnes=None,
            normalized_unit=None,
            raw_value_text=raw_text,
            raw_unit=raw_unit,
            is_estimated=is_est,
            is_suppressed_or_missing=True,
            suppression_flag="unparseable_token",
            warning=f"Unparseable numeric token '{raw_text}'; kept NULL for manual review.",
        )

    unit_clean = re.sub(r"\s+", " ", (raw_unit or "").strip().casefold())
    mult = _UNIT_MULTIPLIERS.get(unit_clean)
    if mult is None:
        return ParsedNumericValue(
            numeric_value=val,
            normalized_value_tonnes=None,
            normalized_unit=None,
            raw_value_text=raw_text,
            raw_unit=raw_unit,
            is_estimated=is_est,
            is_suppressed_or_missing=False,
            suppression_flag=None,
            warning=(
                f"Unit '{raw_unit}' cannot be safely normalized to metric tonnes; "
                "raw value and unit preserved without conversion."
            ),
        )

    norm_unit = basis if basis != "unspecified" else "tonnes"
    return ParsedNumericValue(
        numeric_value=val,
        normalized_value_tonnes=round(val * mult, 6),
        normalized_unit=norm_unit,
        raw_value_text=raw_text,
        raw_unit=raw_unit,
        is_estimated=is_est,
        is_suppressed_or_missing=False,
        suppression_flag=None,
    )


def normalize_ibm_row(
    raw_row: dict[str, Any],
    *,
    default_source_key: str,
    extraction_method: str,
) -> tuple[IbmNormalizedRecord | None, dict[str, Any] | None]:
    """Validate and normalize a single structured IBM row."""
    raw_mineral = str(raw_row.get("mineral") or "").strip()
    resolved = resolve_ibm_mineral(raw_mineral)
    if resolved is None:
        return None, {
            "raw_row": raw_row,
            "reason": (
                f"ambiguous_mineral_mapping: '{raw_mineral}' is not a mapped strategic mineral"
            ),
        }
    mineral_slug, mineral_label, entity_id = resolved

    stage_raw = str(raw_row.get("stage") or "mine_production")
    unfc_code = raw_row.get("unfc_code")
    unfc_e = raw_row.get("unfc_e")
    unfc_f = raw_row.get("unfc_f")
    unfc_g = raw_row.get("unfc_g")

    try:
        stage, unfc_manual, unfc_warnings = validate_unfc_and_stage(
            stage=stage_raw,
            unfc_code=str(unfc_code) if unfc_code is not None else None,
            unfc_e=str(unfc_e) if unfc_e is not None else None,
            unfc_f=str(unfc_f) if unfc_f is not None else None,
            unfc_g=str(unfc_g) if unfc_g is not None else None,
        )
    except ValueError as exc:
        return None, {"raw_row": raw_row, "reason": str(exc)}

    period_parsed = parse_indian_reporting_period(str(raw_row.get("reporting_period") or ""))
    basis_raw = str(raw_row.get("material_basis") or "unspecified").strip().casefold()
    if basis_raw not in VALID_BASES:
        basis_raw = "unspecified"

    val_parsed = parse_ibm_numeric_and_unit(
        raw_value=raw_row.get("value"),
        raw_unit=str(raw_row.get("unit") or "").strip() or None,
        material_basis=basis_raw,
    )

    warnings = list(unfc_warnings)
    if period_parsed.warning:
        warnings.append(period_parsed.warning)
    if val_parsed.warning:
        warnings.append(val_parsed.warning)

    manual_review = unfc_manual or period_parsed.period_type == "ambiguous" or bool(
        val_parsed.suppression_flag == "unparseable_token"
    )

    if stage == "announced_capacity":
        claim_type = "company_claim"
    elif val_parsed.is_estimated:
        claim_type = "estimate"
    else:
        claim_type = "official_statistic"

    source_key = str(raw_row.get("source_key") or default_source_key)
    geography = str(raw_row.get("geography") or "India").strip() or "India"
    page_num = raw_row.get("page_number")
    page_int = int(page_num) if page_num is not None and str(page_num).strip() != "" else None
    table_id = str(raw_row.get("table_identifier") or "").strip() or None

    return (
        IbmNormalizedRecord(
            source_key=source_key,
            mineral_slug=mineral_slug,
            mineral_label=mineral_label,
            entity_id=entity_id,
            stage=stage,
            category=STAGE_TO_CATEGORY[stage],
            claim_type=claim_type,
            geography=geography,
            period=period_parsed.normalized_period,
            raw_period=period_parsed.raw_period,
            period_type=period_parsed.period_type,
            as_on_date=period_parsed.as_on_date,
            material_basis=basis_raw,
            unfc_code=str(unfc_code).strip() if unfc_code else None,
            unfc_e=str(unfc_e).strip().upper() if unfc_e else None,
            unfc_f=str(unfc_f).strip().upper() if unfc_f else None,
            unfc_g=str(unfc_g).strip().upper() if unfc_g else None,
            raw_value_text=val_parsed.raw_value_text,
            raw_unit=val_parsed.raw_unit,
            normalized_value_tonnes=val_parsed.normalized_value_tonnes,
            normalized_unit=val_parsed.normalized_unit,
            page_number=page_int,
            table_identifier=table_id,
            extraction_method=extraction_method,
            manual_review_required=manual_review,
            warnings=warnings,
        ),
        None,
    )


def parse_ibm_csv_text(
    *,
    csv_text: str,
    source_key: str,
    document_title: str,
    source_url: str,
    publication_year: int | None,
) -> IbmExtractionBundle:
    """Parse structured CSV export of IBM IMYB/NMI tables."""
    content_hash = f"sha256:{hashlib.sha256(csv_text.encode('utf-8')).hexdigest()}"
    reader = csv.DictReader(io.StringIO(csv_text))
    records: list[IbmNormalizedRecord] = []
    rejected: list[dict[str, Any]] = []
    warnings: list[str] = []

    for idx, row in enumerate(reader, start=1):
        row_copy = dict(row)
        row_copy.setdefault("table_identifier", f"CSV Row {idx}")
        norm, err = normalize_ibm_row(
            row_copy,
            default_source_key=source_key,
            extraction_method="csv_structured",
        )
        if err is not None:
            rejected.append(err)
            warnings.append(f"Row {idx} rejected: {err['reason']}")
        elif norm is not None:
            records.append(norm)
            warnings.extend(norm.warnings)

    status = "completed"
    if not records and rejected:
        status = "failed"
    elif rejected or any(r.manual_review_required for r in records):
        status = "partial"

    return IbmExtractionBundle(
        source_key=source_key,
        document_title=document_title,
        source_url=source_url,
        publication_year=publication_year,
        extraction_method="csv_structured",
        content_hash=content_hash,
        records=records,
        warnings=list(dict.fromkeys(warnings)),
        rejected_rows=rejected,
        extraction_status=status,
    )


def parse_ibm_xlsx_bytes(
    *,
    xlsx_bytes: bytes,
    source_key: str,
    document_title: str,
    source_url: str,
    publication_year: int | None,
) -> IbmExtractionBundle:
    """Parse structured XLSX workbook of IBM IMYB/NMI tables."""
    content_hash = f"sha256:{hashlib.sha256(xlsx_bytes).hexdigest()}"
    wb = load_workbook(io.BytesIO(xlsx_bytes), data_only=True, read_only=True)
    records: list[IbmNormalizedRecord] = []
    rejected: list[dict[str, Any]] = []
    warnings: list[str] = []

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        rows_iter = ws.iter_rows(values_only=True)
        try:
            headers = [str(h or "").strip() for h in next(rows_iter)]
        except StopIteration:
            continue
        for row_idx, values in enumerate(rows_iter, start=2):
            if not any(v is not None and str(v).strip() != "" for v in values):
                continue
            row_dict = dict(zip(headers, values, strict=False))
            row_dict.setdefault("table_identifier", f"{sheet_name}!Row{row_idx}")
            norm, err = normalize_ibm_row(
                row_dict,
                default_source_key=source_key,
                extraction_method="xlsx_structured",
            )
            if err is not None:
                rejected.append(err)
                warnings.append(f"{sheet_name}!Row{row_idx} rejected: {err['reason']}")
            elif norm is not None:
                records.append(norm)
                warnings.extend(norm.warnings)

    wb.close()
    status = "completed"
    if not records and rejected:
        status = "failed"
    elif rejected or any(r.manual_review_required for r in records):
        status = "partial"

    return IbmExtractionBundle(
        source_key=source_key,
        document_title=document_title,
        source_url=source_url,
        publication_year=publication_year,
        extraction_method="xlsx_structured",
        content_hash=content_hash,
        records=records,
        warnings=list(dict.fromkeys(warnings)),
        rejected_rows=rejected,
        extraction_status=status,
    )


def extract_ibm_pdf_bytes(
    *,
    pdf_bytes: bytes,
    source_key: str,
    document_title: str,
    source_url: str,
    publication_year: int | None,
) -> IbmExtractionBundle:
    """Extract structured pipe/tabular lines from an IBM PDF; scanned PDFs go to review."""
    content_hash = f"sha256:{hashlib.sha256(pdf_bytes).hexdigest()}"
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
    except Exception as exc:
        return IbmExtractionBundle(
            source_key=source_key,
            document_title=document_title,
            source_url=source_url,
            publication_year=publication_year,
            extraction_method="pdf_text_parse",
            content_hash=content_hash,
            records=[],
            warnings=[
                f"Malformed PDF could not be parsed ({type(exc).__name__}); "
                "manual review required."
            ],
            rejected_rows=[{"reason": "malformed_pdf", "detail": str(exc)}],
            extraction_status="manual_review_required",
        )

    page_texts: list[tuple[int, str]] = []
    total_chars = 0
    for idx, page in enumerate(reader.pages, start=1):
        txt = (page.extract_text() or "").strip()
        page_texts.append((idx, txt))
        total_chars += len(txt)

    if not page_texts or (total_chars / max(1, len(page_texts))) < 25:
        return IbmExtractionBundle(
            source_key=source_key,
            document_title=document_title,
            source_url=source_url,
            publication_year=publication_year,
            extraction_method="pdf_text_parse",
            content_hash=content_hash,
            records=[],
            warnings=[
                "Scanned or image-only PDF detected (insufficient extractable text layer); "
                "routed to manual review without inventing figures."
            ],
            rejected_rows=[{"reason": "scanned_pdf_no_text_layer", "pages": len(page_texts)}],
            extraction_status="manual_review_required",
        )

    # Parse pipe-delimited lines:
    # mineral | stage | geography | period | value | unit | basis | unfc | table_id
    records: list[IbmNormalizedRecord] = []
    rejected: list[dict[str, Any]] = []
    warnings: list[str] = []

    for page_num, txt in page_texts:
        for line in txt.splitlines():
            clean = line.strip()
            if "|" not in clean:
                continue
            parts = [p.strip() for p in clean.split("|")]
            if len(parts) < 6 or parts[0].casefold() == "mineral":
                continue
            row_dict = {
                "mineral": parts[0],
                "stage": parts[1],
                "geography": parts[2],
                "reporting_period": parts[3],
                "value": parts[4],
                "unit": parts[5],
                "material_basis": parts[6] if len(parts) > 6 else "unspecified",
                "unfc_code": parts[7] if len(parts) > 7 and parts[7] else None,
                "table_identifier": (
                    parts[8] if len(parts) > 8 and parts[8] else f"PDF Page {page_num}"
                ),
                "page_number": page_num,
            }
            norm, err = normalize_ibm_row(
                row_dict,
                default_source_key=source_key,
                extraction_method="pdf_text_parse",
            )
            if err is not None:
                rejected.append(err)
                warnings.append(f"PDF p.{page_num} rejected: {err['reason']}")
            elif norm is not None:
                records.append(norm)
                warnings.extend(norm.warnings)

    if not records and not rejected:
        return IbmExtractionBundle(
            source_key=source_key,
            document_title=document_title,
            source_url=source_url,
            publication_year=publication_year,
            extraction_method="pdf_text_parse",
            content_hash=content_hash,
            records=[],
            warnings=[
                "PDF text extracted but no structured IBM mineral table rows matched; "
                "routed to manual review."
            ],
            rejected_rows=[{"reason": "unrecognized_pdf_table_layout", "pages": len(page_texts)}],
            extraction_status="manual_review_required",
        )

    status = "completed"
    if not records and rejected:
        status = "failed"
    elif rejected or any(r.manual_review_required for r in records):
        status = "partial"

    return IbmExtractionBundle(
        source_key=source_key,
        document_title=document_title,
        source_url=source_url,
        publication_year=publication_year,
        extraction_method="pdf_text_parse",
        content_hash=content_hash,
        records=records,
        warnings=list(dict.fromkeys(warnings)),
        rejected_rows=rejected,
        extraction_status=status,
    )
