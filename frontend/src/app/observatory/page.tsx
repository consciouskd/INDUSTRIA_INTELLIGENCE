"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Activity, AlertTriangle, Database, FileWarning, Play } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { FreshnessBadge } from "@/components/SemanticBadge";
import { EmptyState, ErrorState, LoadingState } from "@/components/StateFeedback";
import {
  fetchAgentRuns,
  fetchFindings,
  fetchSources,
  runAdvancedRecyclingAgent,
  runImportIntelligenceAgent,
  runManufacturingOpportunityAgent,
  runSharedIntelligencePipeline,
} from "@/lib/api";
import type { AgentRunRecord, EvidenceFinding, SourceRecord } from "@/types/domain";

type ObservatoryState =
  | { kind: "loading" }
  | { kind: "ready"; findings: EvidenceFinding[]; sources: SourceRecord[]; runs: AgentRunRecord[] }
  | { kind: "error"; message: string };

export default function AgentObservatoryPage() {
  const [state, setState] = useState<ObservatoryState>({ kind: "loading" });
  const [agentFilter, setAgentFilter] = useState<string>("all");
  const [runningAgent, setRunningAgent] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [conflictsOnly, setConflictsOnly] = useState(false);
  const [staleOnly, setStaleOnly] = useState(false);

  const loadData = useCallback(async () => {
    setState({ kind: "loading" });
    try {
      const [findings, sources, runs] = await Promise.all([
        fetchFindings(),
        fetchSources(),
        fetchAgentRuns(),
      ]);
      setState({ kind: "ready", findings, sources, runs });
    } catch (error) {
      setState({
        kind: "error",
        message: error instanceof Error ? error.message : "Failed to load observatory data.",
      });
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleRunAgent = async (
    target: "import" | "recycling" | "manufacturing" | "pipeline"
  ) => {
    setRunningAgent(target);
    setActionMsg(null);
    try {
      if (target === "import") {
        const res = await runImportIntelligenceAgent({ use_live_comtrade: false });
        setActionMsg(`Completed ${res.agent_name} (${res.run_id}) in ${res.duration_ms} ms.`);
      } else if (target === "recycling") {
        const res = await runAdvancedRecyclingAgent({ verticals: ["li_ion_lfp"] });
        setActionMsg(`Completed ${res.agent_name} (${res.run_id}) in ${res.duration_ms} ms.`);
      } else if (target === "manufacturing") {
        const res = await runManufacturingOpportunityAgent({
          corridors: ["li_ion_cathode_battery"],
        });
        setActionMsg(`Completed ${res.agent_name} (${res.run_id}) in ${res.duration_ms} ms.`);
      } else {
        const res = await runSharedIntelligencePipeline({
          use_live_comtrade: false,
          use_live_literature: false,
        });
        setActionMsg(
          `Completed Shared Pipeline ${res.pipeline_run_id} (${res.material_links_count} links).`
        );
      }
      await loadData();
    } catch (error) {
      setActionMsg(error instanceof Error ? error.message : "Agent trigger failed.");
    } finally {
      setRunningAgent(null);
    }
  };

  const visibleRuns = useMemo(() => {
    if (state.kind !== "ready") return [];
    return agentFilter === "all"
      ? state.runs
      : state.runs.filter((r) => r.agent_id === agentFilter);
  }, [state, agentFilter]);

  const visibleFindings = useMemo(() => {
    if (state.kind !== "ready") return [];
    return state.findings.filter((f) => {
      if (agentFilter !== "all" && f.agent_id !== agentFilter) return false;
      if (conflictsOnly && f.conflicts.length === 0) return false;
      return true;
    });
  }, [state, agentFilter, conflictsOnly]);

  const visibleSources = useMemo(() => {
    if (state.kind !== "ready") return [];
    return staleOnly ? state.sources.filter((s) => s.freshness === "stale_data") : state.sources;
  }, [state, staleOnly]);

  return (
    <AppShell>
      <div className="space-y-8">
        <header className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-hairline)] pb-5">
          <div className="max-w-3xl space-y-1.5">
            <p className="text-xs font-semibold uppercase tracking-widest text-[var(--text-muted)]">
              Agent Observatory &amp; Provenance Monitor
            </p>
            <h1 className="text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
              Findings, conflicting claims, and source freshness SLAs
            </h1>
            <p className="text-sm text-[var(--text-secondary)]">
              Inspect structured agent outputs, side-by-side contradictions, and cadence freshness
              gates. Scheduled agent execution activates incrementally in Phases 2 and 5.
            </p>
          </div>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 py-1 text-xs font-medium text-[var(--text-secondary)]">
            <Activity className="h-3.5 w-3.5" aria-hidden="true" />
            Phase 1 Fixture Trail Active
          </span>
        </header>

        {state.kind === "loading" && (
          <LoadingState message="Loading findings and canonical source freshness..." />
        )}

        {state.kind === "error" && (
          <ErrorState
            title="Agent Observatory API unavailable"
            message={state.message}
            onRetry={() => void loadData()}
          />
        )}

        {state.kind === "ready" && (
          <div className="space-y-8">
            <section aria-label="Agent execution runs" className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="flex items-center gap-2 text-base font-semibold text-[var(--text-primary)]">
                  <Activity className="h-4 w-4 text-[var(--semantic-emerging)]" aria-hidden="true" />
                  Runtime Agent Execution Trail ({visibleRuns.length})
                </h2>

                <div className="flex flex-wrap items-center gap-2">
                  <select
                    aria-label="Filter observatory by runtime agent"
                    value={agentFilter}
                    onChange={(e) => setAgentFilter(e.target.value)}
                    className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
                  >
                    <option value="all">All Agents (1, 2, 3)</option>
                    <option value="import_intelligence">Agent 1: Import Intelligence</option>
                    <option value="advanced_recycling">Agent 2: Advanced Recycling</option>
                    <option value="manufacturing_opportunity">Agent 3: Manufacturing Opportunity</option>
                  </select>

                  <button
                    type="button"
                    disabled={runningAgent !== null}
                    onClick={() => void handleRunAgent("recycling")}
                    className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs font-medium hover:bg-[var(--bg-subtle)] disabled:opacity-50"
                  >
                    <Play className="h-3 w-3" aria-hidden="true" />
                    {runningAgent === "recycling" ? "Running..." : "Run Agent 2"}
                  </button>
                  <button
                    type="button"
                    disabled={runningAgent !== null}
                    onClick={() => void handleRunAgent("manufacturing")}
                    className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs font-medium hover:bg-[var(--bg-subtle)] disabled:opacity-50"
                  >
                    <Play className="h-3 w-3" aria-hidden="true" />
                    {runningAgent === "manufacturing" ? "Running..." : "Run Agent 3"}
                  </button>
                  <button
                    type="button"
                    disabled={runningAgent !== null}
                    onClick={() => void handleRunAgent("pipeline")}
                    className="inline-flex items-center gap-1 rounded-lg bg-stone-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-stone-800 disabled:opacity-50"
                  >
                    <Play className="h-3 w-3" aria-hidden="true" />
                    {runningAgent === "pipeline" ? "Syncing..." : "Run Shared Pipeline"}
                  </button>
                </div>
              </div>

              {actionMsg && (
                <div className="rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-2 text-xs text-emerald-950">
                  {actionMsg}
                </div>
              )}

              {visibleRuns.length === 0 ? (
                <div className="rounded-xl border border-dashed border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5 text-xs text-[var(--text-secondary)]">
                  No execution runs recorded for this filter yet. Trigger an agent above to inspect
                  its duration, provenance mode, and emitted findings.
                </div>
              ) : (
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  {visibleRuns.slice(0, 8).map((run) => (
                    <article
                      key={run.run_id}
                      className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-[var(--text-primary)]">
                          {run.agent_name} · {run.run_id}
                        </span>
                        <span className="rounded-full border border-emerald-300 bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-900">
                          {run.status} ({run.duration_ms} ms)
                        </span>
                      </div>
                      <p className="mt-1 text-[var(--text-secondary)]">{run.charter_summary}</p>
                      <p className="mt-2 font-mono text-[11px] text-[var(--text-muted)]">
                        Provider: {run.provider_used} · Mode: {run.source_mode} · Obs:{" "}
                        {run.observations_ingested} · Findings: {run.findings_emitted}
                      </p>
                      {run.warnings.length > 0 && (
                        <p className="mt-1.5 text-[11px] text-[var(--semantic-import-exposure)]">
                          Warnings: {run.warnings.join("; ")}
                        </p>
                      )}
                    </article>
                  ))}
                </div>
              )}
            </section>

            <section aria-label="Structured findings and conflicts" className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="flex items-center gap-2 text-base font-semibold text-[var(--text-primary)]">
                  <FileWarning className="h-4 w-4 text-[var(--semantic-import-exposure)]" aria-hidden="true" />
                  Structured Findings ({visibleFindings.length})
                </h2>
                <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-[var(--text-primary)]">
                  <input
                    type="checkbox"
                    checked={conflictsOnly}
                    onChange={(e) => setConflictsOnly(e.target.checked)}
                    className="h-4 w-4 rounded border-stone-300"
                  />
                  Show conflicting claims only
                </label>
              </div>

              {visibleFindings.length === 0 ? (
                <EmptyState
                  title="No matching findings"
                  description="Reset the conflict filter to view all structured findings."
                  onReset={() => setConflictsOnly(false)}
                />
              ) : (
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  {visibleFindings.map((finding) => (
                    <article
                      key={finding.finding_id}
                      className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-mono text-[11px] text-[var(--text-muted)]">
                          agent:{finding.agent_id} · {finding.claim_type}
                        </span>
                        <FreshnessBadge freshness={finding.freshness} />
                      </div>
                      <h3 className="mt-2 text-sm font-semibold text-[var(--text-primary)]">
                        {finding.title}
                      </h3>
                      <p className="mt-1 leading-relaxed text-[var(--text-secondary)]">
                        {finding.claim}
                      </p>
                      <p className="mt-2 text-[11px] text-[var(--text-muted)]">
                        Limitations: {finding.limitations}
                      </p>
                      {finding.conflicts.length > 0 && (
                        <div className="mt-3 flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 p-2.5 text-amber-950">
                          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                          <span>
                            <strong>Conflict:</strong>{" "}
                            {finding.conflicts
                              .map((c) => `${c.claim_value} (${c.conflicting_finding_id})`)
                              .join("; ")}
                          </span>
                        </div>
                      )}
                      <div className="mt-3 flex items-center justify-between border-t border-[var(--border-hairline)] pt-2.5 text-[11px] text-[var(--text-muted)]">
                        <span>Next step: {finding.next_validation_step}</span>
                        <span className="font-mono uppercase">{finding.status}</span>
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </section>

            <section aria-label="Canonical source freshness monitor" className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="flex items-center gap-2 text-base font-semibold text-[var(--text-primary)]">
                  <Database className="h-4 w-4 text-[var(--text-secondary)]" aria-hidden="true" />
                  Canonical Source Freshness ({visibleSources.length})
                </h2>
                <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-[var(--text-primary)]">
                  <input
                    type="checkbox"
                    checked={staleOnly}
                    onChange={(e) => setStaleOnly(e.target.checked)}
                    className="h-4 w-4 rounded border-stone-300"
                  />
                  Show stale_data sources only
                </label>
              </div>

              <div className="overflow-x-auto rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-[var(--border-hairline)] bg-[var(--bg-subtle)] text-[var(--text-muted)]">
                      <th className="px-4 py-2.5 font-medium">Source</th>
                      <th className="px-4 py-2.5 font-medium">Cadence</th>
                      <th className="px-4 py-2.5 font-medium">Published</th>
                      <th className="px-4 py-2.5 font-medium">Retrieved</th>
                      <th className="px-4 py-2.5 font-medium">SLA Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-hairline)]">
                    {visibleSources.map((src) => (
                      <tr key={src.source_id}>
                        <td className="px-4 py-3">
                          <div className="font-medium text-[var(--text-primary)]">{src.title}</div>
                          <div className="text-[11px] text-[var(--text-muted)]">
                            {src.publisher} · {src.limitations}
                          </div>
                        </td>
                        <td className="px-4 py-3 font-mono">{src.cadence}</td>
                        <td className="px-4 py-3 font-mono">{src.publication_date ?? "unknown"}</td>
                        <td className="px-4 py-3 font-mono">{src.retrieved_at.slice(0, 10)}</td>
                        <td className="px-4 py-3">
                          <FreshnessBadge freshness={src.freshness} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </div>
        )}
      </div>
    </AppShell>
  );
}
