"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  BarChart3,
  ExternalLink,
  Globe2,
  Play,
  RefreshCw,
  Search,
  ShieldCheck,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ImportSankeyChart } from "@/components/ImportSankeyChart";
import { InfoTooltip } from "@/components/InfoTooltip";
import { FreshnessBadge } from "@/components/SemanticBadge";
import { EmptyState, ErrorState, LoadingState } from "@/components/StateFeedback";
import {
  fetchImportFlows,
  fetchStrategicHsCatalog,
  fetchTradeAnalytics,
  resolveHsConcordance,
  runImportIntelligenceAgent,
} from "@/lib/api";
import type {
  AgentRunRecord,
  HsConcordanceItem,
  HsConcordanceResolution,
  ImportFlowData,
  SankeyLink,
  SectorVertical,
  TradeAnalyticsResponse,
  TradeObservation,
} from "@/types/domain";

const VERTICAL_LABELS: Record<SectorVertical, string> = {
  li_ion_battery: "Li-ion & Cathode",
  solar_pv: "Solar PV",
  critical_minerals: "Critical Minerals",
  copper_alu_silver_ree: "Cu / Al / Ag / REE",
  ewaste_pcb: "E-waste & PCB",
};

type FlowState =
  | { kind: "loading" }
  | { kind: "ready"; data: ImportFlowData }
  | { kind: "error"; message: string };

export default function ImportFlowExplorerPage() {
  const [period, setPeriod] = useState("FY26-H1");
  const [hsCode, setHsCode] = useState("all");
  const [originFilter, setOriginFilter] = useState("all");
  const [minChinaShare, setMinChinaShare] = useState(0);

  const [state, setState] = useState<FlowState>({ kind: "loading" });
  const [selectedObsIds, setSelectedObsIds] = useState<string[]>([]);
  const [selectionLabel, setSelectionLabel] = useState<string | null>(null);

  const [runningAgent, setRunningAgent] = useState(false);
  const [lastRun, setLastRun] = useState<AgentRunRecord | null>(null);
  const [runError, setRunError] = useState<string | null>(null);

  // Strategic 29-corridor catalog, trade analytics & concordance lookup
  const [catalog, setCatalog] = useState<HsConcordanceItem[]>([]);
  const [analyticsSector, setAnalyticsSector] = useState<"all" | SectorVertical>("all");
  const [analytics, setAnalytics] = useState<TradeAnalyticsResponse | null>(null);
  const [analyticsLoading, setAnalyticsLoading] = useState(true);
  const [analyticsError, setAnalyticsError] = useState<string | null>(null);

  const [concordanceQuery, setConcordanceQuery] = useState("854140");
  const [concordanceResult, setConcordanceResult] = useState<HsConcordanceResolution | null>(null);
  const [concordanceLoading, setConcordanceLoading] = useState(false);
  const [concordanceError, setConcordanceError] = useState<string | null>(null);

  const loadFlows = useCallback(async () => {
    setState((prev) => (prev.kind === "ready" ? prev : { kind: "loading" }));
    try {
      const data = await fetchImportFlows({
        period,
        hs_code: hsCode,
        origin_filter: originFilter,
        min_china_share: minChinaShare,
      });
      setState({ kind: "ready", data });
      setSelectedObsIds([]);
      setSelectionLabel(null);
    } catch (error) {
      setState({
        kind: "error",
        message: error instanceof Error ? error.message : "Failed to load import flows.",
      });
    }
  }, [period, hsCode, originFilter, minChinaShare]);

  useEffect(() => {
    void loadFlows();
  }, [loadFlows]);

  useEffect(() => {
    let active = true;
    void fetchStrategicHsCatalog()
      .then((items) => {
        if (active) setCatalog(items);
      })
      .catch(() => {
        // Dropdown gracefully retains core fallback options if catalog fetch fails.
      });
    void resolveHsConcordance("854140")
      .then((res) => {
        if (active) setConcordanceResult(res);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    setAnalyticsLoading(true);
    setAnalyticsError(null);
    void fetchTradeAnalytics(analyticsSector === "all" ? undefined : analyticsSector, true)
      .then((res) => {
        if (active) setAnalytics(res);
      })
      .catch((err) => {
        if (active) {
          setAnalyticsError(
            err instanceof Error ? err.message : "Failed to load corridor analytics."
          );
        }
      })
      .finally(() => {
        if (active) setAnalyticsLoading(false);
      });
    return () => {
      active = false;
    };
  }, [analyticsSector]);

  const handleLookupConcordance = async (codeOverride?: string) => {
    const code = (codeOverride ?? concordanceQuery).trim();
    if (!code) return;
    if (codeOverride) setConcordanceQuery(codeOverride);
    setConcordanceLoading(true);
    setConcordanceError(null);
    try {
      const res = await resolveHsConcordance(code);
      setConcordanceResult(res);
    } catch (err) {
      setConcordanceError(
        err instanceof Error ? err.message : "Concordance resolution failed."
      );
    } finally {
      setConcordanceLoading(false);
    }
  };

  const catalogByVertical = useMemo(() => {
    const grouped = new Map<SectorVertical, HsConcordanceItem[]>();
    for (const item of catalog) {
      const list = grouped.get(item.sector_vertical) ?? [];
      list.push(item);
      grouped.set(item.sector_vertical, list);
    }
    return Array.from(grouped.entries());
  }, [catalog]);

  const handleRunAgent = async (useLiveComtrade: boolean) => {
    setRunningAgent(true);
    setRunError(null);
    try {
      const runRecord = await runImportIntelligenceAgent(
        useLiveComtrade
          ? { use_live_comtrade: true, periods: ["2024"] }
          : { use_live_comtrade: false }
      );
      setLastRun(runRecord);
      if (useLiveComtrade && !runRecord.is_illustrative) {
        setPeriod("CY2024");
      } else {
        await loadFlows();
      }
    } catch (error) {
      setRunError(error instanceof Error ? error.message : "Agent run failed.");
    } finally {
      setRunningAgent(false);
    }
  };

  const handleSelectLink = (link: SankeyLink) => {
    setSelectedObsIds(link.observation_ids);
    setSelectionLabel(`${link.source} → ${link.target} (HS ${link.hs_code})`);
  };

  const handleSelectNode = (nodeName: string) => {
    if (state.kind !== "ready") return;
    const matchingLinks = state.data.sankey_links.filter(
      (l) => l.source === nodeName || l.target === nodeName
    );
    const ids = Array.from(new Set(matchingLinks.flatMap((l) => l.observation_ids)));
    setSelectedObsIds(ids);
    setSelectionLabel(`Node: ${nodeName}`);
  };

  const inspectedObservations: TradeObservation[] = useMemo(() => {
    if (state.kind !== "ready") return [];
    if (selectedObsIds.length === 0) return state.data.observations;
    return state.data.observations.filter((obs) => selectedObsIds.includes(obs.observation_id));
  }, [state, selectedObsIds]);

  const resetFilters = () => {
    setPeriod("FY26-H1");
    setHsCode("all");
    setOriginFilter("all");
    setMinChinaShare(0);
  };

  return (
    <AppShell isIllustrative={state.kind === "ready" ? state.data.is_illustrative : true}>
      <div className="space-y-6">
        <header className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-hairline)] pb-5">
          <div className="max-w-3xl space-y-1.5">
            <p className="text-xs font-semibold uppercase tracking-widest text-[var(--text-muted)]">
              Import Flow Explorer · Agent 1 Vertical Slice
            </p>
            <h1 className="text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
              India strategic import exposure &amp; China dependency flows
            </h1>
            <p className="text-sm text-[var(--text-secondary)]">
              Explore HS-coded trade flows from origin country to Indian buyer sector. Click any
              Sankey ribbon or table row to trace observations, policy levers, and source provenance.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => void handleRunAgent(false)}
              disabled={runningAgent}
              className="inline-flex items-center gap-2 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3.5 py-2 text-sm font-medium text-[var(--text-primary)] hover:bg-[var(--bg-subtle)] disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-stone-900"
            >
              {runningAgent ? (
                <RefreshCw className="h-4 w-4 animate-spin" aria-hidden="true" />
              ) : (
                <Play className="h-4 w-4" aria-hidden="true" />
              )}
              Run Import Intelligence Agent
            </button>
            <button
              type="button"
              onClick={() => void handleRunAgent(true)}
              disabled={runningAgent}
              className="inline-flex items-center gap-2 rounded-lg bg-stone-900 px-4 py-2 text-sm font-medium text-white hover:bg-stone-800 disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-stone-900"
            >
              <Globe2 className="h-4 w-4" aria-hidden="true" />
              Fetch Live UN Comtrade (CY2024)
            </button>
          </div>
        </header>

        {lastRun && (
          <div
            role="status"
            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-300 bg-emerald-50 p-4 text-xs text-emerald-950"
          >
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 shrink-0 text-[var(--semantic-validated)]" aria-hidden="true" />
              <span>
                <strong>Agent run {lastRun.run_id} completed</strong> ({lastRun.source_mode},{" "}
                {lastRun.duration_ms} ms): ingested {lastRun.observations_ingested} observations,
                emitted {lastRun.findings_emitted} dependency findings.
              </span>
            </div>
            <Link href="/observatory" className="font-semibold underline">
              Inspect in Agent Observatory →
            </Link>
          </div>
        )}

        {runError && (
          <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-900">
            {runError}
          </p>
        )}

        <section
          aria-label="Import flow filters"
          className="grid grid-cols-1 gap-3 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 md:grid-cols-4"
        >
          <label className="block">
            <span className="text-xs font-medium text-[var(--text-muted)]">Reporting Period</span>
            <select
              value={period}
              onChange={(e) => setPeriod(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-3 py-1.5 text-sm"
            >
              {state.kind === "ready" ? (
                state.data.available_periods.map((p) => (
                  <option key={p} value={p}>
                    {p.startsWith("CY") ? `${p} (UN Comtrade Live)` : p}
                  </option>
                ))
              ) : (
                <>
                  <option value="FY26-H1">FY26-H1</option>
                  <option value="FY25">FY25</option>
                </>
              )}
              <option value="all">All Periods Combined (CY + FY)</option>
            </select>
          </label>

          <label className="block">
            <span className="text-xs font-medium text-[var(--text-muted)]">
              HS Code ({catalog.length > 0 ? `${catalog.length} Strategic HS 2022` : "HS 2022"})
            </span>
            <select
              value={hsCode}
              onChange={(e) => setHsCode(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-3 py-1.5 text-sm"
            >
              <option value="all">All Tracked HS Codes</option>
              {catalogByVertical.length > 0 ? (
                catalogByVertical.map(([vertical, items]) => (
                  <optgroup key={vertical} label={VERTICAL_LABELS[vertical] ?? vertical}>
                    {items.map((item) => (
                      <option key={item.hs_code_8} value={item.hs_code_8}>
                        {item.hs_code_8} · {item.commodity_label}
                      </option>
                    ))}
                  </optgroup>
                ))
              ) : (
                <>
                  <option value="85076000">85076000 · Li-ion Cells/Packs</option>
                  <option value="28369100">28369100 · Lithium Carbonates</option>
                  <option value="28252000">28252000 · Lithium Hydroxide</option>
                  <option value="85414300">85414300 · Solar PV Modules</option>
                  <option value="70071900">70071900 · Solar Glass</option>
                </>
              )}
            </select>
          </label>

          <label className="block">
            <span className="text-xs font-medium text-[var(--text-muted)]">Origin Filter</span>
            <select
              value={originFilter}
              onChange={(e) => setOriginFilter(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-3 py-1.5 text-sm"
            >
              <option value="all">China + Rest of World</option>
              <option value="china_only">China Imports Only</option>
              <option value="non_china">Rest of World Only</option>
            </select>
          </label>

          <label className="block">
            <span className="flex items-center justify-between text-xs font-medium text-[var(--text-muted)]">
              <span>Min China Share</span>
              <span className="font-mono font-semibold text-[var(--text-primary)]">
                {minChinaShare}%
              </span>
            </span>
            <input
              type="range"
              min={0}
              max={85}
              step={5}
              value={minChinaShare}
              onChange={(e) => setMinChinaShare(Number(e.target.value))}
              className="mt-3 w-full accent-amber-700"
            />
          </label>
        </section>

        {state.kind === "loading" && <LoadingState message="Building HS trade flow graph..." />}

        {state.kind === "error" && (
          <ErrorState
            title="Import Flow API unavailable"
            message={state.message}
            onRetry={() => void loadFlows()}
          />
        )}

        {state.kind === "ready" && state.data.observations.length === 0 && (
          <EmptyState
            title="No trade observations match your active filters"
            description="Lower the China share threshold or select another reporting period / HS code."
            onReset={resetFilters}
          />
        )}

        {state.kind === "ready" && state.data.observations.length > 0 && (
          <>
            {state.data.has_live_data && !state.data.is_illustrative ? (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-950">
                <span className="flex items-center gap-2 font-medium">
                  <ShieldCheck className="h-4 w-4 text-[var(--semantic-validated)]" aria-hidden="true" />
                  Live Verified UN Comtrade Data ({state.data.period}) — Official Calendar-Year Statistics
                </span>
                <span className="font-mono">is_illustrative: false</span>
              </div>
            ) : (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-300 bg-amber-50 px-4 py-2.5 text-xs text-amber-950">
                <span className="flex items-center gap-2 font-medium">
                  <AlertTriangle className="h-4 w-4 text-[var(--semantic-import-exposure)]" aria-hidden="true" />
                  {state.data.has_live_data
                    ? "Mixed Live UN Comtrade (CY) + Illustrative Snapshot (FY) — filter by single period for apples-to-apples totals."
                    : "Illustrative Fallback Snapshot — click 'Fetch Live UN Comtrade (CY2024)' above to ingest real official UN data."}
                </span>
              </div>
            )}

            <section
              aria-label="Filtered trade summary"
              className="grid grid-cols-1 gap-4 sm:grid-cols-3"
            >
              <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
                <p className="text-xs font-medium text-[var(--text-muted)]">
                  Scope Total Imports ({state.data.period})
                </p>
                <p className="mt-1 text-2xl font-semibold text-[var(--text-primary)]">
                  ${state.data.total_india_imports_usd_million.toLocaleString("en-US")}M
                </p>
                {originFilter !== "all" && (
                  <p className="mt-0.5 text-[11px] text-[var(--text-muted)]">
                    Filtered flow: ${state.data.filtered_flow_usd_million.toLocaleString("en-US")}M
                  </p>
                )}
              </div>
              <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
                <p className="text-xs font-medium text-[var(--text-muted)]">China-Origin Value</p>
                <p className="mt-1 text-2xl font-semibold text-[var(--semantic-import-exposure)]">
                  ${state.data.china_imports_usd_million.toLocaleString("en-US")}M
                </p>
              </div>
              <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
                <p className="flex items-center text-xs font-medium text-[var(--text-muted)]">
                  China Share of Scope Total
                  <InfoTooltip
                    label="China Concentration Share"
                    explanation="Calculated strictly as China USD imports divided by total India USD imports for the active period and HS scope—even when viewing a single origin filter. Physical weights/units are tracked separately."
                  />
                </p>
                <p className="mt-1 text-2xl font-semibold text-[var(--text-primary)]">
                  {state.data.china_dependency_pct !== null
                    ? `${state.data.china_dependency_pct.toFixed(1)}%`
                    : "unknown"}
                </p>
              </div>
            </section>

            <section
              aria-label="Interactive import flow Sankey"
              className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-6"
            >
              <ImportSankeyChart
                nodes={state.data.sankey_nodes}
                links={state.data.sankey_links}
                onSelectLink={handleSelectLink}
                onSelectNode={handleSelectNode}
              />
            </section>

            {state.data.concordance_notes.length > 0 && (
              <section
                aria-label="HS concordance notes"
                className="rounded-xl border border-amber-200 bg-amber-50/70 p-4 text-xs text-amber-950"
              >
                <div className="flex items-center gap-2 font-semibold">
                  <AlertTriangle className="h-4 w-4 text-[var(--semantic-import-exposure)]" aria-hidden="true" />
                  HS Revision &amp; Concordance Controls
                </div>
                <ul className="mt-2 list-disc space-y-1 pl-5">
                  {state.data.concordance_notes.map((note) => (
                    <li key={note}>{note}</li>
                  ))}
                </ul>
              </section>
            )}

            <section
              aria-label="Trade observation provenance table"
              className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-6 space-y-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="flex items-center gap-2 text-base font-semibold text-[var(--text-primary)]">
                    <Globe2 className="h-4 w-4 text-[var(--semantic-import-exposure)]" aria-hidden="true" />
                    {selectionLabel
                      ? `Selected Flow Observations — ${selectionLabel}`
                      : `Underlying Trade Observations (${inspectedObservations.length})`}
                  </h2>
                  <p className="text-xs text-[var(--text-secondary)]">
                    Click any Sankey flow above to isolate its rows, or reset selection to view all.
                  </p>
                </div>
                {selectionLabel && (
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedObsIds([]);
                      setSelectionLabel(null);
                    }}
                    className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-3 py-1 text-xs font-medium"
                  >
                    Show all {state.data.observations.length} rows
                  </button>
                )}
              </div>

              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-[var(--border-hairline)] bg-[var(--bg-subtle)] text-[var(--text-muted)]">
                      <th className="px-3 py-2 font-medium">HS Code</th>
                      <th className="px-3 py-2 font-medium">Commodity</th>
                      <th className="px-3 py-2 font-medium">Period</th>
                      <th className="px-3 py-2 font-medium">Origin</th>
                      <th className="px-3 py-2 font-medium">Value (USD M)</th>
                      <th className="px-3 py-2 font-medium">Value (INR Cr)</th>
                      <th className="px-3 py-2 font-medium">Physical Qty</th>
                      <th className="px-3 py-2 font-medium">Policy Levers</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-hairline)]">
                    {inspectedObservations.map((obs) => (
                      <tr key={obs.observation_id} className="hover:bg-[var(--bg-canvas)]">
                        <td className="px-3 py-2.5 font-mono">
                          {obs.hs_code}
                          <div className="text-[10px] text-[var(--text-muted)]">{obs.hs_revision}</div>
                        </td>
                        <td className="px-3 py-2.5 font-medium text-[var(--text-primary)]">
                          {obs.commodity_name}
                        </td>
                        <td className="px-3 py-2.5 font-mono">{obs.period}</td>
                        <td className="px-3 py-2.5">
                          <span
                            className={`rounded px-2 py-0.5 font-medium ${
                              obs.is_china
                                ? "bg-amber-100 text-amber-900"
                                : "bg-slate-100 text-slate-800"
                            }`}
                          >
                            {obs.origin_country}
                          </span>
                        </td>
                        <td className="px-3 py-2.5 font-mono font-semibold">
                          {obs.import_value_usd !== null
                            ? `$${(obs.import_value_usd / 1e6).toFixed(1)}M`
                            : "unknown"}
                        </td>
                        <td className="px-3 py-2.5 font-mono">
                          {obs.import_value_inr_crore !== null
                            ? `₹${obs.import_value_inr_crore.toLocaleString("en-IN")}`
                            : "unknown"}
                        </td>
                        <td className="px-3 py-2.5 text-[var(--text-muted)]">
                          {obs.quantity !== null
                            ? `${obs.quantity} ${obs.quantity_unit ?? ""}`
                            : "unknown"}
                        </td>
                        <td className="px-3 py-2.5">
                          <div className="flex flex-wrap gap-1">
                            {obs.policy_levers.map((lever) => (
                              <span
                                key={lever}
                                className="rounded bg-[var(--bg-subtle)] px-1.5 py-0.5 text-[10px]"
                              >
                                {lever}
                              </span>
                            ))}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="border-t border-[var(--border-hairline)] pt-3 text-xs text-[var(--text-secondary)]">
                {state.data.sources.map((src) => (
                  <div key={src.source_id} className="flex flex-wrap items-center justify-between gap-2">
                    <span>
                      <strong>Source:</strong> {src.title} ({src.publisher}) · Published{" "}
                      {src.publication_date ?? "unknown"} · Retrieved {src.retrieved_at.slice(0, 10)}
                    </span>
                    <div className="flex items-center gap-2">
                      <FreshnessBadge freshness={src.freshness} />
                      <a
                        href={src.canonical_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 underline"
                      >
                        Portal <ExternalLink className="h-3 w-3" aria-hidden="true" />
                      </a>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          </>
        )}

        <section
          aria-label="Strategic corridor analytics"
          className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-6 space-y-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="flex items-center gap-2 text-base font-semibold text-[var(--text-primary)]">
                <BarChart3 className="h-4 w-4 text-[var(--semantic-import-exposure)]" aria-hidden="true" />
                Strategic Corridor Analytics ({analytics?.corridor_count ?? 0} HS Corridors)
              </h2>
              <p className="text-xs text-[var(--text-secondary)]">
                Concentration (HHI), unit values ($/t), 2-way balance, mirror discrepancy, and CAGR
                computed deterministically from PostgreSQL trade observations. Click a row to filter
                the Sankey explorer above.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-1.5 text-xs">
              {(["all", ...Object.keys(VERTICAL_LABELS)] as Array<"all" | SectorVertical>).map(
                (vert) => (
                  <button
                    key={vert}
                    type="button"
                    onClick={() => setAnalyticsSector(vert)}
                    className={`rounded-lg border px-2.5 py-1 font-medium ${
                      analyticsSector === vert
                        ? "border-slate-900 bg-slate-900 text-white"
                        : "border-[var(--border-hairline)] bg-[var(--bg-canvas)] text-[var(--text-secondary)]"
                    }`}
                  >
                    {vert === "all" ? "All 5 Verticals" : VERTICAL_LABELS[vert]}
                  </button>
                )
              )}
            </div>
          </div>

          {analyticsLoading ? (
            <LoadingState message="Computing corridor analytics..." />
          ) : analyticsError ? (
            <ErrorState message={analyticsError} />
          ) : !analytics || analytics.items.length === 0 ? (
            <EmptyState
              title="No corridors match this sector filter"
              description="Select another vertical or run Live UN Comtrade sync."
            />
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-[var(--border-hairline)] bg-[var(--bg-subtle)] text-[var(--text-muted)]">
                      <th className="px-3 py-2 font-medium">HS Code / Corridor</th>
                      <th className="px-3 py-2 font-medium">Imports (USD M)</th>
                      <th className="px-3 py-2 font-medium">Exports (USD M)</th>
                      <th className="px-3 py-2 font-medium">China Share</th>
                      <th className="px-3 py-2 font-medium">Unit Value ($/t)</th>
                      <th className="px-3 py-2 font-medium">HHI / Basis</th>
                      <th className="px-3 py-2 font-medium">CAGR / Mirror Gap</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-hairline)]">
                    {analytics.items.map((item) => (
                      <tr
                        key={item.hs_code}
                        onClick={() => setHsCode(item.hs_code)}
                        className="cursor-pointer hover:bg-[var(--bg-canvas)]"
                      >
                        <td className="px-3 py-2.5">
                          <div className="flex items-center gap-1.5">
                            <span className="font-mono font-semibold">{item.hs_code}</span>
                            <span
                              className={`rounded px-1.5 py-0.5 text-[10px] font-medium ${
                                item.has_live_data
                                  ? "bg-emerald-50 text-emerald-900"
                                  : "bg-slate-100 text-slate-700"
                              }`}
                            >
                              {item.has_live_data ? "Live Data" : "No Obs / Pending"}
                            </span>
                          </div>
                          <div className="font-medium text-[var(--text-primary)]">
                            {item.commodity_name}
                          </div>
                          <div className="text-[10px] text-[var(--text-muted)]">
                            {VERTICAL_LABELS[item.sector_vertical as SectorVertical] ??
                              item.sector_vertical}{" "}
                            · {item.period_range}
                          </div>
                        </td>
                        <td className="px-3 py-2.5 font-mono">
                          {item.total_import_usd !== null
                            ? item.total_import_usd > 0 && item.total_import_usd < 100_000
                              ? `$${Math.round(item.total_import_usd).toLocaleString("en-US")}`
                              : `$${(item.total_import_usd / 1e6).toFixed(1)}M`
                            : "unknown"}
                        </td>
                        <td className="px-3 py-2.5 font-mono">
                          {item.total_export_usd !== null
                            ? item.total_export_usd > 0 && item.total_export_usd < 100_000
                              ? `$${Math.round(item.total_export_usd).toLocaleString("en-US")}`
                              : `$${(item.total_export_usd / 1e6).toFixed(1)}M`
                            : "unknown"}
                        </td>
                        <td className="px-3 py-2.5 font-mono font-semibold">
                          {item.china_share_pct !== null
                            ? `${item.china_share_pct.toFixed(1)}%`
                            : "unknown"}
                        </td>
                        <td className="px-3 py-2.5 font-mono">
                          {item.unit_value_usd_per_t !== null
                            ? `$${Math.round(item.unit_value_usd_per_t).toLocaleString("en-US")}/t`
                            : "unknown"}
                        </td>
                        <td className="px-3 py-2.5">
                          <div className="font-mono font-semibold">
                            {item.hhi_score !== null ? Math.round(item.hhi_score) : "unknown"}
                          </div>
                          <div className="text-[10px] text-[var(--text-muted)]">
                            {item.hhi_basis}
                          </div>
                        </td>
                        <td className="px-3 py-2.5 font-mono text-[11px]">
                          <div>
                            CAGR:{" "}
                            {item.cagr_pct !== null ? `${item.cagr_pct.toFixed(1)}%` : "unknown"}
                          </div>
                          <div className="text-[var(--text-muted)]">
                            Mirror:{" "}
                            {item.mirror_gap_pct !== null
                              ? `${item.mirror_gap_pct.toFixed(1)}%`
                              : "n/a"}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {analytics.methodology_notes.length > 0 && (
                <ul className="list-disc space-y-1 border-t border-[var(--border-hairline)] pt-3 pl-5 text-[11px] text-[var(--text-muted)]">
                  {analytics.methodology_notes.map((note) => (
                    <li key={note}>{note}</li>
                  ))}
                </ul>
              )}
            </>
          )}
        </section>

        <section
          aria-label="HS concordance lookup"
          className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-6 space-y-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="flex items-center gap-2 text-base font-semibold text-[var(--text-primary)]">
                <Search className="h-4 w-4 text-[var(--text-secondary)]" aria-hidden="true" />
                HS 2012 / 2017 ↔ HS 2022 Concordance Lookup
              </h2>
              <p className="text-xs text-[var(--text-secondary)]">
                Resolve legacy 6-digit or 8-digit customs headings (such as pre-2022 Solar PV{" "}
                <code>854140</code> or battery scrap <code>854810</code>) to HS 2022 strategic
                corridors without double-counting splits.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-1.5 text-xs">
              {["854140", "854810", "28369100", "28429090"].map((preset) => (
                <button
                  key={preset}
                  type="button"
                  onClick={() => void handleLookupConcordance(preset)}
                  className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-2.5 py-1 font-mono text-[11px] hover:bg-[var(--bg-subtle)]"
                >
                  Try {preset}
                </button>
              ))}
            </div>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              void handleLookupConcordance();
            }}
            className="flex flex-wrap items-center gap-2"
          >
            <input
              type="text"
              value={concordanceQuery}
              onChange={(e) => setConcordanceQuery(e.target.value)}
              placeholder="Enter 6- or 8-digit HS code (e.g. 854140, 854810)"
              aria-label="HS code for concordance lookup"
              className="w-72 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-3 py-1.5 font-mono text-sm"
            />
            <button
              type="submit"
              disabled={concordanceLoading}
              className="rounded-lg bg-slate-900 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
            >
              {concordanceLoading ? "Resolving…" : "Resolve HS Mapping"}
            </button>
          </form>

          {concordanceError && (
            <p role="alert" className="text-xs text-red-700">
              {concordanceError}
            </p>
          )}

          {concordanceResult && (
            <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-4 text-xs space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono font-semibold text-[var(--text-primary)]">
                  Query: {concordanceResult.query_code}
                </span>
                <span
                  className={`rounded px-2 py-0.5 font-medium ${
                    concordanceResult.matched
                      ? "bg-emerald-50 text-emerald-900"
                      : "bg-amber-50 text-amber-900"
                  }`}
                >
                  {concordanceResult.matched
                    ? `Mapped (${concordanceResult.related_hs2022_targets.length} HS 2022 target${
                        concordanceResult.related_hs2022_targets.length === 1 ? "" : "s"
                      })`
                    : "Not in Strategic Catalog"}
                </span>
              </div>
              <p className="text-[var(--text-secondary)]">{concordanceResult.resolution_note}</p>
              {concordanceResult.related_hs2022_targets.length > 0 && (
                <div className="grid grid-cols-1 gap-2 pt-1 md:grid-cols-2">
                  {concordanceResult.related_hs2022_targets.map((target) => (
                    <div
                      key={target.hs_code_8}
                      className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-3 space-y-1"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-[var(--text-primary)]">
                          HS 2022: {target.hs_code_8}
                        </span>
                        <span className="rounded bg-[var(--bg-subtle)] px-1.5 py-0.5 font-mono text-[10px]">
                          {target.split_merge_flag}
                        </span>
                      </div>
                      <div className="font-medium">{target.commodity_label}</div>
                      <div className="text-[11px] text-[var(--text-muted)]">
                        HS 2017: {target.hs2017_code ?? "n/a"} · HS 2012:{" "}
                        {target.hs2012_code ?? "n/a"}
                      </div>
                      <div className="text-[11px] text-[var(--text-secondary)]">
                        {target.concordance_note}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </section>
      </div>
    </AppShell>
  );
}
