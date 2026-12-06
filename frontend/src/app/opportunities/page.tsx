"use client";

import Link from "next/link";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ArrowRight, CheckSquare, Search, ShieldAlert, Square, X } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { InfoTooltip } from "@/components/InfoTooltip";
import { ScoreStatusBadge, TrlBadge } from "@/components/SemanticBadge";
import { EmptyState, ErrorState, LoadingState } from "@/components/StateFeedback";
import { fetchCompareSelection, fetchOpportunities, saveCompareSelection } from "@/lib/api";
import type { OpportunitySummary, ScaleTier } from "@/types/domain";

type LoadState =
  | { kind: "loading" }
  | { kind: "ready"; items: OpportunitySummary[] }
  | { kind: "error"; message: string };

function OpportunityExplorerContent() {
  const searchParams = useSearchParams();
  const initialStatus = searchParams.get("status") ?? "all";

  const [state, setState] = useState<LoadState>({ kind: "loading" });
  const [query, setQuery] = useState("");
  const [sectorFilter, setSectorFilter] = useState("all");
  const [trlFilter, setTrlFilter] = useState<ScaleTier | "all">("all");
  const [statusFilter, setStatusFilter] = useState<string>(initialStatus);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);

  const loadOpportunities = useCallback(async () => {
    setState({ kind: "loading" });
    try {
      const [items, compare] = await Promise.all([
        fetchOpportunities(),
        fetchCompareSelection(),
      ]);
      setState({ kind: "ready", items });
      setSelectedIds(compare.opportunity_ids);
    } catch (error) {
      setState({
        kind: "error",
        message: error instanceof Error ? error.message : "Failed to load opportunities.",
      });
    }
  }, []);

  useEffect(() => {
    void loadOpportunities();
  }, [loadOpportunities]);

  const sectors = useMemo(() => {
    if (state.kind !== "ready") return [];
    return Array.from(new Set(state.items.map((item) => item.sector)));
  }, [state]);

  const filteredItems = useMemo(() => {
    if (state.kind !== "ready") return [];
    const q = query.trim().toLowerCase();
    return state.items.filter((item) => {
      if (sectorFilter !== "all" && item.sector !== sectorFilter) return false;
      if (trlFilter !== "all" && item.trl_scale !== trlFilter) return false;
      if (statusFilter !== "all" && item.score_status !== statusFilter) return false;
      if (!q) return true;
      return (
        item.title.toLowerCase().includes(q) ||
        item.corridor.toLowerCase().includes(q) ||
        item.summary.toLowerCase().includes(q) ||
        item.primary_hs_codes.some((hs) => hs.toLowerCase().includes(q))
      );
    });
  }, [state, query, sectorFilter, trlFilter, statusFilter]);

  const selectedOpportunities = useMemo(() => {
    if (state.kind !== "ready") return [];
    return state.items.filter((item) => selectedIds.includes(item.opportunity_id));
  }, [state, selectedIds]);

  const toggleCompare = async (opportunityId: string) => {
    const prev = selectedIds;
    const next = prev.includes(opportunityId)
      ? prev.filter((id) => id !== opportunityId)
      : prev.length < 3
        ? [...prev, opportunityId]
        : prev;
    if (next === prev) return;
    setSelectedIds(next);
    try {
      const saved = await saveCompareSelection(next);
      setSelectedIds(saved.opportunity_ids);
    } catch {
      setSelectedIds(prev);
    }
  };

  const clearCompare = async () => {
    const prev = selectedIds;
    setSelectedIds([]);
    try {
      await saveCompareSelection([]);
    } catch {
      setSelectedIds(prev);
    }
  };

  const resetFilters = () => {
    setQuery("");
    setSectorFilter("all");
    setTrlFilter("all");
    setStatusFilter("all");
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <header className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-hairline)] pb-5">
          <div className="max-w-3xl space-y-1.5">
            <p className="text-xs font-semibold uppercase tracking-widest text-[var(--text-muted)]">
              Opportunity Explorer
            </p>
            <h1 className="text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
              Compare evidence-backed industrial opportunities
            </h1>
            <p className="text-sm text-[var(--text-secondary)]">
              Filter by corridor, TRL scale, or evidence gate status. Select up to 3 opportunities
              to compare attractiveness separately from evidence confidence.
            </p>
          </div>
          <div className="flex items-center gap-2 text-xs text-[var(--text-muted)]">
            <span>Confidence vs. Attractiveness</span>
            <InfoTooltip
              label="Confidence Separation"
              explanation="Attractiveness measures commercial/strategic upside (0–100), while Confidence (0–100%) reflects evidence coverage and source quality. An idea missing core dimensions stays locked as insufficient_evidence."
            />
          </div>
        </header>

        <section
          aria-label="Filter controls"
          className="grid grid-cols-1 gap-3 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 md:grid-cols-4"
        >
          <label className="block">
            <span className="text-xs font-medium text-[var(--text-muted)]">Search keyword / HS</span>
            <div className="relative mt-1">
              <Search
                className="pointer-events-none absolute top-2.5 left-2.5 h-4 w-4 text-[var(--text-muted)]"
                aria-hidden="true"
              />
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="LFP, 85076000, Solar..."
                className="w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] py-1.5 pr-3 pl-8 text-sm text-[var(--text-primary)] focus-visible:outline-2 focus-visible:outline-stone-900"
              />
            </div>
          </label>

          <label className="block">
            <span className="text-xs font-medium text-[var(--text-muted)]">Sector</span>
            <select
              value={sectorFilter}
              onChange={(e) => setSectorFilter(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-3 py-1.5 text-sm text-[var(--text-primary)] focus-visible:outline-2 focus-visible:outline-stone-900"
            >
              <option value="all">All Sectors</option>
              {sectors.map((sec) => (
                <option key={sec} value={sec}>
                  {sec}
                </option>
              ))}
            </select>
          </label>

          <label className="block">
            <span className="text-xs font-medium text-[var(--text-muted)]">TRL Scale</span>
            <select
              value={trlFilter}
              onChange={(e) => setTrlFilter(e.target.value as ScaleTier | "all")}
              className="mt-1 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-3 py-1.5 text-sm text-[var(--text-primary)] focus-visible:outline-2 focus-visible:outline-stone-900"
            >
              <option value="all">All Scales</option>
              <option value="commercial">Commercial</option>
              <option value="pilot">Pilot</option>
              <option value="laboratory">Laboratory</option>
            </select>
          </label>

          <label className="block">
            <span className="text-xs font-medium text-[var(--text-muted)]">Evidence Gate</span>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-3 py-1.5 text-sm text-[var(--text-primary)] focus-visible:outline-2 focus-visible:outline-stone-900"
            >
              <option value="all">All Statuses</option>
              <option value="scored">Scored</option>
              <option value="insufficient_evidence">Insufficient Evidence (Gated)</option>
            </select>
          </label>
        </section>

        {selectedOpportunities.length >= 2 && (
          <section
            aria-label="Side-by-side opportunity comparison"
            className="rounded-xl border-2 border-stone-900 bg-[var(--bg-surface)] p-5"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-hairline)] pb-3">
              <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                Compare Mode ({selectedOpportunities.length} selected)
              </h2>
              <button
                type="button"
                onClick={() => void clearCompare()}
                className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)]"
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
                Clear selection
              </button>
            </div>

            <div className="mt-4 overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-[var(--border-hairline)] text-[var(--text-muted)]">
                    <th className="py-2 pr-4 font-medium">Criterion</th>
                    {selectedOpportunities.map((opp) => (
                      <th key={opp.opportunity_id} className="min-w-[200px] py-2 pr-4 font-semibold text-[var(--text-primary)]">
                        {opp.title}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-hairline)]">
                  <tr>
                    <td className="py-2.5 pr-4 font-medium text-[var(--text-muted)]">Score Status</td>
                    {selectedOpportunities.map((opp) => (
                      <td key={opp.opportunity_id} className="py-2.5 pr-4">
                        <ScoreStatusBadge
                          status={opp.score_status}
                          score={opp.attractiveness_score}
                        />
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="py-2.5 pr-4 font-medium text-[var(--text-muted)]">Evidence Confidence</td>
                    {selectedOpportunities.map((opp) => (
                      <td key={opp.opportunity_id} className="py-2.5 pr-4 font-semibold">
                        {(opp.confidence_score * 100).toFixed(0)}%
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="py-2.5 pr-4 font-medium text-[var(--text-muted)]">TRL Scale</td>
                    {selectedOpportunities.map((opp) => (
                      <td key={opp.opportunity_id} className="py-2.5 pr-4">
                        <TrlBadge scale={opp.trl_scale} />
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="py-2.5 pr-4 font-medium text-[var(--text-muted)]">HS Codes</td>
                    {selectedOpportunities.map((opp) => (
                      <td key={opp.opportunity_id} className="py-2.5 pr-4 font-mono">
                        {opp.primary_hs_codes.join(", ")}
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="py-2.5 pr-4 font-medium text-[var(--text-muted)]">Blocking Risk Flags</td>
                    {selectedOpportunities.map((opp) => (
                      <td key={opp.opportunity_id} className="py-2.5 pr-4">
                        {opp.blocking_risk_flags.length > 0 ? (
                          <span className="text-[var(--semantic-risk)]">
                            {opp.blocking_risk_flags.join(", ")}
                          </span>
                        ) : (
                          <span className="text-[var(--text-muted)]">None flagged</span>
                        )}
                      </td>
                    ))}
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
        )}

        {state.kind === "loading" && <LoadingState message="Loading opportunity landscape..." />}

        {state.kind === "error" && (
          <ErrorState
            title="Could not load opportunities"
            message={state.message}
            onRetry={() => void loadOpportunities()}
          />
        )}

        {state.kind === "ready" && filteredItems.length === 0 && (
          <EmptyState
            title="No opportunities match the active filters"
            description="Adjust your keyword, sector, TRL tier, or evidence-gate filter to view tracked corridors."
            onReset={resetFilters}
          />
        )}

        {state.kind === "ready" && filteredItems.length > 0 && (
          <div className="space-y-4">
            <p className="text-xs text-[var(--text-muted)]">
              Showing {filteredItems.length} of {state.items.length} opportunities. Select 2–3 cards
              below to open side-by-side comparison.
            </p>
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
              {filteredItems.map((opp) => {
                const isSelected = selectedIds.includes(opp.opportunity_id);
                return (
                  <article
                    key={opp.opportunity_id}
                    className={`flex flex-col justify-between rounded-xl border bg-[var(--bg-surface)] p-5 transition-colors ${
                      isSelected ? "border-stone-900 ring-1 ring-stone-900" : "border-[var(--border-hairline)]"
                    }`}
                  >
                    <div className="space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-xs font-medium text-[var(--text-muted)]">
                          {opp.corridor}
                        </span>
                        <button
                          type="button"
                          onClick={() => toggleCompare(opp.opportunity_id)}
                          aria-pressed={isSelected}
                          className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-stone-200 focus-visible:outline-2 focus-visible:outline-stone-900"
                        >
                          {isSelected ? (
                            <CheckSquare className="h-3.5 w-3.5" aria-hidden="true" />
                          ) : (
                            <Square className="h-3.5 w-3.5" aria-hidden="true" />
                          )}
                          {isSelected ? "In Compare" : "Compare"}
                        </button>
                      </div>

                      <div className="flex flex-wrap gap-2">
                        <ScoreStatusBadge
                          status={opp.score_status}
                          score={opp.attractiveness_score}
                        />
                        <TrlBadge scale={opp.trl_scale} />
                      </div>

                      <h2 className="text-base font-semibold text-[var(--text-primary)]">
                        {opp.title}
                      </h2>
                      <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
                        {opp.summary}
                      </p>

                      {opp.blocking_risk_flags.length > 0 && (
                        <div className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-2.5 text-xs text-red-900">
                          <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                          <span>Risk gate: {opp.blocking_risk_flags.join(", ")}</span>
                        </div>
                      )}
                    </div>

                    <div className="mt-5 flex items-center justify-between border-t border-[var(--border-hairline)] pt-3 text-xs">
                      <span className="text-[var(--text-muted)]">
                        Confidence: <strong className="text-[var(--text-primary)]">{(opp.confidence_score * 100).toFixed(0)}%</strong> · HS{" "}
                        <span className="font-mono">{opp.primary_hs_codes.join(", ")}</span>
                      </span>
                      <Link
                        href={`/opportunities/${opp.opportunity_id}`}
                        className="inline-flex items-center gap-1 font-semibold text-stone-900 underline-offset-4 hover:underline"
                      >
                        Detail
                        <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                      </Link>
                    </div>
                  </article>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}

export default function OpportunityExplorerPage() {
  return (
    <Suspense
      fallback={
        <AppShell>
          <LoadingState message="Initializing Opportunity Explorer..." />
        </AppShell>
      }
    >
      <OpportunityExplorerContent />
    </Suspense>
  );
}
