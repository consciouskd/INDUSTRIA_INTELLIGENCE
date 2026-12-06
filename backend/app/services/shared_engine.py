"""Shared Intelligence Engine connecting Agent 1 imports, Agent 2 recycling, Agent 3 mfg."""

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.agents.advanced_recycling import (
    AGENT_ID as RECYCLING_AGENT_ID,
)
from app.agents.advanced_recycling import (
    CORRIDOR_LI_ION_LFP,
    build_recycling_route_comparison,
    run_advanced_recycling_agent,
)
from app.agents.import_intelligence import (
    SNAPSHOT_SOURCES,
    build_snapshot_observations,
)
from app.agents.manufacturing_opportunity import (
    AGENT_ID as MFG_AGENT_ID,
)
from app.agents.manufacturing_opportunity import (
    _extract_hs_exposures,
    evaluate_manufacturing_corridor,
    run_manufacturing_opportunity_agent,
)
from app.providers.base import MockModelProvider
from app.schemas.domain import (
    HydratedMaterialLinkSchema,
    MaterialToMarketChainResponse,
    MaterialToMarketNodeSchema,
)
from app.services.agent_store import (
    load_entities_from_db,
    load_material_links_from_db,
    load_process_routes_from_db,
)
from app.services.research_store import ensure_anchor_workspace_seeded
from app.services.trade_store import (
    load_findings_from_db,
    load_sources_from_db,
    load_trade_observations_from_db,
    seed_baseline_trade_snapshot,
)
from app.services.validation import compute_freshness_state

_ENTITY_ROLE_MAP = {
    "ent-hs-85076000": ("import_flow", "import_intelligence", "85076000"),
    "ent-pol-bwmr-2022": ("policy_lever", RECYCLING_AGENT_ID, None),
    "ent-mat-black-mass": ("recycling_feedstock", RECYCLING_AGENT_ID, None),
    "ent-mat-lfp": ("recycling_feedstock", RECYCLING_AGENT_ID, None),
    "ent-proc-li-hydromet": ("recovery_route", RECYCLING_AGENT_ID, None),
    "ent-proc-lfp-direct": ("recovery_route", RECYCLING_AGENT_ID, None),
    "ent-mat-li2co3": ("recovered_material", RECYCLING_AGENT_ID, "28369100"),
    "ent-mfg-li-refining": ("manufacturing_product", MFG_AGENT_ID, "28369100"),
    "ent-mfg-pcam": ("manufacturing_product", MFG_AGENT_ID, "28369100"),
    "ent-mfg-lfp-cam": ("manufacturing_product", MFG_AGENT_ID, "28369100"),
    "ent-mfg-cell-acc": ("manufacturing_product", MFG_AGENT_ID, "85076000"),
    "ent-mkt-in-cathode": ("domestic_demand", MFG_AGENT_ID, None),
    "ent-mkt-ev-bess-in": ("end_market", MFG_AGENT_ID, None),
    "ent-mkt-export-global": ("end_market", MFG_AGENT_ID, None),
}


def build_material_to_market_chain(
    db: Session,
    corridor_id: str = CORRIDOR_LI_ION_LFP,
) -> MaterialToMarketChainResponse:
    """Build end-to-end traceable Material-to-Market lineage across Agents 1, 2, and 3."""
    ensure_anchor_workspace_seeded(db)
    now = datetime.now(UTC)

    trade_obs = load_trade_observations_from_db(db)
    if not any(o.hs_code == "28369100" for o in trade_obs):
        seed_baseline_trade_snapshot(db, SNAPSHOT_SOURCES, build_snapshot_observations())
        trade_obs = load_trade_observations_from_db(db)

    recycling_routes = load_process_routes_from_db(
        db, agent_id=RECYCLING_AGENT_ID, route_category="recycling"
    )
    if not recycling_routes:
        run_advanced_recycling_agent(provider=MockModelProvider(), db=db)
        recycling_routes = load_process_routes_from_db(
            db, agent_id=RECYCLING_AGENT_ID, route_category="recycling"
        )

    mfg_links = load_material_links_from_db(db, corridor_id=corridor_id, agent_id=MFG_AGENT_ID)
    if not mfg_links:
        run_manufacturing_opportunity_agent(provider=MockModelProvider(), db=db)

    mfg_eval = evaluate_manufacturing_corridor(db=db)
    all_links = load_material_links_from_db(db, corridor_id=corridor_id)
    recycling_routes = load_process_routes_from_db(
        db, agent_id=RECYCLING_AGENT_ID, route_category="recycling"
    )
    mfg_routes = load_process_routes_from_db(
        db, agent_id=MFG_AGENT_ID, route_category="manufacturing"
    )

    entity_ids = {lk.from_entity_id for lk in all_links} | {lk.to_entity_id for lk in all_links}
    entities = load_entities_from_db(db, entity_ids=entity_ids or None)
    entity_map = {e.entity_id: e for e in entities}

    all_findings = load_findings_from_db(db)
    finding_map = {f.finding_id: f for f in all_findings}
    source_map = {s.source_id: s for s in load_sources_from_db(db)}

    battery_trades = [
        t
        for t in trade_obs
        if t.hs_code in {"85076000", "28369100", "28252000"}
        and not t.origin_country.casefold().startswith("world")
    ]
    has_live_trade = any(not t.is_illustrative for t in battery_trades)
    exposures = {
        e.hs_code: e
        for e in _extract_hs_exposures(battery_trades, ["85076000", "28369100", "28252000"])
    }

    cand_by_entity = {
        "ent-mfg-li-refining": "opp-mfg-li-refining-polishing",
        "ent-mfg-pcam": "opp-mfg-lfp-pcam-precursor",
        "ent-mfg-lfp-cam": "opp-mfg-lfp-cam-powder",
        "ent-mfg-cell-acc": "opp-mfg-lfp-cell-acc",
    }
    brief_map = {b.opportunity_id: b for b in mfg_eval.candidates}
    route_by_entity = {
        "ent-proc-li-hydromet": next(
            (r for r in recycling_routes if r.route_id == "route-li-hydromet-commercial"), None
        ),
        "ent-proc-lfp-direct": next(
            (r for r in recycling_routes if r.route_id == "route-lfp-direct-pilot"), None
        ),
    }

    # Build ordered nodes cleanly following stage order across links
    ordered_entity_ids: list[str] = []
    for lk in all_links:
        if lk.from_entity_id not in ordered_entity_ids:
            ordered_entity_ids.append(lk.from_entity_id)
        if lk.to_entity_id not in ordered_entity_ids:
            ordered_entity_ids.append(lk.to_entity_id)

    nodes: list[MaterialToMarketNodeSchema] = []
    used_finding_ids: set[str] = set()
    used_source_ids: set[str] = set()

    for eid in ordered_entity_ids:
        ent = entity_map.get(eid)
        if ent is None:
            continue
        role, default_agent, hs_code = _ENTITY_ROLE_MAP.get(
            eid, ("recovered_material", RECYCLING_AGENT_ID, ent.canonical_code)
        )
        linked_edges = [
            lk for lk in all_links if lk.from_entity_id == eid or lk.to_entity_id == eid
        ]
        node_fids = sorted({fid for lk in linked_edges for fid in lk.finding_ids})
        node_sids = sorted({lk.source_id for lk in linked_edges})
        key_metrics: dict[str, object] = {}
        unknowns: list[str] = []
        trl_scale = None
        is_ill = all(lk.is_illustrative for lk in linked_edges) if linked_edges else True

        if hs_code and hs_code in exposures:
            exp = exposures[hs_code]
            key_metrics["period"] = exp.period
            key_metrics["total_import_usd_million"] = exp.total_import_usd_million
            key_metrics["china_share_pct"] = exp.china_share_pct
            node_sids = sorted({*node_sids, exp.source_id})
            if not exp.is_illustrative:
                is_ill = False

        if eid in route_by_entity and route_by_entity[eid] is not None:
            rt = route_by_entity[eid]
            assert rt is not None
            trl_scale = rt.trl_scale
            key_metrics["trl_level"] = rt.trl_level
            key_metrics["feedstock_basis"] = rt.feedstock_basis
            unknowns.append("India CAPEX & OPEX unknown")

        if eid in cand_by_entity and cand_by_entity[eid] in brief_map:
            brief = brief_map[cand_by_entity[eid]]
            key_metrics["priority_rank"] = brief.priority_rank
            key_metrics["score_status"] = brief.score.status
            key_metrics["confidence_score"] = brief.score.confidence_score
            unknowns.extend(["CAPEX", "OPEX", "Gross margin"])

        if eid == "ent-mat-li2co3":
            key_metrics["technical_purity_pct"] = 99.2
            key_metrics["meets_battery_grade_directly"] = False
            unknowns.append("Polishing conversion cost to >=99.5% battery grade")

        used_finding_ids.update(node_fids)
        used_source_ids.update(node_sids)
        last_ver = max((lk.last_verified_at for lk in linked_edges), default=now)

        nodes.append(
            MaterialToMarketNodeSchema(
                entity_id=eid,
                label=ent.canonical_name,
                node_role=role,  # type: ignore[arg-type]
                agent_id=default_agent,
                hs_code=hs_code,
                trl_scale=trl_scale,  # type: ignore[arg-type]
                source_ids=node_sids,
                finding_ids=node_fids,
                key_metrics=key_metrics,
                unknown_metrics=unknowns,
                last_verified_at=last_ver,
                is_illustrative=is_ill,
            )
        )

    hydrated_links: list[HydratedMaterialLinkSchema] = []
    for lk in all_links:
        src = source_map.get(lk.source_id)
        from_ent = entity_map.get(lk.from_entity_id)
        to_ent = entity_map.get(lk.to_entity_id)
        freshness = (
            compute_freshness_state(src.retrieved_at, src.cadence, now=now)  # type: ignore[arg-type]
            if src
            else "unknown"
        )
        used_finding_ids.update(lk.finding_ids)
        used_source_ids.add(lk.source_id)
        hydrated_links.append(
            HydratedMaterialLinkSchema(
                **lk.model_dump(),
                from_label=from_ent.canonical_name if from_ent else lk.from_entity_id,
                to_label=to_ent.canonical_name if to_ent else lk.to_entity_id,
                source_title=src.title if src else lk.source_id,
                source_url=src.canonical_url if src else "",
                publication_date=src.publication_date if src else None,
                freshness=freshness,
            )
        )

    rec_comp = build_recycling_route_comparison(
        routes=recycling_routes,
        entities=entities,
        links=all_links,
        findings=[],
        sources=[],
    )
    boundary_warnings = list(rec_comp.boundary_warnings)
    boundary_warnings.append(
        "Specification gate: Agent 2 recovered Li2CO3 (~99.2% technical grade) requires "
        "secondary bicarbonation/ion-exchange polishing before >=99.5%–99.9% cathode synthesis."
    )
    boundary_warnings.append(
        "Supply constraint: Indian formal EOL LFP/Li-ion scrap tonnage covers only an initial "
        "slice of GWh demand; lines must support blended primary/recycled feeds."
    )

    chain_findings = [finding_map[fid] for fid in sorted(used_finding_ids) if fid in finding_map]
    for f in mfg_eval.findings:
        if f.finding_id not in used_finding_ids:
            chain_findings.append(f)
            used_source_ids.add(f.source_id)
    for b in mfg_eval.candidates:
        for e in b.import_dependencies:
            used_source_ids.add(e.source_id)

    chain_sources = [source_map[sid] for sid in sorted(used_source_ids) if sid in source_map]

    return MaterialToMarketChainResponse(
        corridor_id=corridor_id,
        corridor_title="India Li-ion / LFP Recycling -> Cathode Precursor -> ACC Cell Substitution",
        generated_at=now,
        has_live_trade_data=has_live_trade,
        nodes=nodes,
        links=hydrated_links,
        trade_observations=battery_trades,
        recycling_routes=recycling_routes,
        manufacturing_routes=mfg_routes,
        manufacturing_candidates=mfg_eval.candidates,
        findings=chain_findings,
        sources=chain_sources,
        boundary_warnings=boundary_warnings,
    )
