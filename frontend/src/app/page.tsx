"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Compass,
  FileWarning,
  Globe2,
  Layers,
  ShieldAlert,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { InfoTooltip } from "@/components/InfoTooltip";
import { ScoreStatusBadge, TrlBadge } from "@/components/SemanticBadge";
import { ErrorState, LoadingState } from "@/components/StateFeedback";
import { SystemHealthPanel } from "@/components/SystemHealthPanel";
import { fetchCommandCentre } from "@/lib/api";
import type { CommandCentreData } from "@/types/domain";

type PageState =
  | { kind: "loading" }
  | { kind: "ready"; data: CommandCentreData }
  | { kind: "error"; message: string };

export default function CommandCentrePage() {
  const [state, setState] = useState<PageState>({ kind: "loading" });

  const loadData = useCallback(async () => {
    setState({ kind: "loading" });
    try {
      const data = await fetchCommandCentre();
      setState({ kind: "ready", data });
    } catch (error) {
      setState({
        kind: "error",
        message: error instanceof Error ? error.message : "Failed to load Command Centre.",
      });
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  return (
    <AppShell isIllustrative={state.kind === "ready" ? state.data.is_illustrative : true}>
      <div className="space-y-8">
        <section className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-hairline)] pb-6">
          <div className="max-w-3xl space-y-2">
            <p className="text-xs font-semibold uppercase tracking-widest text-[var(--text-muted)]">
              Industrial Command Centre
            </p>
            <h1 className="text-3xl font-semibold tracking-tight text-[var(--text-primary)]">
              Signal triage, import exposure, and review gates
            </h1>
            <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
              Starting point for India 2035 industrial intelligence. Every displayed figure traces to
              canonical sources, separates facts from estimates, and keeps unverified opportunities
              locked behind explicit evidence gates.
            </p>
          </div>
          <Link
            href="/opportunities"
            className="inline-flex items-center gap-2 rounded-lg bg-stone-900 px-4 py-2 text-sm font-medium text-white hover:bg-stone-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-stone-900"
          >
            <Layers className="h-4 w-4" aria-hidden="true" />
            Explore &amp; Compare Opportunities
          </Link>
        </section>

        {state.kind === "loading" && <LoadingState message="Loading Command Centre signals..." />}

        {state.kind === "error" && (
          <ErrorState
            title="Command Centre API unavailable"
            message={state.message}
            onRetry={() => void loadData()}
          />
        )}

        {state.kind === "ready" && (
          <>
            <section
              aria-label="Contextual entry signals"
              className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4"
            >
              <Link
                href="/opportunities"
                className="group rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5 transition-colors hover:border-stone-400 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-stone-900"
              >
                <div className="flex items-center justify-between text-xs font-medium text-[var(--text-muted)]">
                  <span>Tracked Opportunities</span>
                  <Compass className="h-4 w-4 text-[var(--text-secondary)]" aria-hidden="true" />
                </div>
                <p className="mt-2 text-2xl font-semibold text-[var(--text-primary)]">
                  {state.data.total_opportunities}
                </p>
                <p className="mt-1 flex items-center gap-1 text-xs text-[var(--text-secondary)] group-hover:text-[var(--text-primary)]">
                  {state.data.scored_opportunities} scored,{" "}
                  {state.data.insufficient_evidence_opportunities} gated
                  <ArrowRight className="h-3 w-3" aria-hidden="true" />
                </p>
              </Link>

              <Link
                href="/opportunities?status=insufficient_evidence"
                className="group rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5 transition-colors hover:border-red-300 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-stone-900"
              >
                <div className="flex items-center justify-between text-xs font-medium text-[var(--text-muted)]">
                  <span>Evidence-Gated Ideas</span>
                  <ShieldAlert className="h-4 w-4 text-[var(--semantic-risk)]" aria-hidden="true" />
                </div>
                <p className="mt-2 text-2xl font-semibold text-[var(--semantic-risk)]">
                  {state.data.insufficient_evidence_opportunities}
                </p>
                <p className="mt-1 flex items-center gap-1 text-xs text-[var(--text-secondary)] group-hover:text-[var(--text-primary)]">
                  Blocked by missing core evidence
                  <ArrowRight className="h-3 w-3" aria-hidden="true" />
                </p>
              </Link>

              <Link
                href="/observatory"
                className="group rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5 transition-colors hover:border-amber-400 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-stone-900"
              >
                <div className="flex items-center justify-between text-xs font-medium text-[var(--text-muted)]">
                  <span>Conflicting Claims</span>
                  <FileWarning
                    className="h-4 w-4 text-[var(--semantic-import-exposure)]"
                    aria-hidden="true"
                  />
                </div>
                <p className="mt-2 text-2xl font-semibold text-[var(--semantic-import-exposure)]">
                  {state.data.conflicting_claims_count}
                </p>
                <p className="mt-1 flex items-center gap-1 text-xs text-[var(--text-secondary)] group-hover:text-[var(--text-primary)]">
                  Preserved side-by-side in Observatory
                  <ArrowRight className="h-3 w-3" aria-hidden="true" />
                </p>
              </Link>

              <Link
                href="/observatory"
                className="group rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5 transition-colors hover:border-amber-400 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-stone-900"
              >
                <div className="flex items-center justify-between text-xs font-medium text-[var(--text-muted)]">
                  <span>Stale Sources (SLA)</span>
                  <AlertTriangle
                    className="h-4 w-4 text-[var(--semantic-import-exposure)]"
                    aria-hidden="true"
                  />
                </div>
                <p className="mt-2 text-2xl font-semibold text-[var(--text-primary)]">
                  {state.data.stale_sources_count}
                </p>
                <p className="mt-1 flex items-center gap-1 text-xs text-[var(--text-secondary)] group-hover:text-[var(--text-primary)]">
                  {state.data.findings_needing_review} findings awaiting validation
                  <ArrowRight className="h-3 w-3" aria-hidden="true" />
                </p>
              </Link>
            </section>

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
              <section
                aria-label="Human review queue"
                className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-6 lg:col-span-6"
              >
                <div className="flex items-center justify-between border-b border-[var(--border-hairline)] pb-3">
                  <div>
                    <h2 className="text-base font-semibold text-[var(--text-primary)]">
                      Priority Human-Review Queue
                    </h2>
                    <p className="text-xs text-[var(--text-secondary)]">
                      Items flagged by validation, conflict detection, or staleness SLAs
                    </p>
                  </div>
                  <Link
                    href="/observatory"
                    className="text-xs font-medium text-stone-700 underline-offset-4 hover:underline"
                  >
                    Open Observatory
                  </Link>
                </div>

                <ul className="mt-4 space-y-3">
                  {state.data.review_queue.map((item) => (
                    <li key={item.item_id}>
                      <Link
                        href={item.target_href}
                        className="block rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)]/50 p-3.5 transition-colors hover:border-stone-400 hover:bg-[var(--bg-subtle)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-stone-900"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-[var(--semantic-risk)]">
                            <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                            {item.kind.replace("_", " ")}
                          </span>
                          <span className="text-xs text-[var(--text-muted)]">Inspect →</span>
                        </div>
                        <p className="mt-1 text-sm font-medium text-[var(--text-primary)]">
                          {item.title}
                        </p>
                        <p className="mt-0.5 text-xs leading-relaxed text-[var(--text-secondary)]">
                          {item.reason}
                        </p>
                      </Link>
                    </li>
                  ))}
                </ul>
              </section>

              <section
                aria-label="Top import exposure signals"
                className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-6 lg:col-span-6"
              >
                <div className="flex items-center justify-between border-b border-[var(--border-hairline)] pb-3">
                  <div>
                    <h2 className="flex items-center text-base font-semibold text-[var(--text-primary)]">
                      Import Exposure Anchor (HS 8507.60)
                      <InfoTooltip
                        label="HS-Coded Import Exposure"
                        explanation="Distinguishes China-origin imports from total Indian direct imports using the canonical Agent 1 latest annual series when available."
                      />
                    </h2>
                    <p className="text-xs text-[var(--text-secondary)]">
                      {state.data.top_import_signals.some((o) => !o.is_illustrative)
                        ? "Live UN Comtrade official direct imports & China exposure"
                        : "China dependency concentration vs. total India imports (illustrative fixture)"}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    {state.data.top_import_signals.some((o) => !o.is_illustrative) && (
                      <span className="rounded-full border border-emerald-300 bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-900">
                        Live UN Comtrade
                      </span>
                    )}
                    <Globe2 className="h-4 w-4 text-[var(--semantic-import-exposure)]" aria-hidden="true" />
                  </div>
                </div>

                <div className="mt-4 space-y-3">
                  {state.data.top_import_signals.map((obs) => (
                    <div
                      key={obs.observation_id}
                      className="rounded-lg border border-[var(--border-hairline)] p-3.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <span className="font-mono text-xs font-semibold text-[var(--text-muted)]">
                            {obs.hs_revision} · {obs.hs_code} · {obs.period}
                          </span>
                          <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                            Origin: {obs.origin_country}
                          </h3>
                        </div>
                        {obs.china_share_pct !== null && (obs.is_china || !obs.is_illustrative) && (
                          <span className="inline-flex items-center gap-1 rounded-full border border-amber-300 bg-amber-50 px-2.5 py-0.5 text-xs font-semibold text-amber-900">
                            China Share: {obs.china_share_pct.toFixed(1)}%
                          </span>
                        )}
                      </div>

                      <dl className="mt-3 grid grid-cols-3 gap-2 text-xs">
                        <div>
                          <dt className="text-[var(--text-muted)]">Value (USD)</dt>
                          <dd className="font-semibold text-[var(--text-primary)]">
                            {obs.import_value_usd !== null
                              ? `$${(obs.import_value_usd / 1_000_000).toLocaleString("en-US", {
                                  minimumFractionDigits: 1,
                                  maximumFractionDigits: 1,
                                })}M`
                              : "unknown"}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-[var(--text-muted)]">Value (INR Cr)</dt>
                          <dd className="font-semibold text-[var(--text-primary)]">
                            {obs.import_value_inr_crore !== null
                              ? `₹${obs.import_value_inr_crore.toLocaleString("en-IN")} Cr`
                              : "unknown"}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-[var(--text-muted)]">Physical Qty</dt>
                          <dd className="font-medium text-[var(--text-muted)]">
                            {obs.quantity !== null
                              ? `${obs.quantity} ${obs.quantity_unit ?? ""}`
                              : "unknown (mixed units)"}
                          </dd>
                        </div>
                      </dl>

                      <div className="mt-2.5 flex flex-wrap gap-1.5">
                        {obs.policy_levers.map((lever) => (
                          <span
                            key={lever}
                            className="rounded bg-[var(--bg-subtle)] px-2 py-0.5 text-[11px] font-medium text-[var(--text-secondary)]"
                          >
                            {lever}
                          </span>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            </div>

            <section aria-label="Anchor opportunities overview" className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-semibold text-[var(--text-primary)]">
                  Candidate Opportunity Landscape
                </h2>
                <Link
                  href="/opportunities"
                  className="text-sm font-medium text-stone-800 underline-offset-4 hover:underline"
                >
                  Open full explorer &amp; compare mode →
                </Link>
              </div>
              <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                {state.data.opportunities.map((opp) => (
                  <Link
                    key={opp.opportunity_id}
                    href={`/opportunities/${opp.opportunity_id}`}
                    className="flex flex-col justify-between rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5 transition-colors hover:border-stone-400 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-stone-900"
                  >
                    <div className="space-y-2.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <ScoreStatusBadge
                          status={opp.score_status}
                          score={opp.attractiveness_score}
                        />
                        <TrlBadge scale={opp.trl_scale} />
                      </div>
                      <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                        {opp.title}
                      </h3>
                      <p className="text-xs leading-relaxed text-[var(--text-secondary)]">
                        {opp.summary}
                      </p>
                    </div>
                    <div className="mt-4 flex items-center justify-between border-t border-[var(--border-hairline)] pt-3 text-xs text-[var(--text-muted)]">
                      <span>Confidence: {(opp.confidence_score * 100).toFixed(0)}%</span>
                      <span className="font-medium text-[var(--text-primary)]">Inspect →</span>
                    </div>
                  </Link>
                ))}
              </div>
            </section>
          </>
        )}

        <SystemHealthPanel />
      </div>
    </AppShell>
  );
}
