"""Import flow aggregation and 5-layer Sankey DAG builder."""

from collections import defaultdict

from sqlalchemy.orm import Session

from app.agents.import_intelligence import (
    HS_CORRIDOR_MAP,
    SNAPSHOT_SOURCES,
    get_trade_observations,
)
from app.schemas.domain import (
    ImportFlowResponse,
    SankeyLinkSchema,
    SankeyNodeSchema,
    TradeObservationSchema,
)
from app.services.trade_analytics import parse_period_chronology
from app.services.trade_store import load_sources_from_db
from app.services.validation import compute_freshness_state


def build_import_flows(
    period: str = "FY26-H1",
    hs_code: str | None = None,
    origin_filter: str = "all",
    min_china_share: float = 0.0,
    db: Session | None = None,
) -> ImportFlowResponse:
    """Filter HS trade observations and construct a cycle-free 5-layer Sankey graph."""
    # Exclude aggregate "World (Total)" anchor rows and export flows from Import Flow Sankey
    all_obs = [
        obs
        for obs in get_trade_observations(db=db)
        if obs.flow_direction == "import"
        and not obs.origin_country.casefold().startswith("world")
    ]
    available_periods = sorted(
        {obs.period for obs in all_obs},
        key=lambda p: parse_period_chronology(p).sort_key,
        reverse=True,
    )
    available_hs_codes = sorted({obs.hs_code for obs in all_obs})

    # Scope before origin_filter so China dependency denominator always uses total imports
    scope_obs: list[TradeObservationSchema] = []
    for obs in all_obs:
        if period != "all" and obs.period != period:
            continue
        if hs_code and hs_code != "all" and obs.hs_code != hs_code:
            continue
        if (obs.china_share_pct or 0.0) < min_china_share:
            continue
        scope_obs.append(obs)

    scope_total_usd = sum(obs.import_value_usd or 0.0 for obs in scope_obs)
    scope_china_usd = sum(obs.import_value_usd or 0.0 for obs in scope_obs if obs.is_china)
    china_pct = (
        round((scope_china_usd / scope_total_usd) * 100.0, 1) if scope_total_usd > 0 else None
    )

    filtered: list[TradeObservationSchema] = []
    for obs in scope_obs:
        if origin_filter == "china_only" and not obs.is_china:
            continue
        if origin_filter == "non_china" and obs.is_china:
            continue
        filtered.append(obs)

    filtered_usd = sum(obs.import_value_usd or 0.0 for obs in filtered)

    nodes_map: dict[str, SankeyNodeSchema] = {}
    edge_values: dict[tuple[str, str], float] = defaultdict(float)
    edge_obs_ids: dict[tuple[str, str], list[str]] = defaultdict(list)
    edge_hs_codes: dict[tuple[str, str], set[str]] = defaultdict(set)
    edge_revs: dict[tuple[str, str], set[str]] = defaultdict(set)
    edge_source_ids: dict[tuple[str, str], list[str]] = defaultdict(list)
    edge_china_shares: dict[tuple[str, str], list[float]] = defaultdict(list)
    concordance_notes: list[str] = []
    seen_notes: set[str] = set()

    for obs in filtered:
        spec = HS_CORRIDOR_MAP.get(obs.hs_code)
        if spec is None or obs.import_value_usd is None or obs.import_value_usd <= 0:
            continue

        if spec.concordance_note not in seen_notes:
            seen_notes.add(spec.concordance_note)
            concordance_notes.append(f"HS {obs.hs_code}: {spec.concordance_note}")

        val_musd = obs.import_value_usd / 1_000_000.0
        origin_node = f"Origin: {obs.origin_country}"
        chapter_node = spec.hs_chapter_label
        product_node = spec.product_label
        app_node = spec.application_label
        sector_node = spec.buyer_sector_label

        nodes_map.setdefault(origin_node, SankeyNodeSchema(name=origin_node, layer="origin"))
        nodes_map.setdefault(chapter_node, SankeyNodeSchema(name=chapter_node, layer="hs_chapter"))
        nodes_map.setdefault(
            product_node,
            SankeyNodeSchema(name=product_node, layer="product", hs_code=obs.hs_code),
        )
        nodes_map.setdefault(
            app_node,
            SankeyNodeSchema(name=app_node, layer="application", hs_code=obs.hs_code),
        )
        nodes_map.setdefault(sector_node, SankeyNodeSchema(name=sector_node, layer="buyer_sector"))

        hops = (
            (origin_node, chapter_node),
            (chapter_node, product_node),
            (product_node, app_node),
            (app_node, sector_node),
        )
        for src_node, dst_node in hops:
            edge_key = (src_node, dst_node)
            edge_values[edge_key] += val_musd
            if obs.observation_id not in edge_obs_ids[edge_key]:
                edge_obs_ids[edge_key].append(obs.observation_id)
            edge_hs_codes[edge_key].add(obs.hs_code)
            edge_revs[edge_key].add(obs.hs_revision)
            if obs.source_id not in edge_source_ids[edge_key]:
                edge_source_ids[edge_key].append(obs.source_id)
            if obs.china_share_pct is not None:
                edge_china_shares[edge_key].append(obs.china_share_pct)

    sankey_links: list[SankeyLinkSchema] = []
    used_node_names: set[str] = set()
    for edge_key, val_musd in edge_values.items():
        rounded_val = round(val_musd, 4)
        if rounded_val <= 0.0:
            continue
        src_node, dst_node = edge_key
        shares = edge_china_shares[edge_key]
        avg_share = round(sum(shares) / len(shares), 1) if shares else None
        used_node_names.add(src_node)
        used_node_names.add(dst_node)
        sankey_links.append(
            SankeyLinkSchema(
                source=src_node,
                target=dst_node,
                value=rounded_val,
                china_share_pct=avg_share,
                hs_code=", ".join(sorted(edge_hs_codes[edge_key])),
                hs_revision=", ".join(sorted(edge_revs[edge_key])),
                observation_ids=edge_obs_ids[edge_key],
                source_id=edge_source_ids[edge_key][0],
            )
        )
    if sankey_links:
        nodes_map = {k: v for k, v in nodes_map.items() if k in used_node_names}

    used_source_ids = {obs.source_id for obs in filtered}
    if db is not None:
        all_sources = load_sources_from_db(db)
        hydrated_sources = [s for s in all_sources if s.source_id in used_source_ids]
    else:
        hydrated_sources = [
            src.model_copy(
                update={"freshness": compute_freshness_state(src.retrieved_at, src.cadence)}
            )
            for src in SNAPSHOT_SOURCES
            if not used_source_ids or src.source_id in used_source_ids
        ]

    has_live = any(not obs.is_illustrative for obs in filtered)
    has_illustrative = any(obs.is_illustrative for obs in filtered) if filtered else True

    return ImportFlowResponse(
        period=period,
        available_periods=available_periods,
        available_hs_codes=available_hs_codes,
        total_india_imports_usd_million=round(scope_total_usd / 1_000_000.0, 2),
        china_imports_usd_million=round(scope_china_usd / 1_000_000.0, 2),
        filtered_flow_usd_million=round(filtered_usd / 1_000_000.0, 2),
        china_dependency_pct=china_pct,
        is_illustrative=has_illustrative,
        has_live_data=has_live,
        concordance_notes=concordance_notes,
        sankey_nodes=list(nodes_map.values()),
        sankey_links=sankey_links,
        observations=filtered,
        sources=hydrated_sources,
    )
