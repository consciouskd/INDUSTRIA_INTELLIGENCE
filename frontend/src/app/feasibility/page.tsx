"use client";

import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  BookmarkCheck,
  Calculator,
  CheckCircle2,
  Database,
  Info,
  RotateCcw,
  Trash2,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { CashFlowBreakEvenChart, TornadoSensitivityChart } from "@/components/FeasibilityCharts";
import { ScoreStatusBadge, TrlBadge } from "@/components/SemanticBadge";
import { ErrorState, LoadingState } from "@/components/StateFeedback";
import {
  deleteFeasibilityScenario,
  evaluateFeasibilityScenario,
  fetchFeasibilityContext,
  fetchOpportunities,
} from "@/lib/api";
import type {
  ClusterPresetId,
  FeasibilityAssumptionsInput,
  FeasibilityContextResponse,
  FeasibilityScenarioDetail,
  OpportunitySummary,
  PowerSourceType,
} from "@/types/domain";

function createBlankAssumptions(): FeasibilityAssumptionsInput {
  return {
    currency_basis: "Constant FY26 INR",
    horizon_years: 10,
    usd_inr_rate: null,
    annual_feedstock_capacity_tpa: null,
    year1_utilization_pct: 60,
    year2_utilization_pct: 80,
    year3_plus_utilization_pct: 90,
    recovery_yield_pct: null,
    product_purity_pct: null,
    selling_price_inr_per_tonne: null,
    selling_price_usd_per_tonne: null,
    capex_inr_crore: null,
    cluster_preset: "custom",
    land_lease_inr_lakh_per_year: null,
    feedstock_cost_inr_per_tonne: null,
    reagent_cost_inr_per_tonne: null,
    power_source: "grid_industrial",
    power_kwh_per_tonne: null,
    power_tariff_inr_per_kwh: null,
    logistics_inr_per_tonne: null,
    fixed_om_inr_crore_per_year: null,
    corporate_tax_rate_pct: 25.17,
    depreciation_years: 10,
    receivable_days: 45,
    inventory_days: 30,
    payable_days: 30,
    gst_itc_lag_days: 45,
    gst_rate_pct: 18,
    wacc_pct: 12,
  };
}

function createPlanningExampleAssumptions(): FeasibilityAssumptionsInput {
  return {
    ...createBlankAssumptions(),
    usd_inr_rate: 85.0,
    annual_feedstock_capacity_tpa: 5000,
    recovery_yield_pct: 82.0,
    product_purity_pct: 99.5,
    selling_price_inr_per_tonne: 1_050_000,
    capex_inr_crore: 120.0,
    cluster_preset: "gidc_gujarat",
    land_lease_inr_lakh_per_year: 18.0,
    feedstock_cost_inr_per_tonne: 220_000,
    reagent_cost_inr_per_tonne: 85_000,
    power_source: "grid_industrial",
    power_kwh_per_tonne: 2600,
    power_tariff_inr_per_kwh: 7.8,
    logistics_inr_per_tonne: 12_000,
    fixed_om_inr_crore_per_year: 9.5,
  };
}

function NullableNumberField({
  id,
  label,
  value,
  onChange,
  step = "any",
  placeholder = "unknown",
  unit,
}: {
  id: string;
  label: string;
  value: number | null;
  onChange: (next: number | null) => void;
  step?: string;
  placeholder?: string;
  unit?: string;
}) {
  return (
    <div>
      <label htmlFor={id} className="block text-[11px] font-medium text-[var(--text-primary)]">
        {label} {unit && <span className="text-[var(--text-muted)]">({unit})</span>}
      </label>
      <input
        id={id}
        type="number"
        step={step}
        value={value === null ? "" : value}
        placeholder={placeholder}
        onChange={(e) => {
          const raw = e.target.value.trim();
          if (raw === "") {
            onChange(null);
            return;
          }
          const parsed = Number(raw);
          onChange(Number.isFinite(parsed) ? parsed : null);
        }}
        className="mt-1 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-2.5 py-1.5 font-mono text-xs text-[var(--text-primary)]"
      />
    </div>
  );
}

function RequiredNumberField({
  id,
  label,
  value,
  onChange,
  step = "any",
}: {
  id: string;
  label: string;
  value: number;
  onChange: (next: number) => void;
  step?: string;
}) {
  return (
    <div>
      <label htmlFor={id} className="block text-[11px] font-medium text-[var(--text-primary)]">
        {label}
      </label>
      <input
        id={id}
        type="number"
        step={step}
        value={value}
        onChange={(e) => {
          const parsed = Number(e.target.value);
          if (Number.isFinite(parsed)) onChange(parsed);
        }}
        className="mt-1 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-2.5 py-1.5 font-mono text-xs text-[var(--text-primary)]"
      />
    </div>
  );
}

function FeasibilityLabInner() {
  const searchParams = useSearchParams();
  const initialOppParam = searchParams.get("opportunityId");

  const [opportunities, setOpportunities] = useState<OpportunitySummary[]>([]);
  const [selectedOppId, setSelectedOppId] = useState<string>(
    initialOppParam || "opp-li-blackmass-hydromet"
  );
  const [context, setContext] = useState<FeasibilityContextResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [scenarioName, setScenarioName] = useState<string>("Analyst Working Case");
  const [priceMode, setPriceMode] = useState<"inr" | "usd">("inr");
  const [assumptions, setAssumptions] = useState<FeasibilityAssumptionsInput>(
    createBlankAssumptions
  );
  const [result, setResult] = useState<FeasibilityScenarioDetail | null>(null);
  const [computing, setComputing] = useState<boolean>(false);
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const loadWorkspace = useCallback(async (oppId: string) => {
    setLoading(true);
    setLoadError(null);
    try {
      const [opps, ctx] = await Promise.all([
        fetchOpportunities(),
        fetchFeasibilityContext(oppId),
      ]);
      setOpportunities(opps);
      setContext(ctx);
      setAssumptions(createBlankAssumptions());
      setResult(null);
      setActionMessage(null);
      setActionError(null);
    } catch (error) {
      setLoadError(
        error instanceof Error ? error.message : "Failed to load Feasibility Lab context."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadWorkspace(selectedOppId);
  }, [selectedOppId, loadWorkspace]);

  const updateField = <K extends keyof FeasibilityAssumptionsInput>(
    key: K,
    val: FeasibilityAssumptionsInput[K]
  ) => {
    setAssumptions((prev) => ({ ...prev, [key]: val }));
  };

  const applyClusterPreset = (presetId: ClusterPresetId, powerSource: PowerSourceType) => {
    const preset = context?.cluster_presets.find((p) => p.preset_id === presetId);
    if (!preset) {
      setAssumptions((prev) => ({
        ...prev,
        cluster_preset: presetId,
        power_source: powerSource,
      }));
      return;
    }
    const tariff =
      powerSource === "re_open_access"
        ? preset.re_open_access_tariff_inr_per_kwh
        : preset.grid_tariff_inr_per_kwh;
    setAssumptions((prev) => ({
      ...prev,
      cluster_preset: presetId,
      power_source: powerSource,
      power_tariff_inr_per_kwh: tariff,
      land_lease_inr_lakh_per_year: preset.typical_land_lease_inr_lakh_per_year,
    }));
    setActionMessage(
      `Applied user planning rates from ${preset.label} (${powerSource === "re_open_access" ? "RE Open-Access" : "Grid Industrial"} ₹${tariff}/kWh, lease ₹${preset.typical_land_lease_inr_lakh_per_year}L/yr).`
    );
  };

  const handleEvaluate = async (save: boolean) => {
    setComputing(true);
    setActionError(null);
    setActionMessage(null);
    try {
      const sanitizedAssumptions: FeasibilityAssumptionsInput =
        priceMode === "inr"
          ? { ...assumptions, selling_price_usd_per_tonne: null }
          : { ...assumptions, selling_price_inr_per_tonne: null };

      const evaluated = await evaluateFeasibilityScenario({
        opportunity_id: selectedOppId,
        scenario_name: scenarioName.trim() || "Analyst Working Case",
        save_scenario: save,
        assumptions: sanitizedAssumptions,
      });
      setResult(evaluated);
      if (save) {
        const refreshed = await fetchFeasibilityContext(selectedOppId);
        setContext(refreshed);
        setActionMessage(
          `Saved scenario '${evaluated.scenario_name}' (${evaluated.scenario_id}) cleanly to database.`
        );
      }
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Feasibility calculation failed.");
    } finally {
      setComputing(false);
    }
  };

  const handleLoadSaved = (saved: FeasibilityScenarioDetail) => {
    setScenarioName(saved.scenario_name);
    setAssumptions(saved.assumptions);
    setPriceMode(
      saved.assumptions.selling_price_usd_per_tonne !== null &&
        saved.assumptions.selling_price_inr_per_tonne === null
        ? "usd"
        : "inr"
    );
    setResult(saved);
    setActionError(null);
    setActionMessage(`Loaded scenario '${saved.scenario_name}' into editor.`);
  };

  const handleDeleteSaved = async (scenarioId: string) => {
    setActionError(null);
    setActionMessage(null);
    try {
      await deleteFeasibilityScenario(scenarioId);
      const refreshed = await fetchFeasibilityContext(selectedOppId);
      setContext(refreshed);
      if (result?.scenario_id === scenarioId) {
        setResult(null);
      }
      setActionMessage(`Deleted scenario ${scenarioId}.`);
    } catch (error) {
      setActionError(
        error instanceof Error ? error.message : "Could not delete scenario."
      );
    }
  };

  const evaluatedSavedScenarios = useMemo(() => {
    if (!context) return [];
    return context.saved_scenarios.filter((s) => s.evaluation_status === "evaluated");
  }, [context]);

  return (
    <AppShell isIllustrative={context?.opportunity.is_illustrative ?? true}>
      <div className="space-y-8">
        <header className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-hairline)] pb-5">
          <div className="max-w-3xl space-y-1.5">
            <p className="text-xs font-semibold uppercase tracking-widest text-[var(--text-muted)]">
              Phase 4 · Deterministic INR Feasibility Lab
            </p>
            <h1 className="text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
              Unit Economics, 10-Year DCF, Break-Even &amp; Sensitivity Explorer
            </h1>
            <p className="text-sm text-[var(--text-secondary)]">
              Strictly separates sourced Agent 1/2/3 benchmarks, explicit analyst assumptions, and
              deterministic Constant FY26 INR outputs. Missing inputs remain{" "}
              <code className="font-mono text-xs">unknown</code>—never silent zeros.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="feasibility-opp-select" className="text-xs font-medium text-[var(--text-muted)]">
              Opportunity:
            </label>
            <select
              id="feasibility-opp-select"
              value={selectedOppId}
              onChange={(e) => setSelectedOppId(e.target.value)}
              className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)]"
            >
              {opportunities.length === 0 ? (
                <option value={selectedOppId}>{selectedOppId}</option>
              ) : (
                opportunities.map((opp) => (
                  <option key={opp.opportunity_id} value={opp.opportunity_id}>
                    {opp.title} ({opp.score_status})
                  </option>
                ))
              )}
            </select>
          </div>
        </header>

        {loading && <LoadingState message="Loading sourced opportunity context & scenarios..." />}

        {loadError && (
          <ErrorState
            title="Feasibility Lab context unavailable"
            message={loadError}
            onRetry={() => void loadWorkspace(selectedOppId)}
          />
        )}

        {!loading && !loadError && context && (
          <div className="space-y-8">
            <section className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                    Layer 1 · Sourced Opportunity Context (Read-Only)
                  </p>
                  <h2 className="mt-1 text-base font-semibold text-[var(--text-primary)]">
                    <Link
                      href={`/opportunities/${encodeURIComponent(context.opportunity.opportunity_id)}`}
                      className="hover:underline"
                    >
                      {context.opportunity.title}
                    </Link>
                  </h2>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <ScoreStatusBadge
                    status={context.opportunity.score_status}
                    score={context.opportunity.attractiveness_score}
                  />
                  <TrlBadge scale={context.opportunity.trl_scale} />
                </div>
              </div>

              <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-12">
                <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-3.5 text-xs lg:col-span-4">
                  <h3 className="flex items-center gap-1.5 font-semibold text-[var(--text-primary)]">
                    <Database className="h-3.5 w-3.5 text-[var(--text-secondary)]" aria-hidden="true" />
                    Sourced Benchmarks Snapshot
                  </h3>
                  <dl className="mt-2.5 space-y-1">
                    <div className="flex justify-between">
                      <dt className="text-[var(--text-muted)]">Sourced CAPEX (INR Cr)</dt>
                      <dd className="font-mono font-medium">
                        {context.sourced_benchmarks.capex_inr_crore ?? "unknown"}
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-[var(--text-muted)]">Sourced EBITDA Margin</dt>
                      <dd className="font-mono font-medium">
                        {context.sourced_benchmarks.steady_state_ebitda_margin_pct ?? "unknown"}
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-[var(--text-muted)]">Sourced Power Tariff</dt>
                      <dd className="font-mono font-medium">
                        {context.sourced_benchmarks.power_tariff_inr_per_kwh ?? "unknown"}
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-[var(--text-muted)]">Sourced USD/INR</dt>
                      <dd className="font-mono font-medium">
                        {context.sourced_benchmarks.usd_inr_rate ?? "unknown"}
                      </dd>
                    </div>
                  </dl>
                  {context.required_measurements.length > 0 && (
                    <p className="mt-2.5 text-[11px] text-[var(--semantic-import-exposure)]">
                      Unquoted in evidence: {context.required_measurements.join(", ")}
                    </p>
                  )}
                </div>

                <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-3.5 text-xs lg:col-span-8">
                  <h3 className="font-semibold text-[var(--text-primary)]">
                    Traceable Signals from Agents 1, 2 &amp; 3 ({context.sourced_signals.length})
                  </h3>
                  <div className="mt-2 grid max-h-40 grid-cols-1 gap-2 overflow-y-auto md:grid-cols-2">
                    {context.sourced_signals.map((sig) => (
                      <div
                        key={sig.reference_id}
                        className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-2"
                      >
                        <p className="font-mono text-[10px] uppercase text-[var(--text-muted)]">
                          {sig.source_domain} · {sig.reference_id}
                        </p>
                        <p className="font-medium text-[var(--text-primary)]">{sig.title}</p>
                        <p className="mt-0.5 text-[11px] text-[var(--text-secondary)]">
                          {sig.metric_summary}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </section>

            <section
              aria-label="User feasibility assumptions"
              className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-6 space-y-5"
            >
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-hairline)] pb-4">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                    Layer 2 · User Scenario Assumptions (Explicit Inputs Only)
                  </p>
                  <h2 className="mt-0.5 text-base font-semibold text-[var(--text-primary)]">
                    Configure Plant Economics, Cluster Tariff &amp; Working Capital
                  </h2>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setAssumptions(createPlanningExampleAssumptions());
                      setPriceMode("inr");
                      setScenarioName("GIDC Illustrative Planning Case");
                      setActionError(null);
                      setActionMessage(
                        "Loaded illustrative planning assumptions (not sourced quotes) — review every driver before saving."
                      );
                    }}
                    className="inline-flex items-center gap-1 rounded-lg border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-medium text-amber-950 hover:bg-amber-100"
                  >
                    <Info className="h-3.5 w-3.5" aria-hidden="true" />
                    Load Illustrative Planning Case
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setAssumptions(createBlankAssumptions());
                      setResult(null);
                      setActionError(null);
                      setActionMessage("Cleared assumptions back to unknown (None).");
                    }}
                    className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-3 py-1.5 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)]"
                  >
                    <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                    Reset Unknowns
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-4 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-4 md:grid-cols-4">
                <div className="md:col-span-2">
                  <label htmlFor="scenario-name-input" className="block text-[11px] font-medium">
                    Scenario Name
                  </label>
                  <input
                    id="scenario-name-input"
                    type="text"
                    value={scenarioName}
                    onChange={(e) => setScenarioName(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
                  />
                </div>
                <div>
                  <label htmlFor="cluster-preset-select" className="block text-[11px] font-medium">
                    Indian Cluster Planning Preset
                  </label>
                  <select
                    id="cluster-preset-select"
                    value={assumptions.cluster_preset}
                    onChange={(e) =>
                      applyClusterPreset(
                        e.target.value as ClusterPresetId,
                        assumptions.power_source
                      )
                    }
                    className="mt-1 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
                  >
                    <option value="custom">Custom Industrial Site</option>
                    {context.cluster_presets.map((p) => (
                      <option key={p.preset_id} value={p.preset_id}>
                        {p.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor="power-source-select" className="block text-[11px] font-medium">
                    Power Procurement Mode
                  </label>
                  <select
                    id="power-source-select"
                    value={assumptions.power_source}
                    onChange={(e) =>
                      applyClusterPreset(
                        assumptions.cluster_preset,
                        e.target.value as PowerSourceType
                      )
                    }
                    className="mt-1 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
                  >
                    <option value="grid_industrial">Grid HT Industrial Tariff</option>
                    <option value="re_open_access">RE Open-Access Wheeled</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-4">
                <div className="space-y-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-muted)]">
                    Scale &amp; Ramp-Up
                  </h3>
                  <NullableNumberField
                    id="input-capacity"
                    label="Feedstock Capacity"
                    unit="TPA"
                    value={assumptions.annual_feedstock_capacity_tpa}
                    onChange={(v) => updateField("annual_feedstock_capacity_tpa", v)}
                  />
                  <NullableNumberField
                    id="input-yield"
                    label="Recovery Yield"
                    unit="%"
                    value={assumptions.recovery_yield_pct}
                    onChange={(v) => updateField("recovery_yield_pct", v)}
                  />
                  <NullableNumberField
                    id="input-purity"
                    label="Output Purity"
                    unit="%"
                    value={assumptions.product_purity_pct}
                    onChange={(v) => updateField("product_purity_pct", v)}
                  />
                  <div className="grid grid-cols-3 gap-2">
                    <RequiredNumberField
                      id="input-u1"
                      label="Yr1 %"
                      value={assumptions.year1_utilization_pct}
                      onChange={(v) => updateField("year1_utilization_pct", v)}
                    />
                    <RequiredNumberField
                      id="input-u2"
                      label="Yr2 %"
                      value={assumptions.year2_utilization_pct}
                      onChange={(v) => updateField("year2_utilization_pct", v)}
                    />
                    <RequiredNumberField
                      id="input-u3"
                      label="Yr3+ %"
                      value={assumptions.year3_plus_utilization_pct}
                      onChange={(v) => updateField("year3_plus_utilization_pct", v)}
                    />
                  </div>
                </div>

                <div className="space-y-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-muted)]">
                    CAPEX &amp; Pricing Basis
                  </h3>
                  <NullableNumberField
                    id="input-capex"
                    label="Plant CAPEX"
                    unit="INR Cr"
                    value={assumptions.capex_inr_crore}
                    onChange={(v) => updateField("capex_inr_crore", v)}
                  />
                  <div className="flex items-center gap-2 text-[11px]">
                    <span className="text-[var(--text-muted)]">Price currency:</span>
                    <button
                      type="button"
                      onClick={() => setPriceMode("inr")}
                      className={`rounded px-2 py-0.5 font-medium ${
                        priceMode === "inr"
                          ? "bg-stone-900 text-white"
                          : "border border-[var(--border-hairline)] text-[var(--text-secondary)]"
                      }`}
                    >
                      INR/t
                    </button>
                    <button
                      type="button"
                      onClick={() => setPriceMode("usd")}
                      className={`rounded px-2 py-0.5 font-medium ${
                        priceMode === "usd"
                          ? "bg-stone-900 text-white"
                          : "border border-[var(--border-hairline)] text-[var(--text-secondary)]"
                      }`}
                    >
                      USD/t + FX
                    </button>
                  </div>
                  {priceMode === "inr" ? (
                    <NullableNumberField
                      id="input-price-inr"
                      label="Selling Price"
                      unit="INR/tonne"
                      value={assumptions.selling_price_inr_per_tonne}
                      onChange={(v) => updateField("selling_price_inr_per_tonne", v)}
                    />
                  ) : (
                    <NullableNumberField
                      id="input-price-usd"
                      label="Selling Price"
                      unit="USD/tonne"
                      value={assumptions.selling_price_usd_per_tonne}
                      onChange={(v) => updateField("selling_price_usd_per_tonne", v)}
                    />
                  )}
                  <NullableNumberField
                    id="input-fx"
                    label="USD / INR FX Rate"
                    unit="INR"
                    value={assumptions.usd_inr_rate}
                    onChange={(v) => updateField("usd_inr_rate", v)}
                  />
                  <NullableNumberField
                    id="input-lease"
                    label="Land Lease"
                    unit="INR Lakh/yr"
                    value={assumptions.land_lease_inr_lakh_per_year}
                    onChange={(v) => updateField("land_lease_inr_lakh_per_year", v)}
                  />
                </div>

                <div className="space-y-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-muted)]">
                    Operating Costs (OPEX)
                  </h3>
                  <NullableNumberField
                    id="input-feedstock"
                    label="Feedstock Cost"
                    unit="INR/t"
                    value={assumptions.feedstock_cost_inr_per_tonne}
                    onChange={(v) => updateField("feedstock_cost_inr_per_tonne", v)}
                  />
                  <NullableNumberField
                    id="input-reagents"
                    label="Reagents & Consumables"
                    unit="INR/t"
                    value={assumptions.reagent_cost_inr_per_tonne}
                    onChange={(v) => updateField("reagent_cost_inr_per_tonne", v)}
                  />
                  <div className="grid grid-cols-2 gap-2">
                    <NullableNumberField
                      id="input-power-kwh"
                      label="Power"
                      unit="kWh/t"
                      value={assumptions.power_kwh_per_tonne}
                      onChange={(v) => updateField("power_kwh_per_tonne", v)}
                    />
                    <NullableNumberField
                      id="input-power-tariff"
                      label="Tariff"
                      unit="INR/kWh"
                      value={assumptions.power_tariff_inr_per_kwh}
                      onChange={(v) => updateField("power_tariff_inr_per_kwh", v)}
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <NullableNumberField
                      id="input-logistics"
                      label="Logistics"
                      unit="INR/t"
                      value={assumptions.logistics_inr_per_tonne}
                      onChange={(v) => updateField("logistics_inr_per_tonne", v)}
                    />
                    <NullableNumberField
                      id="input-fixed-om"
                      label="Fixed O&M"
                      unit="INR Cr/yr"
                      value={assumptions.fixed_om_inr_crore_per_year}
                      onChange={(v) => updateField("fixed_om_inr_crore_per_year", v)}
                    />
                  </div>
                </div>

                <div className="space-y-3">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-muted)]">
                    DCF, Tax &amp; Working Capital
                  </h3>
                  <div className="grid grid-cols-2 gap-2">
                    <RequiredNumberField
                      id="input-horizon"
                      label="Horizon (Yrs)"
                      value={assumptions.horizon_years}
                      step="1"
                      onChange={(v) => updateField("horizon_years", Math.max(3, Math.min(20, Math.round(v))))}
                    />
                    <RequiredNumberField
                      id="input-wacc"
                      label="WACC (%)"
                      value={assumptions.wacc_pct}
                      onChange={(v) => updateField("wacc_pct", v)}
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <RequiredNumberField
                      id="input-tax"
                      label="Corp Tax (%)"
                      value={assumptions.corporate_tax_rate_pct}
                      onChange={(v) => updateField("corporate_tax_rate_pct", v)}
                    />
                    <RequiredNumberField
                      id="input-dep"
                      label="Depr (Yrs)"
                      value={assumptions.depreciation_years}
                      step="1"
                      onChange={(v) => updateField("depreciation_years", Math.max(3, Math.min(20, Math.round(v))))}
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <RequiredNumberField
                      id="input-rec-days"
                      label="Receivable Days"
                      value={assumptions.receivable_days}
                      onChange={(v) => updateField("receivable_days", v)}
                    />
                    <RequiredNumberField
                      id="input-inv-days"
                      label="Inventory Days"
                      value={assumptions.inventory_days}
                      onChange={(v) => updateField("inventory_days", v)}
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <RequiredNumberField
                      id="input-pay-days"
                      label="Payable Days"
                      value={assumptions.payable_days}
                      onChange={(v) => updateField("payable_days", v)}
                    />
                    <RequiredNumberField
                      id="input-gst-lag"
                      label="GST ITC Lag Days"
                      value={assumptions.gst_itc_lag_days}
                      onChange={(v) => updateField("gst_itc_lag_days", v)}
                    />
                  </div>
                </div>
              </div>

              {actionError && (
                <div
                  role="alert"
                  className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-900"
                >
                  {actionError}
                </div>
              )}

              {actionMessage && (
                <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-950">
                  {actionMessage}
                </div>
              )}

              <div className="flex flex-wrap items-center justify-end gap-3 border-t border-[var(--border-hairline)] pt-4">
                <button
                  type="button"
                  disabled={computing}
                  onClick={() => void handleEvaluate(false)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-4 py-2 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-subtle)] disabled:opacity-50"
                >
                  <Calculator className="h-3.5 w-3.5" aria-hidden="true" />
                  {computing ? "Calculating..." : "Calculate Deterministic Model"}
                </button>
                <button
                  type="button"
                  disabled={computing}
                  onClick={() => void handleEvaluate(true)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-stone-900 px-4 py-2 text-xs font-medium text-white hover:bg-stone-800 disabled:opacity-50"
                >
                  <BookmarkCheck className="h-3.5 w-3.5" aria-hidden="true" />
                  Save Named Scenario
                </button>
              </div>
            </section>

            {result && result.evaluation_status === "insufficient_data" && (
              <section
                aria-label="Insufficient financial inputs gate"
                className="rounded-xl border border-amber-300 bg-amber-50 p-6 text-xs text-amber-950"
              >
                <div className="flex items-start gap-3">
                  <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
                  <div className="space-y-2">
                    <h2 className="text-base font-semibold">
                      Insufficient Data — NPV, IRR &amp; Break-Even Held as Unknown
                    </h2>
                    <p>
                      Deterministic financial modeling requires explicit inputs for every driver.
                      Zero values are never substituted automatically.
                    </p>
                    <p className="font-mono text-[11px]">
                      Required missing measurements: {result.required_measurements.join(", ")}
                    </p>
                  </div>
                </div>
              </section>
            )}

            {result && result.evaluation_status === "evaluated" && (
              <section aria-label="Deterministic financial outputs" className="space-y-6">
                <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-6">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-hairline)] pb-3">
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                        Layer 3 · Deterministic Outputs ({result.currency_basis})
                      </p>
                      <h2 className="text-lg font-semibold text-[var(--text-primary)]">
                        {result.scenario_name}
                      </h2>
                    </div>
                    <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-300 bg-emerald-50 px-3 py-0.5 text-xs font-medium text-emerald-900">
                      <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                      Evaluated ({result.horizon_years}-Yr Schedule)
                    </span>
                  </div>

                  <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4 text-xs">
                    <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-4">
                      <p className="text-[var(--text-muted)]">Project NPV ({result.horizon_years} Yrs)</p>
                      <p className="mt-1 font-mono text-xl font-semibold text-[var(--text-primary)]">
                        {result.npv_inr_crore !== null ? `₹${result.npv_inr_crore.toFixed(2)} Cr` : "unknown"}
                      </p>
                      <p className="mt-1 text-[11px] text-[var(--text-secondary)]">
                        Payback: {result.payback_years !== null ? `${result.payback_years} yrs` : "> horizon"} ·
                        Disc: {result.discounted_payback_years !== null ? `${result.discounted_payback_years} yrs` : "> horizon"}
                      </p>
                    </div>

                    <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-4">
                      <p className="text-[var(--text-muted)]">Post-Tax FCFF IRR</p>
                      <p className="mt-1 font-mono text-xl font-semibold text-[var(--text-primary)]">
                        {result.irr_detail.irr_pct !== null ? `${result.irr_detail.irr_pct}%` : "unknown"}
                      </p>
                      <p className="mt-1 text-[11px] text-[var(--text-secondary)]">
                        {result.irr_detail.status}: {result.irr_detail.note}
                      </p>
                    </div>

                    <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-4">
                      <p className="text-[var(--text-muted)]">Year-3 Steady-State Margins</p>
                      <p className="mt-1 font-mono text-xl font-semibold text-[var(--text-primary)]">
                        {result.steady_state_unit_economics
                          ? `${result.steady_state_unit_economics.ebitda_margin_pct}% EBITDA`
                          : "unknown"}
                      </p>
                      <p className="mt-1 text-[11px] text-[var(--text-secondary)]">
                        {result.steady_state_unit_economics
                          ? `Gross: ${result.steady_state_unit_economics.gross_margin_pct}% · Cost/t: ₹${result.steady_state_unit_economics.cost_per_recovered_tonne_inr.toLocaleString("en-IN")}`
                          : "unavailable"}
                      </p>
                    </div>

                    <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-4">
                      <p className="text-[var(--text-muted)]">EBITDA Break-Even Utilisation</p>
                      <p className="mt-1 font-mono text-xl font-semibold text-[var(--text-primary)]">
                        {result.break_even.break_even_utilization_pct !== null
                          ? `${result.break_even.break_even_utilization_pct}%`
                          : "Unachievable"}
                      </p>
                      <p className="mt-1 text-[11px] text-[var(--text-secondary)]">
                        {result.break_even.break_even_annual_feedstock_tonnes !== null
                          ? `${result.break_even.break_even_annual_feedstock_tonnes.toLocaleString("en-IN")} TPA feedstock`
                          : result.break_even.note}
                      </p>
                    </div>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
                  <CashFlowBreakEvenChart
                    schedule={result.cashflow_schedule}
                    currencyBasis={result.currency_basis}
                  />
                  {result.npv_inr_crore !== null && result.tornado_sensitivity.length > 0 && (
                    <TornadoSensitivityChart
                      bars={result.tornado_sensitivity}
                      baseNpvInrCrore={result.npv_inr_crore}
                    />
                  )}
                </div>

                <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5">
                  <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                    Annual Free Cash Flow Schedule ({result.currency_basis})
                  </h3>
                  <div className="mt-3 overflow-x-auto">
                    <table className="w-full border-collapse text-right font-mono text-xs">
                      <thead>
                        <tr className="border-b border-[var(--border-hairline)] bg-[var(--bg-subtle)] text-[var(--text-muted)]">
                          <th className="px-3 py-2 text-left">Year</th>
                          <th className="px-3 py-2">Util %</th>
                          <th className="px-3 py-2">Revenue (Cr)</th>
                          <th className="px-3 py-2">OPEX (Cr)</th>
                          <th className="px-3 py-2">EBITDA (Cr)</th>
                          <th className="px-3 py-2">Tax (Cr)</th>
                          <th className="px-3 py-2">ΔWC (Cr)</th>
                          <th className="px-3 py-2">FCFF (Cr)</th>
                          <th className="px-3 py-2">Cum Disc FCF</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--border-hairline)]">
                        {result.cashflow_schedule.map((row) => (
                          <tr key={row.year}>
                            <td className="px-3 py-2 text-left font-semibold">Yr {row.year}</td>
                            <td className="px-3 py-2">{row.utilization_pct.toFixed(0)}%</td>
                            <td className="px-3 py-2">{row.revenue_inr_crore.toFixed(2)}</td>
                            <td className="px-3 py-2">
                              {(row.variable_opex_inr_crore + row.fixed_opex_inr_crore).toFixed(2)}
                            </td>
                            <td className="px-3 py-2">{row.ebitda_inr_crore.toFixed(2)}</td>
                            <td className="px-3 py-2">{row.tax_inr_crore.toFixed(2)}</td>
                            <td className="px-3 py-2">{row.delta_working_capital_inr_crore.toFixed(2)}</td>
                            <td className="px-3 py-2 font-semibold">
                              {row.free_cash_flow_inr_crore.toFixed(2)}
                            </td>
                            <td className="px-3 py-2">{row.cumulative_discounted_fcf_inr_crore.toFixed(2)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </section>
            )}

            <section
              aria-label="Saved financial scenarios"
              className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-6 space-y-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-[var(--text-primary)]">
                    Saved Scenarios &amp; Side-by-Side Comparison ({context.saved_scenarios.length})
                  </h2>
                  <p className="text-xs text-[var(--text-secondary)]">
                    Persisted in database with immutable evidence isolation. Seeded baseline records remain read-only.
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {context.saved_scenarios.map((scn) => (
                  <article
                    key={scn.scenario_id ?? scn.scenario_name}
                    className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-4 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <strong className="text-sm text-[var(--text-primary)]">{scn.scenario_name}</strong>
                      <span
                        className={`rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold uppercase ${
                          scn.evaluation_status === "evaluated"
                            ? "border-emerald-300 bg-emerald-50 text-emerald-900"
                            : "border-amber-300 bg-amber-50 text-amber-950"
                        }`}
                      >
                        {scn.evaluation_status}
                      </span>
                    </div>
                    <p className="mt-1 font-mono text-[11px] text-[var(--text-muted)]">
                      {scn.scenario_id} · NPV:{" "}
                      {scn.npv_inr_crore !== null ? `₹${scn.npv_inr_crore.toFixed(2)} Cr` : "unknown"} ·
                      IRR: {scn.irr_detail.irr_pct !== null ? `${scn.irr_detail.irr_pct}%` : "unknown"}
                    </p>
                    <div className="mt-3 flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() => handleLoadSaved(scn)}
                        className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-1 text-[11px] font-medium text-[var(--text-primary)] hover:bg-[var(--bg-subtle)]"
                      >
                        Load into Editor
                      </button>
                      {scn.scenario_id && !scn.scenario_id.startsWith("fin-") && (
                        <button
                          type="button"
                          onClick={() => void handleDeleteSaved(scn.scenario_id!)}
                          className="inline-flex items-center gap-1 rounded border border-red-200 bg-red-50 px-2.5 py-1 text-[11px] font-medium text-red-900 hover:bg-red-100"
                        >
                          <Trash2 className="h-3 w-3" aria-hidden="true" />
                          Delete
                        </button>
                      )}
                    </div>
                  </article>
                ))}
              </div>

              {evaluatedSavedScenarios.length >= 2 && (
                <div className="overflow-x-auto rounded-lg border border-[var(--border-hairline)] pt-2">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-[var(--border-hairline)] bg-[var(--bg-subtle)] text-[var(--text-muted)]">
                        <th className="px-3 py-2">Scenario</th>
                        <th className="px-3 py-2">CAPEX (Cr)</th>
                        <th className="px-3 py-2">Tariff (₹/kWh)</th>
                        <th className="px-3 py-2">NPV (Cr)</th>
                        <th className="px-3 py-2">IRR %</th>
                        <th className="px-3 py-2">Break-Even Util %</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border-hairline)] font-mono">
                      {evaluatedSavedScenarios.map((scn) => (
                        <tr key={scn.scenario_id ?? scn.scenario_name}>
                          <td className="px-3 py-2 font-sans font-medium">{scn.scenario_name}</td>
                          <td className="px-3 py-2">{scn.assumptions.capex_inr_crore ?? "unknown"}</td>
                          <td className="px-3 py-2">{scn.assumptions.power_tariff_inr_per_kwh ?? "unknown"}</td>
                          <td className="px-3 py-2">
                            {scn.npv_inr_crore !== null ? `₹${scn.npv_inr_crore.toFixed(2)}` : "unknown"}
                          </td>
                          <td className="px-3 py-2">{scn.irr_detail.irr_pct ?? "unknown"}</td>
                          <td className="px-3 py-2">
                            {scn.break_even.break_even_utilization_pct ?? "unachievable"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </div>
        )}
      </div>
    </AppShell>
  );
}

export default function FeasibilityLabPage() {
  return (
    <Suspense
      fallback={
        <AppShell>
          <LoadingState message="Loading Feasibility Lab..." />
        </AppShell>
      }
    >
      <FeasibilityLabInner />
    </Suspense>
  );
}
