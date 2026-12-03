"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  ClipboardList,
  FileText,
  GitBranch,
  History,
  ShieldAlert,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { FreshnessBadge, ScoreStatusBadge, TrlBadge } from "@/components/SemanticBadge";
import { ErrorState, LoadingState } from "@/components/StateFeedback";
import { fetchOpportunityDetail } from "@/lib/api";
import type { FinancialLayerMetrics, OpportunityDetail } from "@/types/domain";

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

  const loadDetail = useCallback(async () => {
    setState({ kind: "loading" });
    try {
      const data = await fetchOpportunityDetail(opportunityId);
      setState({ kind: "ready", data });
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
                    <h2 className="text-base font-semibold text-[var(--text-primary)]">
                      9-Dimension Scoring Breakdown
                    </h2>
                    <p className="text-xs text-[var(--text-muted)]">
                      Model {state.data.score.score_model_version} · Missing core:{" "}
                      {state.data.score.missing_core_dimensions} · Missing total:{" "}
                      {state.data.score.missing_total_dimensions}
                    </p>
                  </div>
                </div>

                <div className="mt-4 overflow-x-auto">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-[var(--border-hairline)] text-[var(--text-muted)]">
                        <th className="py-2 pr-3 font-medium">Dimension</th>
                        <th className="py-2 pr-3 font-medium">Weight</th>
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
                          <td className="py-2.5 pr-3 font-mono">
                            {(dim.weight * 100).toFixed(0)}%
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
                <h2 className="text-base font-semibold text-[var(--text-primary)]">
                  Financial Feasibility Snapshot (Zero Fabricated Economics)
                </h2>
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
