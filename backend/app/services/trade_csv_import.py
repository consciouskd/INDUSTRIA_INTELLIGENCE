"""Validated manual CSV importer for India Tradestat & DGCI&S official exports."""

from __future__ import annotations

import csv
import hashlib
import io
import re
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.entities import AuditEventORM
from app.schemas.domain import (
    SourceRecordSchema,
    TradeCsvImportRequest,
    TradeCsvImportResponse,
    TradeObservationSchema,
)
from app.services.hs_catalog import lookup_catalog_spec
from app.services.normalization import (
    compute_unit_value_usd_per_t,
    normalize_quantity_to_tonnes,
    normalize_usd_to_inr_crore,
)
from app.services.source_registry import record_external_sync_run
from app.services.trade_store import _upsert_source, _upsert_trade_observation


def _normalize_header(h: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", h.strip().casefold()).strip("_")


def _parse_float(raw: str | None, field_name: str, row_num: int) -> float | None:
    if raw is None or not raw.strip():
        return None
    cleaned = raw.strip().replace(",", "")
    if cleaned.casefold() in {"na", "n/a", "null", "none", "-", "unknown"}:
        return None
    try:
        return float(cleaned)
    except ValueError as exc:
        raise ValueError(
            f"Row {row_num}: invalid numeric value '{raw}' for '{field_name}'."
        ) from exc


def import_official_trade_csv(
    db: Session,
    payload: TradeCsvImportRequest,
) -> TradeCsvImportResponse:
    """Validate and persist a Tradestat/DGCI&S CSV export atomically without fabrication."""
    now = datetime.now(UTC)
    reader = csv.DictReader(io.StringIO(payload.csv_content.strip()))
    if not reader.fieldnames:
        raise ValueError("CSV must contain a header row.")

    norm_headers = {_normalize_header(h): h for h in reader.fieldnames if h}
    required_any_hs = ("hs_code", "hscode", "hs", "cmd_code", "commodity_code")
    hs_col = next((norm_headers[k] for k in required_any_hs if k in norm_headers), None)
    period_col = next(
        (norm_headers[k] for k in ("period", "year", "month") if k in norm_headers),
        None,
    )
    partner_col = next(
        (norm_headers[k] for k in ("partner", "country", "origin_country") if k in norm_headers),
        None,
    )
    if not hs_col or not period_col or not partner_col:
        raise ValueError(
            "CSV requires columns matching hs_code, period, and partner/origin_country."
        )

    content_hash = f"sha256:{hashlib.sha256(payload.csv_content.encode('utf-8')).hexdigest()}"
    authority_label = (
        "Department of Commerce Tradestat"
        if payload.source_authority == "tradestat"
        else "DGCI&S Foreign Trade Portal"
    )
    src_key = (
        "src-reg-tradestat" if payload.source_authority == "tradestat" else "src-reg-dgcis"
    )
    source_id = f"src-csv-{payload.source_authority}-{content_hash[7:15]}"
    source_record = SourceRecordSchema(
        source_id=source_id,
        canonical_url=f"{payload.source_url}#sha256={content_hash[7:19]}",
        title=f"Official Manual Export ({authority_label}): {payload.file_name}",
        publisher=authority_label,
        source_type="official_manual_import",
        cadence="monthly",
        publication_date=payload.publication_date,
        retrieved_at=now,
        content_hash=content_hash,
        license_notes=(
            f"User-supplied official {authority_label} export; NOT API-verified."
        ),
        quality_tier="primary_official",
        limitations="Manual table export; verify HS 8-digit revision and units against original.",
        access_mechanism="manual_import",
        license_classification="restricted_portal",
        last_sync_status="completed",
    )

    imported: list[TradeObservationSchema] = []
    warnings: list[str] = []

    for idx, raw_row in enumerate(reader, start=2):
        raw_hs = (raw_row.get(hs_col) or "").strip()
        hs_digits = "".join(ch for ch in raw_hs if ch.isdigit())
        if len(hs_digits) < 6:
            raise ValueError(f"Row {idx}: invalid HS code '{raw_hs}' (must have >=6 digits).")
        hs8 = hs_digits.ljust(8, "0") if len(hs_digits) == 6 else hs_digits[:8]

        period = (raw_row.get(period_col) or "").strip()
        partner = (raw_row.get(partner_col) or "").strip()
        if not period or not partner:
            raise ValueError(f"Row {idx}: period and partner cannot be empty.")

        flow_raw = (
            raw_row.get(norm_headers.get("flow", ""))
            or raw_row.get(norm_headers.get("flow_direction", ""))
            or "import"
        ).strip().casefold()
        if flow_raw in {"m", "import", "imports"}:
            flow_dir = "import"
        elif flow_raw in {"x", "export", "exports"}:
            flow_dir = "export"
        else:
            raise ValueError(f"Row {idx}: unsupported flow '{flow_raw}' (expected import/export).")

        freq_raw = (raw_row.get(norm_headers.get("frequency", "")) or "").strip().casefold()
        is_monthly_period = len(period) == 6 and period.isdigit()
        freq = "monthly" if (freq_raw == "monthly" or is_monthly_period) else "annual"

        val_usd = _parse_float(
            raw_row.get(norm_headers.get("value_usd", ""))
            or raw_row.get(norm_headers.get("import_value_usd", "")),
            "value_usd",
            idx,
        )
        val_inr_cr = _parse_float(
            raw_row.get(norm_headers.get("value_inr_crore", ""))
            or raw_row.get(norm_headers.get("import_value_inr_crore", "")),
            "value_inr_crore",
            idx,
        )
        if val_usd is None and val_inr_cr is None:
            raise ValueError(f"Row {idx}: supply value_usd or value_inr_crore.")

        qty = _parse_float(raw_row.get(norm_headers.get("quantity", "")), "quantity", idx)
        qty_unit = (
            raw_row.get(norm_headers.get("unit", ""))
            or raw_row.get(norm_headers.get("quantity_unit", ""))
            or ""
        ).strip() or None
        norm_q = normalize_quantity_to_tonnes(qty, qty_unit)
        tlog: list[str] = []
        if norm_q.log_entry:
            tlog.append(norm_q.log_entry)

        fx_rate: float | None = payload.fx_rate_usd_inr
        fx_src: str | None = None
        if val_usd is not None and val_inr_cr is None:
            fx_res = normalize_usd_to_inr_crore(
                val_usd,
                period=period,
                explicit_rate=payload.fx_rate_usd_inr,
                explicit_source_id="user_supplied_fx" if payload.fx_rate_usd_inr else None,
            )
            val_inr_cr = fx_res.inr_crore
            fx_rate = fx_res.fx_rate_used
            fx_src = fx_res.fx_source_id
            if fx_res.log_entry:
                tlog.append(fx_res.log_entry)

        uval = compute_unit_value_usd_per_t(val_usd, norm_q.normalized_tonnes)
        spec = lookup_catalog_spec(hs8)
        commodity = (
            (raw_row.get(norm_headers.get("commodity", "")) or "").strip()
            or (spec.commodity_label if spec else f"HS {hs8}")
        )
        is_china = partner.casefold() in {"china", "china prp", "chn"}
        partner_slug = re.sub(r"[^a-z0-9]+", "", partner.casefold())[:10] or "partner"

        imported.append(
            TradeObservationSchema(
                observation_id=f"trd-csv-{hs8}-{period.lower()}-{flow_dir[:3]}-{partner_slug}",
                hs_code=hs8,
                hs_revision="ITC-HS 2022",
                commodity_name=commodity,
                period=period,
                frequency=freq,  # type: ignore[arg-type]
                flow_direction=flow_dir,  # type: ignore[arg-type]
                origin_country=partner,
                is_china=is_china,
                import_value_usd=round(val_usd, 2) if val_usd is not None else None,
                import_value_inr_crore=round(val_inr_cr, 4) if val_inr_cr is not None else None,
                quantity=qty,
                quantity_unit=qty_unit or "unknown",
                normalized_qty_tonnes=norm_q.normalized_tonnes,
                unit_value_usd_per_t=uval,
                fx_rate_used=fx_rate,
                fx_source_id=fx_src,
                access_mechanism="manual_import",
                transformation_log=tlog,
                china_share_pct=None,
                yoy_growth_pct=None,
                policy_levers=list(spec.policy_levers) if spec else [],
                source_id=source_id,
                publication_date=payload.publication_date,
                retrieved_at=now,
                is_illustrative=False,
            )
        )

    if not imported:
        raise ValueError("CSV contains 0 data rows.")

    # Compute China share cleanly when Partner + World or China + RoW rows appear in batch
    by_scope: dict[tuple[str, str, str], list[TradeObservationSchema]] = {}
    for row in imported:
        if not row.origin_country.casefold().startswith("world"):
            by_scope.setdefault((row.hs_code, row.period, row.flow_direction), []).append(row)
    for group in by_scope.values():
        tot = sum(r.import_value_usd or 0.0 for r in group)
        chn = sum(r.import_value_usd or 0.0 for r in group if r.is_china)
        if tot > 0 and chn > 0:
            share = round((chn / tot) * 100.0, 1)
            for r in group:
                r.china_share_pct = share

    try:
        _upsert_source(db, source_record)
        db.flush()
        for obs in imported:
            _upsert_trade_observation(db, obs)
        db.add(
            AuditEventORM(
                event_id=f"aud-csv-{uuid4().hex[:8]}",
                entity_type="trade_csv_import",
                entity_id=source_id,
                action="official_trade_csv_imported",
                actor="human_analyst",
                detail=(
                    f"Imported {len(imported)} manual {authority_label} observations from "
                    f"'{payload.file_name}' (hash={content_hash[:18]})."
                ),
                created_at=now,
            )
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    sync_run = record_external_sync_run(
        db,
        source_key=src_key,
        endpoint_or_file=payload.file_name,
        access_mechanism="manual_import",
        query_params={
            "authority": payload.source_authority,
            "file_name": payload.file_name,
        },
        content_hash=content_hash,
        records_fetched=len(imported),
        records_upserted=len(imported),
        warnings=warnings,
        status="completed",
        started_at=now,
        finished_at=datetime.now(UTC),
    )

    return TradeCsvImportResponse(
        sync_run_id=sync_run.sync_run_id,
        source_id=source_id,
        access_mechanism="manual_import",
        observations_imported=len(imported),
        content_hash=content_hash,
        warnings=warnings,
        imported_observations=imported,
    )
