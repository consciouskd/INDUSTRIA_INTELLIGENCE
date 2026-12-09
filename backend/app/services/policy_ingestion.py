"""Official policy & regulatory compliance ingestion (CPCB, MNRE, MHI, CBIC, BIS).

Never fabricates tariff/EPR rates or labels downloadable PDFs/HTML as API-verified.
Every parsed document is SHA-256 hashed and queued as 'needs_validation' for audit.
"""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, date, datetime
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.entities import AuditEventORM, PolicyRegulationORM
from app.schemas.domain import (
    EvidenceFindingSchema,
    PolicyParseRequest,
    PolicyParseResponse,
    PolicyRegulationSchema,
    SourceRecordSchema,
)
from app.services.hs_catalog import CATALOG_BY_HS8, STRATEGIC_HS_CATALOG
from app.services.source_registry import (
    ensure_registry_and_catalog_seeded,
    record_external_sync_run,
)
from app.services.trade_store import _upsert_finding, _upsert_source

_AUTHORITY_TO_SOURCE_KEY: dict[str, str] = {
    "CPCB": "src-reg-cpcb-epr",
    "MNRE": "src-reg-mnre-almm",
    "MHI": "src-reg-mhi-pli-acc",
    "CBIC": "src-reg-cbic-tariff",
    "BIS": "src-reg-bis-qco",
    "MINISTRY_OF_MINES": "src-reg-minmines-ncmm",
}

_HS6_MAP: dict[str, str] = {s.hs6_code: s.hs_code_8 for s in STRATEGIC_HS_CATALOG}

_BASELINE_POLICIES: tuple[dict[str, object], ...] = (
    {
        "regulation_id": "reg-cpcb-bwmr-2022",
        "authority": "CPCB",
        "instrument_type": "epr",
        "title": "Battery Waste Management Rules (BWMR), 2022 — EPR Recycling Targets",
        "notification_ref": "G.S.R. 649(E)",
        "effective_date": date(2022, 8, 22),
        "hs_codes": ["85076000", "85491100", "85491300"],
        "summary": (
            "Mandates EPR registration and minimum material recovery percentages for portable, "
            "EV, and industrial Li-ion batteries via CPCB EPR Battery portal."
        ),
        "obligation_or_rate": (
            "EPR obligation phased recovery targets; portal XHR APIs OTP/CAPTCHA-gated."
        ),
        "source_id": "src-policy-cpcb-bwmr-ref",
        "source_url": "https://cpcb.nic.in/battery-waste-management/",
        "publisher": "Central Pollution Control Board (MoEFCC)",
        "access_mechanism": "document_parse",
        "review_status": "validated",
    },
    {
        "regulation_id": "reg-cpcb-ewaste-2022",
        "authority": "CPCB",
        "instrument_type": "epr",
        "title": "E-Waste (Management) Rules, 2022 — Solar PV & PCB EPR Inclusion",
        "notification_ref": "G.S.R. 801(E)",
        "effective_date": date(2023, 4, 1),
        "hs_codes": ["85414300", "85492100", "85340000"],
        "summary": (
            "Brings Solar PV modules/cells and IT/PCB waste streams under mandatory EPR "
            "producer and recycler compliance."
        ),
        "obligation_or_rate": "Mandatory CPCB registration & inventory reporting for Solar PV.",
        "source_id": "src-policy-cpcb-ewaste-ref",
        "source_url": "https://cpcb.nic.in/e-waste/",
        "publisher": "Central Pollution Control Board (MoEFCC)",
        "access_mechanism": "document_parse",
        "review_status": "validated",
    },
    {
        "regulation_id": "reg-mnre-almm-list",
        "authority": "MNRE",
        "instrument_type": "almm",
        "title": (
            "MNRE Approved List of Models & Manufacturers (ALMM List-I Modules & List-II Cells)"
        ),
        "notification_ref": "O.M. 283/54/2018-GRID SOLAR",
        "effective_date": date(2024, 4, 1),
        "hs_codes": ["85414300", "85414200"],
        "summary": (
            "Requires government/grid solar projects to procure modules (and phased cells) from "
            "MNRE ALMM-enlisted manufacturing facilities published via official PDF circulars."
        ),
        "obligation_or_rate": "Mandatory ALMM enlistment for utility/subsidy solar procurement.",
        "source_id": "src-policy-mnre-almm-ref",
        "source_url": "https://mnre.gov.in/approved-models-and-manufacturers-of-solar-photovoltaic-modules/",
        "publisher": "Ministry of New & Renewable Energy (MNRE)",
        "access_mechanism": "document_parse",
        "review_status": "validated",
    },
    {
        "regulation_id": "reg-mhi-pli-acc",
        "authority": "MHI",
        "instrument_type": "pli",
        "title": "National Programme on Advanced Chemistry Cell (ACC) Battery Storage PLI",
        "notification_ref": "S.O. 2208(E)",
        "effective_date": date(2021, 6, 9),
        "hs_codes": ["85076000", "28369100", "28252000"],
        "summary": (
            "50 GWh domestic cell manufacturing incentive scheme linking subsidy disbursal to "
            "phased Domestic Value Addition (DVA) milestones."
        ),
        "obligation_or_rate": "25% DVA at Yr 2 rising to 60% DVA by Yr 5 per MHI RFP terms.",
        "source_id": "src-policy-mhi-pli-acc-ref",
        "source_url": "https://heavyindustries.gov.in/pli-scheme-national-programme-advanced-chemistry-cell-acc-battery-storage",
        "publisher": "Ministry of Heavy Industries (MHI)",
        "access_mechanism": "document_parse",
        "review_status": "validated",
    },
    {
        "regulation_id": "reg-cbic-critical-minerals-bcd",
        "authority": "CBIC",
        "instrument_type": "customs_tariff",
        "title": "CBIC Customs Tariff — Critical Minerals Exemptions & Cell/Module BCD Structure",
        "notification_ref": "Notification No. 50/2017-Customs (Amended)",
        "effective_date": date(2024, 7, 23),
        "hs_codes": ["28369100", "28252000", "28220010", "85076000", "85414300", "70071900"],
        "summary": (
            "Distinguishes zero/concessional BCD critical mineral feedstock inputs from protective "
            "BCD/ADD regimes on finished Li-ion packs, solar modules, and tempered solar glass."
        ),
        "obligation_or_rate": (
            "Verify exact live tariff rate per 8-digit ITC-HS against taxinformation.cbic.gov.in."
        ),
        "source_id": "src-policy-cbic-tariff-ref",
        "source_url": "https://taxinformation.cbic.gov.in/",
        "publisher": "Central Board of Indirect Taxes & Customs (CBIC)",
        "access_mechanism": "document_parse",
        "review_status": "needs_validation",
    },
    {
        "regulation_id": "reg-bis-qco-cells-pv",
        "authority": "BIS",
        "instrument_type": "qco",
        "title": "BIS Quality Control Orders & CRS Standards (Li-ion Cells & Solar PV)",
        "notification_ref": "IS 16046 / IS 14286 / Non-Ferrous QCOs",
        "effective_date": date(2024, 1, 1),
        "hs_codes": ["85076000", "85414300", "74031100", "76011010"],
        "summary": (
            "Mandates BIS conformity certification before domestic sale or import clearance of "
            "covered cells, PV modules, copper cathodes, and unwrought aluminium."
        ),
        "obligation_or_rate": "Compulsory BIS license / CRS registration for covered HS lines.",
        "source_id": "src-policy-bis-qco-ref",
        "source_url": "https://www.bis.gov.in/product-certification/products-under-compulsory-certification/",
        "publisher": "Bureau of Indian Standards (BIS)",
        "access_mechanism": "document_parse",
        "review_status": "validated",
    },
)


def extract_policy_signals(
    text: str, explicit_codes: list[str] | None = None
) -> tuple[list[str], list[str], list[str]]:
    """Deterministically extract HS codes, BIS IS codes, and duty/rate phrases."""
    hs_found: set[str] = set()
    for explicit in explicit_codes or []:
        digits = "".join(ch for ch in explicit if ch.isdigit())
        if len(digits) >= 6:
            hs_found.add(digits[:8] if len(digits) >= 8 else _HS6_MAP.get(digits[:6], digits))

    for match in re.findall(r"\b(\d{4})[.\s]?(\d{2})(?:[.\s]?(\d{2}))?\b", text):
        code = "".join(match)
        if code in CATALOG_BY_HS8:
            hs_found.add(code)
        elif code[:6] in _HS6_MAP:
            hs_found.add(_HS6_MAP[code[:6]])

    standards = sorted(
        set(
            re.findall(
                r"\bIS\s+\d{3,6}(?:\s*\([^)]+\))?\b",
                text,
                flags=re.IGNORECASE,
            )
        )
    )
    rates = sorted(
        set(
            re.findall(
                r"\b(?:BCD|SWS|ADD|CVD|DVA|EPR|GWh)\s*[:=]?\s*\d+(?:\.\d+)?(?:\s*(?:%|GWh|USD/MT))?",
                text,
                flags=re.IGNORECASE,
            )
        )
    )
    return sorted(hs_found), standards, rates


def ensure_baseline_policies_seeded(db: Session) -> None:
    """Idempotently ensure reference CPCB/MNRE/MHI/CBIC/BIS records exist in DB."""
    ensure_registry_and_catalog_seeded(db)
    existing_ids = {
        r[0] for r in db.query(PolicyRegulationORM.regulation_id).all()
    }
    now = datetime.now(UTC)
    changed = False

    for spec in _BASELINE_POLICIES:
        reg_id = str(spec["regulation_id"])
        if reg_id in existing_ids:
            continue
        src = SourceRecordSchema(
            source_id=str(spec["source_id"]),
            canonical_url=str(spec["source_url"]),
            title=str(spec["title"]),
            publisher=str(spec["publisher"]),
            source_type="official_policy_reference",
            cadence="monthly",
            publication_date=spec["effective_date"],  # type: ignore[arg-type]
            retrieved_at=now,
            content_hash=f"sha256:ref_{reg_id}",
            license_notes="Official Government of India statutory/ministerial notice.",
            quality_tier="primary_official",
            limitations="Verify latest subsequent circulars before financial modelling.",
            access_mechanism=str(spec["access_mechanism"]),
            license_classification="open_public",
            last_sync_status="completed",
        )
        _upsert_source(db, src)
        db.flush()
        db.add(
            PolicyRegulationORM(
                regulation_id=reg_id,
                authority=str(spec["authority"]),
                instrument_type=str(spec["instrument_type"]),
                title=str(spec["title"]),
                notification_ref=str(spec["notification_ref"]),
                effective_date=spec["effective_date"],  # type: ignore[arg-type]
                hs_codes_json=list(spec["hs_codes"]),  # type: ignore[arg-type]
                summary=str(spec["summary"]),
                obligation_or_rate=str(spec["obligation_or_rate"]),
                source_id=src.source_id,
                access_mechanism=str(spec["access_mechanism"]),
                review_status=str(spec["review_status"]),
                is_illustrative=False,
                created_at=now,
            )
        )
        changed = True

    if changed:
        db.commit()


def _to_policy_schema(row: PolicyRegulationORM) -> PolicyRegulationSchema:
    return PolicyRegulationSchema(
        regulation_id=row.regulation_id,
        authority=row.authority,  # type: ignore[arg-type]
        instrument_type=row.instrument_type,  # type: ignore[arg-type]
        title=row.title,
        notification_ref=row.notification_ref,
        effective_date=row.effective_date,
        hs_codes=list(row.hs_codes_json or []),
        summary=row.summary,
        obligation_or_rate=row.obligation_or_rate,
        source_id=row.source_id,
        access_mechanism=row.access_mechanism,
        review_status=row.review_status,  # type: ignore[arg-type]
        is_illustrative=row.is_illustrative,
    )


def list_policy_regulations(
    db: Session,
    authority: str | None = None,
    instrument_type: str | None = None,
) -> list[PolicyRegulationSchema]:
    """List seeded and parsed policy regulations ordered newest first."""
    ensure_baseline_policies_seeded(db)
    query = db.query(PolicyRegulationORM)
    if authority and authority != "all":
        query = query.filter(PolicyRegulationORM.authority == authority)
    if instrument_type and instrument_type != "all":
        query = query.filter(PolicyRegulationORM.instrument_type == instrument_type)
    rows = query.order_by(
        PolicyRegulationORM.authority.asc(), PolicyRegulationORM.created_at.desc()
    ).all()
    return [_to_policy_schema(r) for r in rows]


def parse_and_ingest_policy_document(
    db: Session,
    payload: PolicyParseRequest,
) -> PolicyParseResponse:
    """Deterministically parse an official document excerpt and queue for review."""
    ensure_baseline_policies_seeded(db)
    now = datetime.now(UTC)
    digest = hashlib.sha256(
        f"{payload.authority}|{payload.notification_ref}|{payload.document_text}".encode()
    ).hexdigest()
    content_hash = f"sha256:{digest}"

    hs_codes, standards, rates = extract_policy_signals(
        payload.document_text, payload.explicit_hs_codes
    )
    if payload.authority == "MINISTRY_OF_MINES":
        ncmm_outlays = re.findall(
            r"(?:₹|rs\.?|inr)\s*[\d,]+(?:\.\d+)?\s*(?:crore|cr)",
            payload.document_text,
            flags=re.IGNORECASE,
        )
        for outlay in ncmm_outlays:
            if outlay not in rates:
                rates.append(outlay)
    rate_summary = (
        payload.explicit_obligation_or_rate.strip()
        if payload.explicit_obligation_or_rate
        else (
            "; ".join(rates + standards)
            if (rates or standards)
            else "No quantitative tariff/standard extracted automatically — verify full PDF."
        )
    )

    source_id = f"src-pol-{payload.authority.lower()}-{digest[:10]}"
    reg_id = f"reg-{payload.authority.lower()}-{digest[:10]}"
    finding_id = f"find-pol-{payload.authority.lower()}-{digest[:10]}"
    source_key = _AUTHORITY_TO_SOURCE_KEY[payload.authority]

    source_record = SourceRecordSchema(
        source_id=source_id,
        canonical_url=f"{payload.source_url}#notif={digest[:10]}",
        title=f"{payload.authority} ({payload.notification_ref}): {payload.title[:240]}",
        publisher=f"{payload.authority} Official Notification",
        source_type="official_document_parse",
        cadence="weekly" if payload.authority in ("CBIC", "BIS") else "monthly",
        publication_date=payload.effective_date,
        retrieved_at=now,
        content_hash=content_hash,
        license_notes=(
            f"Deterministic document parser ({payload.access_mechanism}); NOT API-verified."
        ),
        quality_tier="primary_official",
        limitations="Bounded notification text parse; audit full official PDF before reliance.",
        access_mechanism=payload.access_mechanism,
        license_classification=(
            "restricted_portal" if payload.authority == "CPCB" else "open_public"
        ),
        last_sync_status="completed",
    )

    finding = EvidenceFindingSchema(
        finding_id=finding_id,
        agent_id="policy_and_regulatory",
        run_id=f"run-pol-{uuid4().hex[:8]}",
        title=f"{payload.authority} {payload.instrument_type.upper()}: {payload.title[:160]}",
        summary=payload.document_text[:360],
        category="policy_regulation",
        geography="India",
        entity_ids=[f"ent-hs-{c}" for c in hs_codes[:5]],
        claim_type="official_statistic",
        claim=f"[{payload.notification_ref}] {payload.document_text[:450]}",
        value=rate_summary[:100],
        unit="policy_rule",
        period=str(payload.effective_date) if payload.effective_date else None,
        event_date=payload.effective_date,
        source_id=source_id,
        source_url=source_record.canonical_url,
        source_title=source_record.title,
        publisher=source_record.publisher,
        publication_date=payload.effective_date,
        retrieved_at=now,
        evidence_excerpt_or_location=payload.notification_ref,
        source_quality="Official government notification excerpt (awaiting review)",
        confidence_score=0.78,
        confidence_rationale="Traceable ministerial notification ref and SHA-256 content hash.",
        limitations="Pending human confirmation against full PDF gazette annexures.",
        next_validation_step="Confirm HS applicability & effective date in Observatory.",
        status="needs_validation",
        is_illustrative=False,
    )

    reg_orm = PolicyRegulationORM(
        regulation_id=reg_id,
        authority=payload.authority,
        instrument_type=payload.instrument_type,
        title=payload.title,
        notification_ref=payload.notification_ref,
        effective_date=payload.effective_date,
        hs_codes_json=hs_codes,
        summary=payload.document_text[:800],
        obligation_or_rate=rate_summary,
        source_id=source_id,
        access_mechanism=payload.access_mechanism,
        review_status="needs_validation",
        is_illustrative=False,
        created_at=now,
    )

    try:
        _upsert_source(db, source_record)
        db.flush()
        db.merge(reg_orm)
        _upsert_finding(db, finding)
        db.add(
            AuditEventORM(
                event_id=f"aud-pol-{uuid4().hex[:8]}",
                entity_type="policy_regulation",
                entity_id=reg_id,
                action="policy_document_parsed",
                actor="policy_parser",
                detail=(
                    f"Parsed {payload.authority} {payload.notification_ref} "
                    f"(hs={hs_codes}, access={payload.access_mechanism})."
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
        source_key=source_key,
        endpoint_or_file=payload.source_url,
        access_mechanism=payload.access_mechanism,
        query_params={"notification_ref": payload.notification_ref},
        content_hash=content_hash,
        records_fetched=1,
        records_upserted=1,
        warnings=[],
        status="completed",
        started_at=now,
        finished_at=datetime.now(UTC),
    )

    return PolicyParseResponse(
        sync_run_id=sync_run.sync_run_id,
        regulation=_to_policy_schema(reg_orm),
        source=source_record,
        extracted_hs_codes=hs_codes,
        extracted_standards=standards,
        extracted_rates=rates,
        content_hash=content_hash,
    )


def review_policy_regulation(
    db: Session,
    regulation_id: str,
    *,
    review_status: str,
    reviewer: str,
    rationale: str,
) -> PolicyRegulationSchema:
    """Update human validation state on a parsed policy record with audit logging."""
    ensure_baseline_policies_seeded(db)
    row = db.get(PolicyRegulationORM, regulation_id)
    if row is None:
        raise LookupError(f"Policy regulation '{regulation_id}' not found.")

    prev = row.review_status
    row.review_status = review_status
    now = datetime.now(UTC)
    db.add(
        AuditEventORM(
            event_id=f"aud-prev-{uuid4().hex[:8]}",
            entity_type="policy_regulation",
            entity_id=regulation_id,
            action=f"policy_marked_{review_status}",
            actor=reviewer.strip(),
            detail=f"Status {prev} -> {review_status} | Rationale: {rationale.strip()}",
            created_at=now,
        )
    )
    db.commit()
    return _to_policy_schema(row)
