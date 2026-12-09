"""Canonical External Source Registry, HS Catalog sync & retrieval telemetry persistence."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import ExternalSourceRegistryORM, ExternalSyncRunORM, HsConcordanceORM
from app.schemas.domain import (
    Cadence,
    ExternalSourceRegistrySchema,
    ExternalSyncRunSchema,
    HsConcordanceItemSchema,
)
from app.services.hs_catalog import STRATEGIC_HS_CATALOG
from app.services.validation import compute_freshness_state

_DEFAULT_REGISTRY_SPECS: tuple[dict[str, Any], ...] = (
    {
        "source_key": "src-reg-un-comtrade",
        "display_name": "UN Comtrade API v1 (Annual C/A/HS & Monthly C/M/HS)",
        "domain": "trade",
        "authority": "United Nations Statistics Division",
        "base_url": "https://comtradeapi.un.org/data/v1/get/C/A/HS",
        "access_mechanism": "official_api",
        "license_classification": "free_key_required",
        "auth_env_var": "UN_COMTRADE_SUBSCRIPTION_KEY",
        "cadence": "monthly",
        "rate_limit_spec": "1 req/sec, 500 req/day, 100k rows/call (Preview: 500 rows/call)",
        "access_restriction_note": (
            "Free developer subscription key required for full 100k rows/call Data API; "
            "Public Preview endpoint works keyless at 500 rows/call."
        ),
    },
    {
        "source_key": "src-reg-tradestat",
        "display_name": "India Tradestat (Department of Commerce EXIM Databank)",
        "domain": "trade",
        "authority": "Ministry of Commerce & Industry, Govt. of India",
        "base_url": "https://tradestat.commerce.gov.in/",
        "access_mechanism": "manual_import",
        "license_classification": "restricted_portal",
        "auth_env_var": None,
        "cadence": "monthly",
        "rate_limit_spec": "No public REST API; interactive web table export only",
        "access_restriction_note": (
            "Interactive web UI only; automated scraping prohibited. Upload downloaded CSV/Excel "
            "exports cleanly via CSV importer (tagged access_mechanism='manual_import')."
        ),
    },
    {
        "source_key": "src-reg-dgcis",
        "display_name": "DGCI&S Foreign Trade Data Dissemination Portal",
        "domain": "trade",
        "authority": "Directorate General of Commercial Intelligence & Statistics, Kolkata",
        "base_url": "https://ftddp.dgciskol.gov.in/",
        "access_mechanism": "manual_import",
        "license_classification": "restricted_portal",
        "auth_env_var": None,
        "cadence": "monthly",
        "rate_limit_spec": "Per-record paid query portal; no open API",
        "access_restriction_note": (
            "Authenticated query & per-record fee portal; import user-licensed CSV/Excel exports "
            "explicitly without automated portal scraping."
        ),
    },
    {
        "source_key": "src-reg-rbi-fx",
        "display_name": "RBI / FBIL USD-INR Reference Exchange Rates",
        "domain": "fx",
        "authority": "Reserve Bank of India / FBIL",
        "base_url": "https://www.fbil.org.in/",
        "access_mechanism": "official_download",
        "license_classification": "open_public",
        "auth_env_var": None,
        "cadence": "monthly",
        "rate_limit_spec": "Public period reference rates",
        "access_restriction_note": (
            "Period average reference FX rates used transparently alongside immutable USD amounts."
        ),
    },
    {
        "source_key": "src-reg-usgs-mcs",
        "display_name": "USGS Mineral Commodity Summaries (MCS 2025 World Data)",
        "domain": "minerals",
        "authority": "U.S. Geological Survey (National Minerals Information Center)",
        "base_url": "https://www.sciencebase.gov/catalog/item/6798fd34d34ea8c18376e8ee",
        "access_mechanism": "official_download",
        "license_classification": "open_public",
        "auth_env_var": None,
        "cadence": "annual",
        "rate_limit_spec": "Public ScienceBase CSV data release; no API key required",
        "access_restriction_note": (
            "Preserves W (withheld), XX (not applicable), NA, and e (estimated) tokens; "
            "withheld cells stay NULL and never default to zero."
        ),
    },
    {
        "source_key": "src-reg-ibm-myb",
        "display_name": "IBM Indian Minerals Yearbook (IMYB)",
        "domain": "minerals",
        "authority": "Indian Bureau of Mines, Ministry of Mines, Govt. of India",
        "base_url": "https://ibm.gov.in/IBMPortal/pages/Indian_Minerals_Yearbook",
        "access_mechanism": "document_parse",
        "license_classification": "open_public",
        "auth_env_var": None,
        "cadence": "annual",
        "rate_limit_spec": "Public PDF volumes (Vol. I–III) behind portal disclaimer; no API",
        "access_restriction_note": (
            "IMPORT_BASED: Official IMYB PDFs (FY reporting, ~12-18 mo lag). Preserve page/table "
            "provenance, FY period, ore vs. contained-metal basis, and send scanned/low-confidence "
            "extractions to manual review."
        ),
    },
    {
        "source_key": "src-reg-ibm-nmi",
        "display_name": "IBM National Mineral Inventory (NMI — UNFC)",
        "domain": "minerals",
        "authority": "Indian Bureau of Mines, Ministry of Mines, Govt. of India",
        "base_url": "https://ibm.gov.in/IBMPortal/pages/national_mineral_inventory_details",
        "access_mechanism": "document_parse",
        "license_classification": "open_public",
        "auth_env_var": None,
        "cadence": "annual",
        "rate_limit_spec": "Quinquennial baseline PDFs (as on 01.04.2020) & IMYB UNFC tables",
        "access_restriction_note": (
            "IMPORT_BASED: Quinquennial UNFC inventory (111/121/122 Reserves vs. 211-334 "
            "Remaining Resources). Never equate G1/G2 resources with reserves without E1+F1."
        ),
    },
    {
        "source_key": "src-reg-minmines-ncmm",
        "display_name": "Ministry of Mines — NCMM & Critical Mineral Auctions",
        "domain": "policy",
        "authority": "Ministry of Mines, Govt. of India",
        "base_url": "https://mines.gov.in/",
        "access_mechanism": "document_parse",
        "license_classification": "open_public",
        "auth_env_var": None,
        "cadence": "monthly",
        "rate_limit_spec": "Public NCMM PDFs, NIT auction tranches & PIB releases; no REST API",
        "access_restriction_note": (
            "IMPORT_BASED: Distinguishes Composite Licence (CL, G3/G4 exploration) from Mining "
            "Lease (ML); all parsed notices & auction blocks enter at needs_validation."
        ),
    },
    {
        "source_key": "src-reg-kabil",
        "display_name": "KABIL (Khanij Bidesh India Ltd.) Overseas Mineral Disclosures",
        "domain": "minerals",
        "authority": "Khanij Bidesh India Ltd. (NALCO / HCL / MECL JV)",
        "base_url": "https://kabilindia.in/",
        "access_mechanism": "document_parse",
        "license_classification": "open_public",
        "auth_env_var": None,
        "cadence": "monthly",
        "rate_limit_spec": "Public press releases, MoUs & PIB dispatches; no machine API",
        "access_restriction_note": (
            "IMPORT_BASED: Overseas brine/mineral MoUs and exploration commitments are gated at "
            "needs_validation and never treated as operating commercial production."
        ),
    },
    {
        "source_key": "src-reg-gsi-ngdr",
        "display_name": "GSI — National Geoscience Data Repository (NGDR / MERT)",
        "domain": "minerals",
        "authority": "Geological Survey of India & BISAG-N, Ministry of Mines",
        "base_url": "https://ngdr.gsi.gov.in/",
        "access_mechanism": "manual_import",
        "license_classification": "restricted_portal",
        "auth_env_var": None,
        "cadence": "monthly",
        "rate_limit_spec": "Map layers open; MERT/GIS downloads require registration + OTP login",
        "access_restriction_note": (
            "IMPORT_BASED (manual_import only): Never bypass NGDR OTP authentication or scrape "
            "portal APIs. Import user-downloaded MERT exploration summaries (G4-G1 resources only)."
        ),
    },
    {
        "source_key": "src-reg-cpcb-epr",
        "display_name": "CPCB Battery & E-Waste EPR Compliance Portals",
        "domain": "policy",
        "authority": "Central Pollution Control Board (MoEFCC)",
        "base_url": "https://eprbattery.cpcb.gov.in/",
        "access_mechanism": "document_parse",
        "license_classification": "restricted_portal",
        "auth_env_var": None,
        "cadence": "monthly",
        "rate_limit_spec": (
            "Transactional portal OTP/CAPTCHA-gated; annual PDFs open on cpcb.nic.in"
        ),
        "access_restriction_note": (
            "Do not scrape OTP/CAPTCHA-protected internal XHR APIs. Ingest official CPCB PDFs "
            "or manually verified public dashboard figures only."
        ),
    },
    {
        "source_key": "src-reg-mnre-almm",
        "display_name": "MNRE Approved List of Models & Manufacturers (ALMM)",
        "domain": "policy",
        "authority": "Ministry of New & Renewable Energy, Govt. of India",
        "base_url": "https://mnre.gov.in/",
        "access_mechanism": "document_parse",
        "license_classification": "open_public",
        "auth_env_var": None,
        "cadence": "monthly",
        "rate_limit_spec": "Downloadable ministerial PDF/Excel notifications; no REST API",
        "access_restriction_note": (
            "Official public notifications parsed deterministically and queued for "
            "human validation."
        ),
    },
    {
        "source_key": "src-reg-mhi-pli-acc",
        "display_name": "MHI PLI Scheme for Advanced Chemistry Cell (ACC)",
        "domain": "policy",
        "authority": "Ministry of Heavy Industries, Govt. of India",
        "base_url": "https://heavyindustries.gov.in/",
        "access_mechanism": "document_parse",
        "license_classification": "open_public",
        "auth_env_var": None,
        "cadence": "monthly",
        "rate_limit_spec": "Public gazettes, RFPs & PIB releases; no REST API",
        "access_restriction_note": (
            "GWh allocations & milestones parsed from official notices without inventing progress."
        ),
    },
    {
        "source_key": "src-reg-cbic-tariff",
        "display_name": "CBIC Customs Tariff & ADD/CVD Notifications",
        "domain": "policy",
        "authority": "Central Board of Indirect Taxes & Customs, Govt. of India",
        "base_url": "https://taxinformation.cbic.gov.in/",
        "access_mechanism": "document_parse",
        "license_classification": "open_public",
        "auth_env_var": None,
        "cadence": "weekly",
        "rate_limit_spec": "Official HTML/PDF notifications; no open REST API",
        "access_restriction_note": (
            "Duty rates (BCD/SWS/ADD/CVD) preserve notification number and effective date."
        ),
    },
    {
        "source_key": "src-reg-bis-qco",
        "display_name": "BIS Compulsory Certification & Quality Control Orders (QCOs)",
        "domain": "policy",
        "authority": "Bureau of Indian Standards",
        "base_url": "https://www.bis.gov.in/product-certification/products-under-compulsory-certification/",
        "access_mechanism": "document_parse",
        "license_classification": "open_public",
        "auth_env_var": None,
        "cadence": "weekly",
        "rate_limit_spec": "Official web tables & Gazette PDFs; no REST API",
        "access_restriction_note": (
            "Mandatory IS codes & enforcement dates extracted with explicit review status."
        ),
    },
    {
        "source_key": "src-reg-openalex",
        "display_name": "OpenAlex Scholarly Works Index",
        "domain": "research",
        "authority": "OurResearch (OpenAlex)",
        "base_url": "https://api.openalex.org/works",
        "access_mechanism": "official_api",
        "license_classification": "open_public",
        "auth_env_var": "OPENALEX_API_KEY",
        "cadence": "weekly",
        "rate_limit_spec": "10 req/s keyless (basic paging); 30 req/s & cursor=* with free API key",
        "access_restriction_note": (
            "CC0 bibliographic index; full-text PDF yields require human/literature verification."
        ),
    },
    {
        "source_key": "src-reg-epo-ops",
        "display_name": "EPO Open Patent Services (OPS) & USPTO Patent Metadata",
        "domain": "patents",
        "authority": "European Patent Office / USPTO",
        "base_url": "https://ops.epo.org/3.2/rest-services",
        "access_mechanism": "official_api",
        "license_classification": "free_key_required",
        "auth_env_var": "EPO_OPS_KEY",
        "cadence": "weekly",
        "rate_limit_spec": (
            "Fair-use OAuth2 limits (~10 searches/min); IPO India remains manual-only"
        ),
        "access_restriction_note": (
            "Indian Patent Office (inPASS) is CAPTCHA-gated and stays manual-upload only."
        ),
    },
    {
        "source_key": "src-reg-bse-nse",
        "display_name": "BSE / NSE Public Corporate Filings (MCA21 Manual Only)",
        "domain": "companies",
        "authority": "BSE India / NSE / MCA Public Disclosures",
        "base_url": "https://www.bseindia.com/",
        "access_mechanism": "document_parse",
        "license_classification": "open_public",
        "auth_env_var": None,
        "cadence": "monthly",
        "rate_limit_spec": "Public annual reports/investor releases; MCA21 CAPTCHA/paid-gated",
        "access_restriction_note": (
            "Never bypass MCA21 CAPTCHA or invoke commercial KYC gateways; "
            "unlisted CINs manual only."
        ),
    },
)


def _is_auth_env_configured(env_var: str | None) -> bool:
    if not env_var:
        return True
    if os.getenv(env_var, "").strip():
        return True
    settings = get_settings()
    secret_map = {
        "UN_COMTRADE_SUBSCRIPTION_KEY": settings.un_comtrade_subscription_key,
        "OPENALEX_API_KEY": settings.openalex_api_key,
        "EPO_OPS_KEY": settings.epo_ops_key,
        "PATENTSVIEW_API_KEY": settings.patentsview_api_key,
    }
    secret = secret_map.get(env_var)
    return bool(secret and secret.get_secret_value().strip())


def ensure_registry_and_catalog_seeded(db: Session) -> None:
    """Idempotently ensure External Source Registry and HS Concordance Catalog exist in DB."""
    now = datetime.now(UTC)
    existing_keys = {
        row[0] for row in db.query(ExternalSourceRegistryORM.source_key).all()
    }
    changed = False
    for spec in _DEFAULT_REGISTRY_SPECS:
        if spec["source_key"] in existing_keys:
            continue
        db.add(
            ExternalSourceRegistryORM(
                source_key=spec["source_key"],
                display_name=spec["display_name"],
                domain=spec["domain"],
                authority=spec["authority"],
                base_url=spec["base_url"],
                access_mechanism=spec["access_mechanism"],
                license_classification=spec["license_classification"],
                auth_env_var=spec["auth_env_var"],
                cadence=spec["cadence"],
                rate_limit_spec=spec["rate_limit_spec"],
                access_restriction_note=spec["access_restriction_note"],
                is_enabled=True,
                last_sync_at=None,
                last_sync_status="never_run",
                last_sync_summary="Registered; awaiting explicit sync or import.",
                cursor_state_json={},
                updated_at=now,
            )
        )
        changed = True

    existing_hs = {row[0] for row in db.query(HsConcordanceORM.hs_code_8).all()}
    for item in STRATEGIC_HS_CATALOG:
        if item.hs_code_8 in existing_hs:
            continue
        db.add(
            HsConcordanceORM(
                hs_code_8=item.hs_code_8,
                hs6_code=item.hs6_code,
                sector_vertical=item.sector_vertical,
                commodity_label=item.commodity_label,
                hs2022_code=item.hs2022_code,
                hs2017_code=item.hs2017_code,
                hs2012_code=item.hs2012_code,
                split_merge_flag=item.split_merge_flag,
                concordance_note=item.concordance_note,
                application_label=item.application_label,
                buyer_sector_label=item.buyer_sector_label,
                policy_levers_json=list(item.policy_levers),
                opportunity_id=item.opportunity_id,
                is_active=True,
            )
        )
        changed = True

    if changed:
        db.commit()


def record_external_sync_run(
    db: Session,
    *,
    source_key: str,
    endpoint_or_file: str,
    access_mechanism: str,
    query_params: dict[str, str],
    content_hash: str,
    records_fetched: int,
    records_upserted: int,
    warnings: list[str],
    status: str,
    error_message: str | None = None,
    cursor_updates: dict[str, str] | None = None,
    started_at: datetime | None = None,
    finished_at: datetime | None = None,
) -> ExternalSyncRunSchema:
    """Persist an auditable external retrieval run and update registry sync status."""
    ensure_registry_and_catalog_seeded(db)
    start = started_at or datetime.now(UTC)
    finish = finished_at or datetime.now(UTC)
    sync_run_id = f"sync-{uuid4().hex[:10]}"

    reg = db.get(ExternalSourceRegistryORM, source_key)
    if reg is not None:
        reg.last_sync_at = finish
        reg.last_sync_status = status
        reg.last_sync_summary = (
            f"{status}: fetched={records_fetched}, upserted={records_upserted} "
            f"via {access_mechanism}"
        )
        if cursor_updates:
            merged_cursor = dict(reg.cursor_state_json or {})
            merged_cursor.update(cursor_updates)
            reg.cursor_state_json = merged_cursor
        reg.updated_at = finish

    run_orm = ExternalSyncRunORM(
        sync_run_id=sync_run_id,
        source_key=source_key,
        endpoint_or_file=endpoint_or_file,
        access_mechanism=access_mechanism,
        query_params_json=query_params,
        content_hash=content_hash,
        records_fetched=records_fetched,
        records_upserted=records_upserted,
        warnings_json=warnings,
        status=status,
        error_message=error_message,
        started_at=start,
        finished_at=finish,
    )
    db.add(run_orm)
    db.commit()

    return ExternalSyncRunSchema(
        sync_run_id=sync_run_id,
        source_key=source_key,
        endpoint_or_file=endpoint_or_file,
        access_mechanism=access_mechanism,
        query_params={str(k): str(v) for k, v in query_params.items()},
        content_hash=content_hash,
        records_fetched=records_fetched,
        records_upserted=records_upserted,
        warnings=list(warnings),
        status=status,
        error_message=error_message,
        started_at=start,
        finished_at=finish,
    )


def list_external_source_registry(
    db: Session,
    domain: str | None = None,
) -> list[ExternalSourceRegistrySchema]:
    """Return external source governance catalog with live freshness & auth status."""
    ensure_registry_and_catalog_seeded(db)
    now = datetime.now(UTC)
    query = db.query(ExternalSourceRegistryORM)
    if domain and domain != "all":
        query = query.filter(ExternalSourceRegistryORM.domain == domain)
    rows = query.order_by(
        ExternalSourceRegistryORM.domain.asc(), ExternalSourceRegistryORM.source_key.asc()
    ).all()

    results: list[ExternalSourceRegistrySchema] = []
    for row in rows:
        cadence: Cadence = row.cadence  # type: ignore[assignment]
        freshness = compute_freshness_state(row.last_sync_at, cadence, now=now)
        results.append(
            ExternalSourceRegistrySchema(
                source_key=row.source_key,
                display_name=row.display_name,
                domain=row.domain,
                authority=row.authority,
                base_url=row.base_url,
                access_mechanism=row.access_mechanism,
                license_classification=row.license_classification,
                auth_env_var=row.auth_env_var,
                cadence=cadence,
                rate_limit_spec=row.rate_limit_spec,
                access_restriction_note=row.access_restriction_note,
                is_enabled=row.is_enabled,
                auth_configured=_is_auth_env_configured(row.auth_env_var),
                last_sync_at=row.last_sync_at,
                last_sync_status=row.last_sync_status,
                last_sync_summary=row.last_sync_summary,
                freshness=freshness,
                cursor_state={
                    str(k): str(v) for k, v in (row.cursor_state_json or {}).items()
                },
            )
        )
    return results


def list_external_sync_runs(
    db: Session,
    source_key: str | None = None,
    limit: int = 30,
) -> list[ExternalSyncRunSchema]:
    """List persisted retrieval execution history ordered newest first."""
    ensure_registry_and_catalog_seeded(db)
    query = db.query(ExternalSyncRunORM)
    if source_key:
        query = query.filter(ExternalSyncRunORM.source_key == source_key)
    rows = query.order_by(desc(ExternalSyncRunORM.started_at)).limit(max(1, min(limit, 100))).all()
    return [
        ExternalSyncRunSchema(
            sync_run_id=row.sync_run_id,
            source_key=row.source_key,
            endpoint_or_file=row.endpoint_or_file,
            access_mechanism=row.access_mechanism,
            query_params={str(k): str(v) for k, v in (row.query_params_json or {}).items()},
            content_hash=row.content_hash,
            records_fetched=row.records_fetched,
            records_upserted=row.records_upserted,
            warnings=list(row.warnings_json or []),
            status=row.status,
            error_message=row.error_message,
            started_at=row.started_at,
            finished_at=row.finished_at,
        )
        for row in rows
    ]


def list_hs_catalog_from_db(
    db: Session,
    sector_vertical: str | None = None,
) -> list[HsConcordanceItemSchema]:
    """Return seeded curated strategic HS corridors with multi-revision concordance notes."""
    ensure_registry_and_catalog_seeded(db)
    query = db.query(HsConcordanceORM)
    if sector_vertical and sector_vertical != "all":
        query = query.filter(HsConcordanceORM.sector_vertical == sector_vertical)
    rows = query.order_by(
        HsConcordanceORM.sector_vertical.asc(), HsConcordanceORM.hs_code_8.asc()
    ).all()
    return [
        HsConcordanceItemSchema(
            hs_code_8=r.hs_code_8,
            hs6_code=r.hs6_code,
            sector_vertical=r.sector_vertical,  # type: ignore[arg-type]
            commodity_label=r.commodity_label,
            hs2022_code=r.hs2022_code,
            hs2017_code=r.hs2017_code,
            hs2012_code=r.hs2012_code,
            split_merge_flag=r.split_merge_flag,  # type: ignore[arg-type]
            concordance_note=r.concordance_note,
            application_label=r.application_label,
            buyer_sector_label=r.buyer_sector_label,
            policy_levers=list(r.policy_levers_json or []),
            opportunity_id=r.opportunity_id,
            is_active=r.is_active,
        )
        for r in rows
    ]
