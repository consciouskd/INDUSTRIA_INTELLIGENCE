"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  ClipboardList,
  FileText,
  GitBranch,
  History,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  SlidersHorizontal,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { FreshnessBadge, ScoreStatusBadge, TrlBadge } from "@/components/SemanticBadge";
import { ErrorState, LoadingState } from "@/components/StateFeedback";
import {
  ApiHttpError,
  fetchOpportunityDetail,
  reviewOpportunity,
  simulateScoreScenario,
} from "@/lib/api";
import type {
  FinancialLayerMetrics,
  OpportunityApprovalAction,
  OpportunityDetail,
  OpportunityDimensionKey,
  ScoreScenarioResponse,
} from "@/types/domain";

type DetailState =
  | { kind: "loading" }
  | { kind: "ready"; data: OpportunityDetail }
  | { kind: "error"; message: string };

function fmtNum(val: number | null, suffix = ""): string {
  return val === null ? "unknown" : `${val}${suffix}`;
}

function FinancialColumn({ title, metrics }: { title: string; metrics: FinancialLayerMetrics }) {
  return (
    <div className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-3.5 text-xs">
      <h4 className="font-semibold text-[var(--text-primary)]">{title}</h4>
      <dl className="mt-2.5 space-y-1.5">
        <div className="flex justify-between">
          <dt className="text-[var(--text-muted)]">CAPEX (INR Cr)</dt>
          <dd className="font-mono font-medium">{fmtNum(metrics.capex_inr_crore)}</dd>
        </div>
        <div className="flex justify-between">
          <dt className="text-[var(--text-muted)]">Gross Margin</dt>
          <dd className="font-mono font-medium">{fmtNum(metrics.gross_margin_pct, "%")}</dd>
        </div>
        <div className="flex justify-between">
          <dt className="text-[var(--text-muted)]">EBITDA Margin</dt>
          <dd className="font-mono font-medium">
            {fmtNum(metrics.steady_state_ebitda_margin_pct, "%")}
          </dd>
        </div>
        <div className="flex justify-between">
          <dt className="text-[var(--text-muted)]">IRR</dt>
          <dd className="font-mono font-medium">{fmtNum(metrics.irr_pct, "%")}</dd>
        </div>
        <div className="flex justify-between">
          <dt className="text-[var(--text-muted)]">Payback</dt>
          <dd className="font-mono font-medium">{fmtNum(metrics.payback_years, " yrs")}</dd>
        </div>
        <div className="flex justify-between">
          <dt className="text-[var(--text-muted)]">Power Tariff</dt>
          <dd className="font-mono font-medium">
            {fmtNum(metrics.power_tariff_inr_per_kwh, " ₹/kWh")}
          </dd>
        </div>
        <div className="flex justify-between">
          <dt className="text-[var(--text-muted)]">USD/INR</dt>
          <dd className="font-mono font-medium">{fmtNum(metrics.usd_inr_rate)}</dd>
        </div>
      </dl>
    </div>
  );
}

export default function OpportunityDetailPage() {
  const params = useParams<{ id: string }>();
  const opportunityId = params.id;
  const [state, setState] = useState<DetailState>({ kind: "loading" });

  // Interactive 9-dimension weight scenario state (in percent 0..100, read-only vs baseline)
  const [scenarioName, setScenarioName] = useState<string>("Import-Substitution Tilt");
  const [weightPctMap, setWeightPctMap] = useState<Partial<Record<OpportunityDimensionKey, number>>>(
    {}
  );
  const [scenarioResult, setScenarioResult] = useState<ScoreScenarioResponse | null>(null);
  const [scenarioError, setScenarioError] = useState<string | null>(null);
  const [simulatingScenario, setSimulatingScenario] = useState<boolean>(false);

  // Human approval workflow state
  const [approvalAction, setApprovalAction] =
    useState<OpportunityApprovalAction>("approve_for_feasibility");
  const [approvalReviewer, setApprovalReviewer] = useState<string>("human_analyst");
  const [approvalRationale, setApprovalRationale] = useState<string>("");
  const [overrideGate, setOverrideGate] = useState<boolean>(false);
  const [overrideJustification, setOverrideJustification] = useState<string>("");
  const [submittingApproval, setSubmittingApproval] = useState<boolean>(false);
  const [approvalBlockers, setApprovalBlockers] = useState<string[]>([]);
  const [approvalError, setApprovalError] = useState<string | null>(null);
  const [approvalSuccess, setApprovalSuccess] = useState<string | null>(null);

  const loadDetail = useCallback(async () => {
    setState({ kind: "loading" });
    try {
      const data = await fetchOpportunityDetail(opportunityId);
      setState({ kind: "ready", data });
      const initialWeights: Partial<Record<OpportunityDimensionKey, number>> = {};
      for (const dim of data.score.dimensions) {
        initialWeights[dim.dimension] = Number((dim.weight * 100).toFixed(1));
      }
      setWeightPctMap(initialWeights);
    } catch (error) {
      setState({
        kind: "error",
        message: error instanceof Error ? error.message : "Failed to load opportunity detail.",
      });
    }
  }, [opportunityId]);

  useEffect(() => {
    void loadDetail();
  }, [loadDetail]);

  const totalWeightPct = useMemo(() => {
    if (state.kind !== "ready") return 100;
    return state.data.score.dimensions.reduce((acc, dim) => {
      return acc + (weightPctMap[dim.dimension] ?? dim.weight * 100);
    }, 0);
  }, [state, weightPctMap]);

  const handleResetWeights = () => {
    if (state.kind !== "ready") return;
    const resetMap: Partial<Record<OpportunityDimensionKey, number>> = {};
    for (const dim of state.data.score.dimensions) {
      resetMap[dim.dimension] = Number((dim.weight * 100).toFixed(1));
    }
    setWeightPctMap(resetMap);
    setScenarioResult(null);
    setScenarioError(null);
  };

  const handleNormalizeWeights = () => {
    if (state.kind !== "ready" || totalWeightPct <= 0) return;
    const dims = state.data.score.dimensions;
    const normalized: Partial<Record<OpportunityDimensionKey, number>> = {};
    let running = 0;
    dims.forEach((dim, idx) => {
      const raw = weightPctMap[dim.dimension] ?? dim.weight * 100;
      if (idx === dims.length - 1) {
        normalized[dim.dimension] = Number(Math.max(0, 100 - running).toFixed(1));
      } else {
        const val = Number(((raw / totalWeightPct) * 100).toFixed(1));
        normalized[dim.dimension] = val;
        running += val;
      }
    });
    setWeightPctMap(normalized);
    setScenarioError(null);
  };

  const handleSimulateScenario = async () => {
    if (state.kind !== "ready") return;
    setSimulatingScenario(true);
    setScenarioError(null);
    try {
      const weightOverrides = {} as Record<OpportunityDimensionKey, number>;
      for (const dim of state.data.score.dimensions) {
        const pct = weightPctMap[dim.dimension] ?? dim.weight * 100;
        weightOverrides[dim.dimension] = Number((pct / 100).toFixed(4));
      }
      const res = await simulateScoreScenario(opportunityId, {
        scenario_name: scenarioName.trim() || "Custom Weight Scenario",
        weight_overrides: weightOverrides,
      });
      setScenarioResult(res);
    } catch (error) {
      setScenarioResult(null);
      setScenarioError(error instanceof Error ? error.message : "Failed to simulate weights.");
    } finally {
      setSimulatingScenario(false);
    }
  };

  const handleSubmitApproval = async () => {
    if (approvalRationale.trim().length < 5) {
      setApprovalError("Please provide a written rationale (at least 5 characters).");
      return;
    }
    if (overrideGate && overrideJustification.trim().length < 15) {
      setApprovalError(
        "Override justification must be at least 15 characters when overriding an active gate."
      );
      return;
    }

    setSubmittingApproval(true);
    setApprovalError(null);
    setApprovalSuccess(null);
    try {
      const res = await reviewOpportunity(opportunityId, {
        action: approvalAction,
        reviewer: approvalReviewer.trim() || "human_analyst",
        rationale: approvalRationale.trim(),
        override_gate: overrideGate,
        override_justification: overrideGate ? overrideJustification.trim() : null,
      });
      setApprovalBlockers(res.active_blockers);
      setApprovalSuccess(
        `Decision '${res.audit_event.action}' recorded (audit ${res.audit_event.event_id}). Needs human review: ${res.opportunity.needs_human_review ? "yes" : "no"}.`
      );
      setApprovalRationale("");
      setOverrideJustification("");
      setOverrideGate(false);
      await loadDetail();
    } catch (error) {
      if (error instanceof ApiHttpError && error.status === 409) {
        const detail = error.detail as { message?: string; blockers?: string[] } | null;
        setApprovalBlockers(detail?.blockers ?? []);
        setApprovalError(
          detail?.message ??
            "Approval blocked by active evidence or blocking-risk gates. Review or enable override with justification."
        );
      } else {
        setApprovalError(
          error instanceof Error ? error.message : "Failed to submit approval decision."
        );
      }
    } finally {
      setSubmittingApproval(false);
    }
  };

  return (
    <AppShell isIllustrative={state.kind === "ready" ? state.data.is_illustrative : true}>
      <div className="space-y-6">
        <nav aria-label="Breadcrumb">
          <Link
            href="/opportunities"
            className="inline-flex items-center gap-1.5 text-sm font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            Back to Opportunity Explorer
          </Link>
        </nav>

        {state.kind === "loading" && <LoadingState message="Loading opportunity evidence graph..." />}

        {state.kind === "error" && (
          <ErrorState
            title="Could not load opportunity detail"
            message={state.message}
            onRetry={() => void loadDetail()}
          />
        )}

        {state.kind === "ready" && (
          <div className="space-y-6">
            <header className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-6">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                  {state.data.sector} · {state.data.corridor}
                </span>
              </div>
              <h1 className="mt-2 text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
                {state.data.title}
              </h1>
              <p className="mt-2 max-w-4xl text-sm leading-relaxed text-[var(--text-secondary)]">
                {state.data.problem_statement}
              </p>

              <div className="mt-4 flex flex-wrap items-center gap-2.5">
                <ScoreStatusBadge
                  status={state.data.score.status}
                  score={state.data.score.attractiveness_score}
                />
                <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-3 py-0.5 text-xs font-medium text-[var(--text-primary)]">
                  Confidence: {(state.data.score.confidence_score * 100).toFixed(0)}%
                </span>
                <TrlBadge scale={state.data.trl_scale} />
                <span className="rounded-full border border-[var(--border-hairline)] px-2.5 py-0.5 font-mono text-xs text-[var(--text-secondary)]">
                  HS: {state.data.primary_hs_codes.join(", ")}
                </span>
              </div>

              {state.data.score.blocking_risk_flags.length > 0 && (
                <div className="mt-4 flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-900">
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                  <div>
                    <strong className="font-semibold">Blocking Risk Gate Active:</strong>{" "}
                    {state.data.score.blocking_risk_flags.join(", ")}
                  </div>
                </div>
              )}
            </header>

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              <section
                aria-label="9-dimension scoring model"
                className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-6 lg:col-span-7"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-hairline)] pb-3">
                  <div>
                    <h2 className="flex items-center gap-2 text-base font-semibold text-[var(--text-primary)]">
                      <SlidersHorizontal className="h-4 w-4 text-[var(--semantic-emerging)]" aria-hidden="true" />
                      9-Dimension Scoring Breakdown &amp; Weight Scenario Tuner
                    </h2>
                    <p className="text-xs text-[var(--text-muted)]">
                      Model {state.data.score.score_model_version} · Missing core:{" "}
                      {state.data.score.missing_core_dimensions} · Missing total:{" "}
                      {state.data.score.missing_total_dimensions}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                    <span
                      className={`rounded-full border px-2.5 py-0.5 font-mono font-semibold ${
                        Math.abs(totalWeightPct - 100) <= 0.15
                          ? "border-emerald-300 bg-emerald-50 text-emerald-900"
                          : "border-amber-300 bg-amber-50 text-amber-950"
                      }`}
                    >
                      Scenario Sum: {totalWeightPct.toFixed(1)}%
                    </span>
                    <button
                      type="button"
                      onClick={handleNormalizeWeights}
                      className="rounded border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-2 py-0.5 font-medium text-[var(--text-primary)] hover:bg-[var(--bg-subtle)]"
                    >
                      Normalize 100%
                    </button>
                    <button
                      type="button"
                      onClick={handleResetWeights}
                      className="inline-flex items-center gap-1 rounded border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-2 py-0.5 font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)]"
                    >
                      <RotateCcw className="h-3 w-3" aria-hidden="true" />
                      Reset
                    </button>
                  </div>
                </div>

                <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-2.5 text-xs">
                  <input
                    type="text"
                    aria-label="Weight scenario name"
                    value={scenarioName}
                    onChange={(e) => setScenarioName(e.target.value)}
                    placeholder="Scenario name..."
                    className="min-w-[190px] flex-1 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-1 text-xs text-[var(--text-primary)]"
                  />
                  <button
                    type="button"
                    disabled={simulatingScenario}
                    onClick={() => void handleSimulateScenario()}
                    className="rounded-lg bg-stone-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-stone-800 disabled:opacity-50"
                  >
                    {simulatingScenario ? "Simulating..." : "Simulate Weight Scenario"}
                  </button>
                </div>

                {scenarioError && (
                  <p className="mt-2 text-xs font-medium text-red-700" role="alert">
                    {scenarioError}
                  </p>
                )}

                {scenarioResult && (
                  <div className="mt-3 rounded-lg border border-sky-200 bg-sky-50 p-3 text-xs text-sky-950">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold">
                        Scenario &ldquo;{scenarioResult.scenario_name}&rdquo; (Read-only ·
                        baseline_mutated={String(scenarioResult.baseline_mutated)})
                      </span>
                      <span className="font-mono font-semibold">
                        Baseline:{" "}
                        {scenarioResult.baseline_score.attractiveness_score ?? "insufficient_evidence"}{" "}
                        → Simulated:{" "}
                        {scenarioResult.simulated_score.attractiveness_score ?? "insufficient_evidence"}
                        {scenarioResult.delta_attractiveness !== null &&
                          ` (Δ ${scenarioResult.delta_attractiveness >= 0 ? "+" : ""}${scenarioResult.delta_attractiveness})`}
                      </span>
                    </div>
                  </div>
                )}

                <div className="mt-4 overflow-x-auto">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-[var(--border-hairline)] text-[var(--text-muted)]">
                        <th className="py-2 pr-3 font-medium">Dimension</th>
                        <th className="py-2 pr-3 font-medium">Baseline</th>
                        <th className="py-2 pr-3 font-medium">Scenario (%)</th>
                        <th className="py-2 pr-3 font-medium">Score</th>
                        <th className="py-2 font-medium">Rationale &amp; Evidence</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border-hairline)]">
                      {state.data.score.dimensions.map((dim) => (
                        <tr key={dim.dimension}>
                          <td className="py-2.5 pr-3 font-medium text-[var(--text-primary)]">
                            {dim.label}
                            {dim.is_core && (
                              <span className="ml-1.5 rounded bg-stone-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-stone-700">
                                Core
                              </span>
                            )}
                          </td>
                          <td className="py-2.5 pr-3 font-mono text-[var(--text-muted)]">
                            {(dim.weight * 100).toFixed(0)}%
                          </td>
                          <td className="py-2.5 pr-3">
                            <input
                              type="number"
                              min={0}
                              max={100}
                              step={0.5}
                              aria-label={`Scenario weight percent for ${dim.label}`}
                              value={weightPctMap[dim.dimension] ?? Number((dim.weight * 100).toFixed(1))}
                              onChange={(e) => {
                                const parsed = Number(e.target.value);
                                setWeightPctMap((prev) => ({
                                  ...prev,
                                  [dim.dimension]: Number.isFinite(parsed) ? parsed : 0,
                                }));
                              }}
                              className="w-16 rounded border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-1.5 py-0.5 font-mono text-xs text-[var(--text-primary)]"
                            />
                          </td>
                          <td className="py-2.5 pr-3 font-mono font-semibold">
                            {dim.has_evidence && dim.score !== null ? (
                              dim.score.toFixed(0)
                            ) : (
                              <span className="text-[var(--semantic-risk)]">no_evidence</span>
                            )}
                          </td>
                          <td className="py-2.5 text-[var(--text-secondary)]">
                            {dim.rationale}
                            {dim.evidence_ids.length > 0 && (
                              <span className="ml-1.5 font-mono text-[10px] text-[var(--text-muted)]">
                                [{dim.evidence_ids.join(", ")}]
                              </span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>

              <section
                aria-label="Unknowns and validation checklist"
                className="space-y-4 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-6 lg:col-span-5"
              >
                <div>
                  <h2 className="flex items-center gap-2 text-base font-semibold text-[var(--text-primary)]">
                    <ClipboardList className="h-4 w-4 text-[var(--semantic-import-exposure)]" aria-hidden="true" />
                    Explicit Unknowns &amp; Next Validation Steps
                  </h2>
                  <p className="mt-1 text-xs text-[var(--text-secondary)]">
                    Missing metrics are never fabricated; listed here for field or source verification.
                  </p>
                </div>

                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-muted)]">
                    Unmeasured Unknowns
                  </h3>
                  <ul className="mt-2 list-disc space-y-1.5 pl-4 text-xs leading-relaxed text-[var(--text-primary)]">
                    {state.data.unknowns.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                </div>

                <div className="border-t border-[var(--border-hairline)] pt-4">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-muted)]">
                    Validation Checklist
                  </h3>
                  <ul className="mt-2 space-y-2 text-xs text-[var(--text-secondary)]">
                    {state.data.validation_checklist.map((step) => (
                      <li key={step} className="flex items-start gap-2">
                        <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--text-muted)]" aria-hidden="true" />
                        <span>{step}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </section>
            </div>

            <section
              aria-label="Human approval workflow"
              className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-6 text-xs"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-hairline)] pb-3">
                <div>
                  <h2 className="flex items-center gap-2 text-base font-semibold text-[var(--text-primary)]">
                    <ShieldCheck className="h-4 w-4 text-[var(--semantic-validated)]" aria-hidden="true" />
                    Human Approval &amp; Gate Governance
                  </h2>
                  <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
                    Approvals enforce insufficient-evidence and blocking-risk gates. Overrides require
                    written justification (&ge;15 chars) and record an immutable audit trail.
                  </p>
                </div>
                <span
                  className={`rounded-full border px-3 py-0.5 font-mono text-[11px] font-semibold ${
                    state.data.needs_human_review
                      ? "border-amber-300 bg-amber-50 text-amber-950"
                      : "border-emerald-300 bg-emerald-50 text-emerald-900"
                  }`}
                >
                  {state.data.needs_human_review ? "Review Gate Open" : "Gate Cleared / Approved"}
                </span>
              </div>

              <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
                <div className="space-y-3">
                  <div>
                    <label
                      htmlFor="approval-action-select"
                      className="block font-medium text-[var(--text-primary)]"
                    >
                      Governance Action
                    </label>
                    <select
                      id="approval-action-select"
                      value={approvalAction}
                      onChange={(e) => {
                        setApprovalAction(e.target.value as OpportunityApprovalAction);
                        setApprovalError(null);
                      }}
                      className="mt-1 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
                    >
                      <option value="approve_for_feasibility">Approve for Feasibility Lab</option>
                      <option value="clear_review_gate">Clear Human Review Gate</option>
                      <option value="request_more_evidence">Request More Evidence (Keep Gate Open)</option>
                      <option value="reject_candidate">Reject Candidate</option>
                    </select>
                  </div>

                  <div>
                    <label
                      htmlFor="approval-reviewer-input"
                      className="block font-medium text-[var(--text-primary)]"
                    >
                      Reviewer Identity
                    </label>
                    <input
                      id="approval-reviewer-input"
                      type="text"
                      value={approvalReviewer}
                      onChange={(e) => setApprovalReviewer(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
                    />
                  </div>
                </div>

                <div className="space-y-3">
                  <div>
                    <label
                      htmlFor="approval-rationale-input"
                      className="block font-medium text-[var(--text-primary)]"
                    >
                      Decision Rationale (min 5 characters)
                    </label>
                    <textarea
                      id="approval-rationale-input"
                      rows={3}
                      value={approvalRationale}
                      onChange={(e) => setApprovalRationale(e.target.value)}
                      placeholder="Document why this opportunity is ready or what evidence gaps remain..."
                      className="mt-1 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
                    />
                  </div>
                </div>
              </div>

              {(state.data.score.status === "insufficient_evidence" ||
                state.data.score.blocking_risk_flags.length > 0 ||
                approvalBlockers.length > 0) && (
                <div className="mt-4 space-y-2.5 rounded-lg border border-amber-300 bg-amber-50 p-3.5 text-amber-950">
                  <p className="font-medium">
                    Active Gate Constraints:{" "}
                    <span className="font-mono">
                      {[
                        ...(state.data.score.status === "insufficient_evidence"
                          ? ["insufficient_evidence_gate"]
                          : []),
                        ...state.data.score.blocking_risk_flags,
                        ...approvalBlockers,
                      ]
                        .filter((v, i, arr) => arr.indexOf(v) === i)
                        .join(", ")}
                    </span>
                  </p>
                  <label className="inline-flex cursor-pointer items-center gap-2 font-medium">
                    <input
                      type="checkbox"
                      checked={overrideGate}
                      onChange={(e) => setOverrideGate(e.target.checked)}
                      className="h-4 w-4 rounded border-amber-400"
                    />
                    Override active gate with mandatory written justification
                  </label>
                  {overrideGate && (
                    <textarea
                      aria-label="Mandatory gate override justification"
                      rows={2}
                      value={overrideJustification}
                      onChange={(e) => setOverrideJustification(e.target.value)}
                      placeholder="Explain why an exploratory override is warranted (min 15 characters)..."
                      className="w-full rounded border border-amber-300 bg-white px-2.5 py-1.5 text-xs text-stone-900"
                    />
                  )}
                </div>
              )}

              {approvalError && (
                <div
                  role="alert"
                  className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-900"
                >
                  {approvalError}
                </div>
              )}

              {approvalSuccess && (
                <div className="mt-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-950">
                  {approvalSuccess}
                </div>
              )}

              <div className="mt-4 flex justify-end">
                <button
                  type="button"
                  disabled={submittingApproval}
                  onClick={() => void handleSubmitApproval()}
                  className="rounded-lg bg-stone-900 px-4 py-2 text-xs font-medium text-white hover:bg-stone-800 disabled:opacity-50"
                >
                  {submittingApproval ? "Recording Decision..." : "Record Audited Decision"}
                </button>
              </div>
            </section>

            {state.data.process_routes.length > 0 && (
              <section
                aria-label="Material journey and process route"
                className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-6"
              >
                <h2 className="flex items-center gap-2 text-base font-semibold text-[var(--text-primary)]">
                  <GitBranch className="h-4 w-4 text-[var(--semantic-env-impact)]" aria-hidden="true" />
                  Process Route &amp; Material Journey Preview
                </h2>
                {state.data.process_routes.map((route) => (
                  <div key={route.route_id} className="mt-4 space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--text-secondary)]">
                      <div>
                        <strong className="text-sm text-[var(--text-primary)]">
                          {route.route_name}
                        </strong>
                        <p className="mt-0.5">
                          Feedstock boundary: {route.feedstock_basis} · Recovery def:{" "}
                          {route.recovery_definition}
                        </p>
                      </div>
                      <TrlBadge scale={route.trl_scale} />
                    </div>

                    <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-4">
                      {route.stages.map((stage) => (
                        <div
                          key={stage.stage_order}
                          className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-3.5 text-xs"
                        >
                          <p className="font-mono text-[11px] text-[var(--text-muted)]">
                            Stage {stage.stage_order}
                          </p>
                          <h3 className="mt-0.5 font-semibold text-[var(--text-primary)]">
                            {stage.stage_name}
                          </h3>
                          <p className="mt-1 leading-relaxed text-[var(--text-secondary)]">
                            {stage.description}
                          </p>
                          <div className="mt-2.5 flex flex-wrap gap-2 font-mono text-[11px]">
                            <span>
                              Yield:{" "}
                              {stage.recovery_yield_pct !== null
                                ? `${stage.recovery_yield_pct}%`
                                : "unknown"}
                            </span>
                            {stage.purity_pct !== null && <span>Purity: {stage.purity_pct}%</span>}
                          </div>
                          {stage.unknown_metrics.length > 0 && (
                            <p className="mt-2 text-[11px] text-[var(--semantic-import-exposure)]">
                              Unknowns: {stage.unknown_metrics.join(", ")}
                            </p>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </section>
            )}

            {state.data.financial_scenarios.length > 0 && (
              <section
                aria-label="Financial scenarios"
                className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-6"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-base font-semibold text-[var(--text-primary)]">
                    Financial Feasibility Snapshot (Zero Fabricated Economics)
                  </h2>
                  <Link
                    href={`/feasibility?opportunityId=${encodeURIComponent(state.data.opportunity_id)}`}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-stone-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-stone-800"
                  >
                    Open in Feasibility Lab &rarr;
                  </Link>
                </div>
                {state.data.financial_scenarios.map((fin) => (
                  <div key={fin.scenario_id} className="mt-4 space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--text-secondary)]">
                      <span className="font-medium text-[var(--text-primary)]">
                        {fin.scenario_name} ({fin.currency_basis}, {fin.horizon_years}-yr horizon)
                      </span>
                      <span className="text-[var(--semantic-import-exposure)]">
                        Required measurements: {fin.required_measurements.join(", ")}
                      </span>
                    </div>
                    <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                      <FinancialColumn title="1. Sourced Benchmarks" metrics={fin.sourced_benchmarks} />
                      <FinancialColumn title="2. User Scenario Inputs" metrics={fin.user_inputs} />
                      <FinancialColumn title="3. Deterministic Outputs" metrics={fin.deterministic_outputs} />
                    </div>
                  </div>
                ))}
              </section>
            )}

            <section
              aria-label="Linked evidence findings"
              className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-6"
            >
              <h2 className="flex items-center gap-2 text-base font-semibold text-[var(--text-primary)]">
                <FileText className="h-4 w-4 text-[var(--text-secondary)]" aria-hidden="true" />
                Linked Evidence &amp; Provenance ({state.data.findings.length})
              </h2>
              <div className="mt-4 space-y-3">
                {state.data.findings.map((finding) => (
                  <article
                    key={finding.finding_id}
                    className="rounded-lg border border-[var(--border-hairline)] p-4 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="rounded bg-stone-100 px-2 py-0.5 font-mono text-[11px] font-medium text-stone-800">
                          {finding.claim_type}
                        </span>
                        <FreshnessBadge freshness={finding.freshness} />
                        <span className="text-[var(--text-muted)]">
                          Confidence: {(finding.confidence_score * 100).toFixed(0)}%
                        </span>
                      </div>
                      <span className="font-mono text-[11px] text-[var(--text-muted)]">
                        Pub: {finding.publication_date ?? "unknown"} · Retrieved:{" "}
                        {finding.retrieved_at.slice(0, 10)}
                      </span>
                    </div>
                    <h3 className="mt-2 text-sm font-semibold text-[var(--text-primary)]">
                      {finding.title}
                    </h3>
                    <p className="mt-1 text-[var(--text-secondary)]">{finding.claim}</p>
                    <p className="mt-1.5 text-[11px] text-[var(--text-muted)]">
                      Source: {finding.publisher} — {finding.evidence_excerpt_or_location}
                    </p>
                    {finding.conflicts.length > 0 && (
                      <div className="mt-2.5 flex items-start gap-2 rounded border border-amber-300 bg-amber-50 p-2.5 text-amber-950">
                        <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                        <div>
                          <strong>Conflicting claim preserved:</strong>{" "}
                          {finding.conflicts.map((c) => `${c.claim_value} (${c.source_title})`).join("; ")}
                        </div>
                      </div>
                    )}
                  </article>
                ))}
              </div>
            </section>

            <section
              aria-label="Immutable audit trail"
              className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-6"
            >
              <h2 className="flex items-center gap-2 text-base font-semibold text-[var(--text-primary)]">
                <History className="h-4 w-4 text-[var(--text-secondary)]" aria-hidden="true" />
                Audit History
              </h2>
              <ul className="mt-3 space-y-2 text-xs">
                {state.data.audit_events.map((evt) => (
                  <li
                    key={evt.event_id}
                    className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-hairline)] pb-2 last:border-b-0"
                  >
                    <span>
                      <strong className="font-mono">{evt.action}</strong> ({evt.actor}): {evt.detail}
                    </span>
                    <span className="font-mono text-[var(--text-muted)]">{evt.created_at}</span>
                  </li>
                ))}
              </ul>
            </section>
          </div>
        )}
      </div>
    </AppShell>
  );
}
