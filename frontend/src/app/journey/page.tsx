"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Cpu,
  FlaskConical,
  GitBranch,
  Layers,
  Play,
  ShieldAlert,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { MaterialChainFlow } from "@/components/MaterialChainFlow";
import { ProcessRouteCompareChart } from "@/components/ProcessRouteCompareChart";
import { FreshnessBadge, ScoreStatusBadge, TrlBadge } from "@/components/SemanticBadge";
import { EmptyState, ErrorState, LoadingState } from "@/components/StateFeedback";
import {
  fetchMaterialToMarketChain,
  fetchRecyclingRoutes,
  runSharedIntelligencePipeline,
} from "@/lib/api";
import type {
  HydratedMaterialLink,
  MaterialToMarketChainResponse,
  MaterialToMarketNode,
  ProcessStage,
  RecyclingRouteComparisonResponse,
  SharedPipelineRunResponse,
} from "@/types/domain";

type PageState =
  | {
      kind: "loading";
    }
  | {
      kind: "ready";
      chain: MaterialToMarketChainResponse;
      recycling: RecyclingRouteComparisonResponse;
    }
  | {
      kind: "error";
      message: string;
    };

export default function MaterialJourneyStudioPage() {
  const [state, setState] = useState<PageState>({ kind: "loading" });
  const [agentFilter, setAgentFilter] = useState<
    "all" | "import_intelligence" | "advanced_recycling" | "manufacturing_opportunity"
  >("all");
  const [selectedNode, setSelectedNode] = useState<MaterialToMarketNode | null>(null);
  const [selectedLink, setSelectedLink] = useState<HydratedMaterialLink | null>(null);
  const [selectedRouteId, setSelectedRouteId] = useState<string>("route-li-hydromet-commercial");
  const [selectedStageOrder, setSelectedStageOrder] = useState<number>(6);

  const [runningPipeline, setRunningPipeline] = useState(false);
  const [pipelineResult, setPipelineResult] = useState<SharedPipelineRunResponse | null>(null);
  const [pipelineError, setPipelineError] = useState<string | null>(null);

  // Scenario simulation controls (explicitly separated from verified source records)
  const [blackMassTpa, setBlackMassTpa] = useState<number>(2000);
  const [liGradePct, setLiGradePct] = useState<number>(2.8);
  const [recoveryOverridePct, setRecoveryOverridePct] = useState<number>(85);

  const loadStudio = useCallback(async () => {
    setState({ kind: "loading" });
    try {
      const [chain, recycling] = await Promise.all([
        fetchMaterialToMarketChain("corridor-li-ion-lfp"),
        fetchRecyclingRoutes({ vertical: "li_ion_lfp" }),
      ]);
      setState({ kind: "ready", chain, recycling });
      setSelectedNode((prev) => prev ?? chain.nodes[0] ?? null);
    } catch (error) {
      setState({
        kind: "error",
        message:
          error instanceof Error ? error.message : "Failed to load Material Journey Studio.",
      });
    }
  }, []);

  useEffect(() => {
    void loadStudio();
  }, [loadStudio]);

  const handleRunPipeline = async () => {
    setRunningPipeline(true);
    setPipelineError(null);
    try {
      const res = await runSharedIntelligencePipeline({
        use_live_comtrade: false,
        use_live_literature: false,
      });
      setPipelineResult(res);
      await loadStudio();
    } catch (error) {
      setPipelineError(
        error instanceof Error ? error.message : "Shared intelligence pipeline run failed."
      );
    } finally {
      setRunningPipeline(false);
    }
  };

  const activeRoute = useMemo(() => {
    if (state.kind !== "ready") return null;
    return (
      state.recycling.routes.find((r) => r.route_id === selectedRouteId) ??
      state.recycling.routes[0] ??
      null
    );
  }, [state, selectedRouteId]);

  const activeStage: ProcessStage | null = useMemo(() => {
    if (!activeRoute) return null;
    return (
      activeRoute.stages.find((s) => s.stage_order === selectedStageOrder) ??
      activeRoute.stages[0] ??
      null
    );
  }, [activeRoute, selectedStageOrder]);

  // Deterministic stoichiometric conversion: 1 kg Li => 5.323 kg Li2CO3
  const scenarioLi2co3Tpa = useMemo(() => {
    const liContainedTpa = blackMassTpa * (liGradePct / 100);
    const liRecoveredTpa = liContainedTpa * (recoveryOverridePct / 100);
    return Number((liRecoveredTpa * 5.323).toFixed(1));
  }, [blackMassTpa, liGradePct, recoveryOverridePct]);

  const inspectedFindings = useMemo(() => {
    if (state.kind !== "ready") return [];
    const targetIds = new Set(
      selectedLink
        ? selectedLink.finding_ids
        : selectedNode
          ? selectedNode.finding_ids
          : []
    );
    return state.chain.findings.filter((f) => targetIds.has(f.finding_id));
  }, [state, selectedNode, selectedLink]);

  return (
    <AppShell isIllustrative={state.kind === "ready" ? !state.chain.has_live_trade_data : true}>
      <div className="space-y-8">
        <header className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-hairline)] pb-5">
          <div className="max-w-3xl space-y-1.5">
            <p className="text-xs font-semibold uppercase tracking-widest text-[var(--text-muted)]">
              Material Journey Studio · Flagship Li-ion / LFP Corridor
            </p>
            <h1 className="text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
              Chinese imports → Recycling recovery → Indian battery manufacturing
            </h1>
            <p className="text-sm text-[var(--text-secondary)]">
              Inspect verified import exposure (Agent 1), competing black-mass recovery routes with
              strict lab vs. commercial boundaries (Agent 2), and purity-gated manufacturing
              candidates (Agent 3).
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {state.kind === "ready" && (
              <span
                className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium ${
                  state.chain.has_live_trade_data
                    ? "border-emerald-300 bg-emerald-50 text-emerald-900"
                    : "border-amber-300 bg-amber-50 text-amber-900"
                }`}
              >
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                {state.chain.has_live_trade_data
                  ? "Live UN Comtrade + Curated Tech Benchmarks"
                  : "Curated Baseline Fixtures"}
              </span>
            )}
            <button
              type="button"
              onClick={() => void handleRunPipeline()}
              disabled={runningPipeline}
              className="inline-flex items-center gap-1.5 rounded-lg bg-stone-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-stone-800 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" aria-hidden="true" />
              {runningPipeline ? "Running Agents 1 → 2 → 3..." : "Sync Agents 1 → 2 → 3"}
            </button>
          </div>
        </header>

        {pipelineError && (
          <div className="rounded-xl border border-red-300 bg-red-50 p-3 text-xs text-red-900">
            {pipelineError}
          </div>
        )}

        {pipelineResult && (
          <div className="rounded-xl border border-emerald-300 bg-emerald-50 p-3 text-xs text-emerald-950">
            <strong>Pipeline Run {pipelineResult.pipeline_run_id} completed:</strong>{" "}
            {pipelineResult.agent_runs.map((r) => `${r.agent_id} (${r.duration_ms} ms)`).join(" → ")} ·{" "}
            {pipelineResult.material_links_count} traceable links ·{" "}
            {pipelineResult.manufacturing_candidates_count} manufacturing candidates updated.
          </div>
        )}

        {state.kind === "loading" && (
          <LoadingState message="Loading Material-to-Market graph, process routes, and evidence..." />
        )}

        {state.kind === "error" && (
          <ErrorState
            title="Material Journey Studio unavailable"
            message={state.message}
            onRetry={() => void loadStudio()}
          />
        )}

        {state.kind === "ready" && (
          <div className="space-y-10">
            {/* Boundary & Specification Gate Warnings */}
            {state.chain.boundary_warnings.length > 0 && (
              <section
                aria-label="Technical and economic boundary warnings"
                className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950"
              >
                <div className="flex items-center gap-2 font-semibold">
                  <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>Specification, Scale &amp; Financial Uncertainty Gates</span>
                </div>
                <ul className="mt-2 list-disc space-y-1 pl-5">
                  {state.chain.boundary_warnings.map((w) => (
                    <li key={w}>{w}</li>
                  ))}
                </ul>
              </section>
            )}

            {/* Section 1: Interactive React Flow Material-to-Market Graph + Inspector */}
            <section aria-label="Material-to-market graph" className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="flex items-center gap-2 text-lg font-semibold text-[var(--text-primary)]">
                    <GitBranch className="h-4 w-4 text-[var(--semantic-emerging)]" aria-hidden="true" />
                    Unified Material-to-Market Dependency Graph
                  </h2>
                  <p className="text-xs text-[var(--text-secondary)]">
                    Click any node or edge to inspect underlying provenance, purity limits &amp; missing metrics.
                  </p>
                </div>

                <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter graph by agent layer">
                  {(
                    [
                      ["all", "All Agents (1 → 2 → 3)"],
                      ["import_intelligence", "Agent 1: Imports"],
                      ["advanced_recycling", "Agent 2: Recycling"],
                      ["manufacturing_opportunity", "Agent 3: Manufacturing"],
                    ] as const
                  ).map(([val, label]) => (
                    <button
                      key={val}
                      type="button"
                      onClick={() => setAgentFilter(val)}
                      className={`rounded-lg border px-2.5 py-1 text-xs font-medium ${
                        agentFilter === val
                          ? "border-stone-900 bg-stone-900 text-white"
                          : "border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)]"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
                <div className="lg:col-span-2">
                  <MaterialChainFlow
                    nodes={state.chain.nodes}
                    links={state.chain.links}
                    agentFilter={agentFilter}
                    selectedEntityId={selectedNode?.entity_id ?? null}
                    selectedLinkId={selectedLink?.link_id ?? null}
                    onSelectNode={(node) => {
                      setSelectedLink(null);
                      setSelectedNode(node);
                    }}
                    onSelectLink={(link) => {
                      setSelectedNode(null);
                      setSelectedLink(link);
                    }}
                  />
                </div>

                {/* Live Evidence & Edge Inspector */}
                <aside
                  aria-label="Graph selection provenance inspector"
                  className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5 text-xs"
                >
                  {selectedLink ? (
                    <div className="space-y-3">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-[11px] uppercase text-[var(--text-muted)]">
                          Edge · {selectedLink.relationship_type}
                        </span>
                        <FreshnessBadge freshness={selectedLink.freshness} />
                      </div>
                      <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                        {selectedLink.from_label} → {selectedLink.to_label}
                      </h3>
                      <p className="text-[var(--text-secondary)]">{selectedLink.stage_label}</p>
                      <div className="rounded-lg bg-[var(--bg-subtle)] p-2.5 font-mono text-[11px]">
                        Confidence: {(selectedLink.confidence_score * 100).toFixed(0)}% · Type:{" "}
                        {selectedLink.claim_type} · Agent: {selectedLink.agent_id}
                      </div>
                      <div>
                        <p className="font-semibold text-[var(--text-primary)]">Explicit Assumptions</p>
                        <ul className="mt-1 list-disc space-y-1 pl-4 text-[var(--text-secondary)]">
                          {selectedLink.assumptions.map((a) => (
                            <li key={a}>{a}</li>
                          ))}
                        </ul>
                      </div>
                      <div className="border-t border-[var(--border-hairline)] pt-2 text-[11px] text-[var(--text-muted)]">
                        Source: {selectedLink.source_title}
                      </div>
                    </div>
                  ) : selectedNode ? (
                    <div className="space-y-3">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-[11px] uppercase text-[var(--text-muted)]">
                          {selectedNode.node_role.replaceAll("_", " ")} · {selectedNode.agent_id}
                        </span>
                        <span
                          className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                            selectedNode.is_illustrative
                              ? "border-amber-300 bg-amber-50 text-amber-900"
                              : "border-emerald-300 bg-emerald-50 text-emerald-900"
                          }`}
                        >
                          {selectedNode.is_illustrative ? "Curated / Illustrative" : "Live Sourced"}
                        </span>
                      </div>
                      <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                        {selectedNode.label}
                      </h3>

                      {Object.keys(selectedNode.key_metrics).length > 0 && (
                        <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-2.5">
                          <p className="mb-1 text-[11px] font-semibold text-[var(--text-muted)]">
                            Tracked Metrics
                          </p>
                          <dl className="space-y-1">
                            {Object.entries(selectedNode.key_metrics).map(([k, v]) => (
                              <div key={k} className="flex justify-between gap-2">
                                <dt className="text-[var(--text-secondary)]">{k}</dt>
                                <dd className="font-mono font-semibold text-[var(--text-primary)]">
                                  {String(v)}
                                </dd>
                              </div>
                            ))}
                          </dl>
                        </div>
                      )}

                      {selectedNode.unknown_metrics.length > 0 && (
                        <div className="rounded-lg border border-amber-200 bg-amber-50/70 p-2.5">
                          <p className="font-semibold text-amber-950">Marked Unknown (No Fabrication)</p>
                          <p className="mt-0.5 text-amber-900">
                            {selectedNode.unknown_metrics.join(" · ")}
                          </p>
                        </div>
                      )}

                      <div className="space-y-2">
                        <p className="font-semibold text-[var(--text-primary)]">
                          Linked Evidence ({inspectedFindings.length})
                        </p>
                        {inspectedFindings.length === 0 ? (
                          <p className="text-[var(--text-muted)]">
                            No direct findings attached to this node yet.
                          </p>
                        ) : (
                          inspectedFindings.map((f) => (
                            <div
                              key={f.finding_id}
                              className="rounded-lg border border-[var(--border-hairline)] p-2.5"
                            >
                              <p className="font-semibold text-[var(--text-primary)]">{f.title}</p>
                              <p className="mt-1 text-[var(--text-secondary)]">{f.claim}</p>
                              <p className="mt-1 font-mono text-[10px] text-[var(--text-muted)]">
                                Source: {f.source_id} · Conf {(f.confidence_score * 100).toFixed(0)}%
                              </p>
                            </div>
                          ))
                        )}
                      </div>
                    </div>
                  ) : (
                    <EmptyState
                      title="Select a node or edge"
                      description="Click any node or relationship edge on the Material-to-Market canvas to inspect its provenance."
                    />
                  )}
                </aside>
              </div>
            </section>

            {/* Section 2: Agent 2 Competing Recycling Routes & Scenario Sensitivity */}
            <section
              aria-label="Competing recycling routes and stage explorer"
              className="space-y-4 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-6"
            >
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-hairline)] pb-4">
                <div>
                  <h2 className="flex items-center gap-2 text-lg font-semibold text-[var(--text-primary)]">
                    <FlaskConical className="h-4 w-4 text-[var(--semantic-env-impact)]" aria-hidden="true" />
                    Agent 2 — Competing Li-ion / LFP Recycling Routes
                  </h2>
                  <p className="text-xs text-[var(--text-secondary)]">
                    Compare commercial hydrometallurgy vs. pilot direct relithiation vs. pyrometallurgy without conflating lab yields and plant performance.
                  </p>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {state.recycling.routes.map((rt) => (
                    <button
                      key={rt.route_id}
                      type="button"
                      onClick={() => {
                        setSelectedRouteId(rt.route_id);
                        setSelectedStageOrder(rt.stages[0]?.stage_order ?? 1);
                      }}
                      className={`rounded-lg border px-3 py-1.5 text-xs font-medium ${
                        activeRoute?.route_id === rt.route_id
                          ? "border-stone-900 bg-stone-900 text-white"
                          : "border-[var(--border-hairline)] bg-[var(--bg-canvas)] text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)]"
                      }`}
                    >
                      {rt.route_id === "route-li-hydromet-commercial"
                        ? "Hydromet (TRL 8)"
                        : rt.route_id === "route-lfp-direct-pilot"
                          ? "Direct LFP (TRL 5)"
                          : "Pyromet + Slag (TRL 9)"}
                    </button>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-4">
                  <ProcessRouteCompareChart
                    routes={state.recycling.routes}
                    selectedRouteId={activeRoute?.route_id ?? null}
                    onSelectRoute={(rid) => {
                      setSelectedRouteId(rid);
                      const matched = state.recycling.routes.find((r) => r.route_id === rid);
                      setSelectedStageOrder(matched?.stages[0]?.stage_order ?? 1);
                    }}
                  />
                </div>

                {activeRoute && (
                  <div className="space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                          {activeRoute.route_name}
                        </h3>
                        <p className="text-xs text-[var(--text-secondary)]">
                          Feedstock basis: {activeRoute.feedstock_basis}
                        </p>
                      </div>
                      <TrlBadge scale={activeRoute.trl_scale} />
                    </div>

                    {activeRoute.boundary_notes && (
                      <div className="rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-950">
                        {activeRoute.boundary_notes}
                      </div>
                    )}

                    {/* Stage Strip */}
                    <div>
                      <p className="mb-2 text-xs font-semibold text-[var(--text-primary)]">
                        8-Stage Material Journey (click stage for reagents &amp; utilities)
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {activeRoute.stages.map((st) => (
                          <button
                            key={st.stage_order}
                            type="button"
                            onClick={() => setSelectedStageOrder(st.stage_order)}
                            className={`rounded-md border px-2.5 py-1.5 text-left text-[11px] ${
                              activeStage?.stage_order === st.stage_order
                                ? "border-stone-900 bg-stone-900 text-white"
                                : "border-[var(--border-hairline)] bg-[var(--bg-canvas)] text-[var(--text-primary)] hover:bg-[var(--bg-subtle)]"
                            }`}
                          >
                            <span className="font-mono">{st.stage_order}.</span> {st.stage_name}
                          </button>
                        ))}
                      </div>
                    </div>

                    {activeStage && (
                      <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-3.5 text-xs space-y-2">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-[var(--text-primary)]">
                            Stage {activeStage.stage_order}: {activeStage.stage_name}
                          </span>
                          {activeStage.scale_tier && <TrlBadge scale={activeStage.scale_tier} />}
                        </div>
                        <p className="text-[var(--text-secondary)]">{activeStage.description}</p>
                        <div className="grid grid-cols-2 gap-2 pt-1 font-mono text-[11px] sm:grid-cols-4">
                          <div>
                            <span className="text-[var(--text-muted)]">Recovery: </span>
                            <strong>
                              {activeStage.recovery_yield_pct !== null
                                ? `${activeStage.recovery_yield_pct}%`
                                : "unknown"}
                            </strong>
                          </div>
                          <div>
                            <span className="text-[var(--text-muted)]">Purity: </span>
                            <strong>
                              {activeStage.purity_pct !== null
                                ? `${activeStage.purity_pct}%`
                                : "unknown"}
                            </strong>
                          </div>
                          <div>
                            <span className="text-[var(--text-muted)]">Energy: </span>
                            <strong>
                              {activeStage.energy_kwh_per_t !== null
                                ? `${activeStage.energy_kwh_per_t} kWh/t`
                                : "unknown"}
                            </strong>
                          </div>
                          <div>
                            <span className="text-[var(--text-muted)]">Water: </span>
                            <strong>
                              {activeStage.water_m3_per_t !== null
                                ? `${activeStage.water_m3_per_t} m³/t`
                                : "unknown"}
                            </strong>
                          </div>
                        </div>
                        {activeStage.chemicals_reagents && activeStage.chemicals_reagents.length > 0 && (
                          <p className="text-[11px] text-[var(--text-secondary)]">
                            Reagents: {activeStage.chemicals_reagents.join(", ")}
                          </p>
                        )}
                        {(activeStage.residue_notes || activeStage.effluent_emissions_notes) && (
                          <p className="text-[11px] text-amber-900">
                            {activeStage.residue_notes || activeStage.effluent_emissions_notes}
                          </p>
                        )}
                      </div>
                    )}

                    {/* Isolated What-If Mass Balance Calculator */}
                    <div className="rounded-lg border border-blue-200 bg-blue-50/70 p-3.5 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-blue-950">
                          Scenario Explorer (Assumptions Only — Does Not Alter Source Data)
                        </span>
                        <span className="font-mono text-[10px] uppercase text-blue-800">
                          CAPEX/OPEX: unknown
                        </span>
                      </div>
                      <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
                        <label className="block">
                          <span className="text-[11px] text-blue-950">
                            Black Mass Feed: <strong>{blackMassTpa.toLocaleString()} TPA</strong>
                          </span>
                          <input
                            type="range"
                            min={500}
                            max={10000}
                            step={250}
                            value={blackMassTpa}
                            onChange={(e) => setBlackMassTpa(Number(e.target.value))}
                            className="mt-1 w-full"
                          />
                        </label>
                        <label className="block">
                          <span className="text-[11px] text-blue-950">
                            Assumed Li Content: <strong>{liGradePct.toFixed(1)}%</strong>
                          </span>
                          <input
                            type="range"
                            min={1.8}
                            max={4.5}
                            step={0.1}
                            value={liGradePct}
                            onChange={(e) => setLiGradePct(Number(e.target.value))}
                            className="mt-1 w-full"
                          />
                        </label>
                        <label className="block">
                          <span className="text-[11px] text-blue-950">
                            Li Recovery Yield: <strong>{recoveryOverridePct}%</strong>
                          </span>
                          <input
                            type="range"
                            min={50}
                            max={92}
                            step={1}
                            value={recoveryOverridePct}
                            onChange={(e) => setRecoveryOverridePct(Number(e.target.value))}
                            className="mt-1 w-full"
                          />
                        </label>
                      </div>
                      <p className="mt-2 font-mono text-[11px] text-blue-950">
                        Deterministic Stoichiometric Output:{" "}
                        <strong>{scenarioLi2co3Tpa.toLocaleString()} TPA</strong> technical-grade
                        Li2CO3 equivalent (requires secondary polishing before battery cathode spec).
                      </p>
                    </div>
                  </div>
                )}
              </div>
            </section>

            {/* Section 3: Agent 3 Priority Battery Manufacturing Opportunities */}
            <section aria-label="Prioritised battery manufacturing opportunities" className="space-y-4">
              <div>
                <h2 className="flex items-center gap-2 text-lg font-semibold text-[var(--text-primary)]">
                  <Cpu className="h-4 w-4 text-[var(--semantic-emerging)]" aria-hidden="true" />
                  Agent 3 — Prioritised Manufacturing Substitution (Connected to Agent 1 &amp; 2)
                </h2>
                <p className="text-xs text-[var(--text-secondary)]">
                  Every opportunity explicitly audits recovered-material purity gaps, qualification
                  barriers, supply constraints, and unknown economics.
                </p>
              </div>

              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                {state.chain.manufacturing_candidates.map((cand) => (
                  <article
                    key={cand.opportunity_id}
                    className="flex flex-col justify-between rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5 text-xs"
                  >
                    <div className="space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="inline-flex items-center gap-1 rounded-md bg-blue-50 px-2 py-0.5 font-mono text-[11px] font-semibold text-blue-900">
                          <Layers className="h-3 w-3" aria-hidden="true" />
                          Priority {cand.priority_rank}
                        </span>
                        <ScoreStatusBadge
                          status={cand.score.status}
                          score={cand.score.attractiveness_score}
                        />
                      </div>

                      <h3 className="text-base font-semibold text-[var(--text-primary)]">
                        {cand.product_name}
                      </h3>
                      <p className="text-[var(--text-secondary)]">{cand.domestic_demand_signal}</p>

                      {cand.import_dependencies.length > 0 && (
                        <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-2.5">
                          <p className="font-semibold text-[var(--text-primary)]">
                            Agent 1 Linked Imports
                          </p>
                          <ul className="mt-1 space-y-1 font-mono text-[11px] text-[var(--text-secondary)]">
                            {cand.import_dependencies.map((dep) => (
                              <li key={`${dep.hs_code}-${dep.period}`}>
                                HS {dep.hs_code} ({dep.period}, {dep.is_illustrative ? "illustrative" : "LIVE Comtrade"}): $
                                {dep.total_import_usd_million}M total · {dep.china_share_pct}% China
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}

                      {cand.circular_feedstock_inputs.length > 0 && (
                        <div className="rounded-lg border border-amber-200 bg-amber-50/70 p-2.5 text-amber-950">
                          <p className="flex items-center gap-1 font-semibold">
                            <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                            Agent 2 Circular Feedstock &amp; Purity Gate
                          </p>
                          <p className="mt-1">{cand.circular_feedstock_inputs[0].purity_gap_notes}</p>
                        </div>
                      )}

                      <div className="grid grid-cols-2 gap-2 font-mono text-[11px] text-[var(--text-muted)]">
                        <span>CAPEX: unknown</span>
                        <span>OPEX / Margin: unknown</span>
                      </div>
                    </div>

                    <div className="mt-4 flex items-center justify-between border-t border-[var(--border-hairline)] pt-3">
                      <span className="text-[11px] text-[var(--text-muted)]">
                        Policy: {cand.policy_levers.slice(0, 2).join(", ")}
                      </span>
                      <Link
                        href={`/opportunities/${cand.opportunity_id}`}
                        className="inline-flex items-center gap-1 font-medium text-stone-900 hover:underline"
                      >
                        Inspect opportunity
                        <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                      </Link>
                    </div>
                  </article>
                ))}
              </div>
            </section>
          </div>
        )}
      </div>
    </AppShell>
  );
}
