"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Database,
  FileWarning,
  GitCompare,
  Globe,
  Play,
  Scale,
  ShieldCheck,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { FreshnessBadge } from "@/components/SemanticBadge";
import { EmptyState, ErrorState, LoadingState } from "@/components/StateFeedback";
import {
  fetchAgentRunsPage,
  fetchFindingsPage,
  fetchIbmMineralsStatus,
  fetchMineralsMatrix,
  fetchPolicyRegulations,
  fetchSourceRegistry,
  fetchSources,
  fetchSyncRuns,
  fetchWorkspaceDuplicates,
  importIbmMinerals,
  reviewFinding,
  reviewPolicyRegulation,
  runAdvancedRecyclingAgent,
  runImportIntelligenceAgent,
  runManufacturingOpportunityAgent,
  runSharedIntelligencePipeline,
  syncUsgsMinerals,
} from "@/lib/api";
import type {
  AgentRunsPageResponse,
  DeduplicationReport,
  DuplicateCluster,
  ExternalSourceRegistryItem,
  ExternalSyncRunItem,
  FindingStatus,
  FindingsPageResponse,
  IbmMineralsStatusResponse,
  MineralSupplyMatrixResponse,
  PolicyAuthority,
  PolicyRegulationItem,
  PolicyReviewStatus,
  SourceRecord,
} from "@/types/domain";

type ObservatoryState =
  | { kind: "loading" }
  | {
      kind: "ready";
      findingsPage: FindingsPageResponse;
      sources: SourceRecord[];
      runsPage: AgentRunsPageResponse;
      duplicates: DeduplicationReport;
      registry: ExternalSourceRegistryItem[];
      syncRuns: ExternalSyncRunItem[];
      policies: PolicyRegulationItem[];
      mineralsMatrix: MineralSupplyMatrixResponse;
      ibmStatus: IbmMineralsStatusResponse;
    }
  | { kind: "error"; message: string };

const FINDING_STATUS_BADGE: Record<FindingStatus, string> = {
  validated: "border-emerald-300 bg-emerald-50 text-emerald-900",
  needs_validation: "border-amber-300 bg-amber-50 text-amber-900",
  rejected: "border-red-300 bg-red-50 text-red-900",
  superseded: "border-stone-300 bg-stone-100 text-stone-700",
  new: "border-sky-300 bg-sky-50 text-sky-900",
};

const CLUSTER_ACTION_LABEL: Record<DuplicateCluster["recommended_action"], string> = {
  preserve_side_by_side_conflict: "Preserve Side-by-Side Conflict",
  review_and_supersede_if_redundant: "Review & Supersede If Redundant",
  link_as_related_corridor: "Link as Related Corridor",
};

export default function AgentObservatoryPage() {
  const [state, setState] = useState<ObservatoryState>({ kind: "loading" });
  const [agentFilter, setAgentFilter] = useState<string>("all");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [findingSearch, setFindingSearch] = useState<string>("");
  const [findingsPageNum, setFindingsPageNum] = useState<number>(1);
  const [runsPageNum, setRunsPageNum] = useState<number>(1);
  const [runningAgent, setRunningAgent] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [conflictsOnly, setConflictsOnly] = useState(false);
  const [staleOnly, setStaleOnly] = useState(false);

  // Inline evidence review drawer state
  const [activeReviewFindingId, setActiveReviewFindingId] = useState<string | null>(null);
  const [reviewerName, setReviewerName] = useState<string>("human_analyst");
  const [reviewRationale, setReviewRationale] = useState<string>("");
  const [supersedeTargetId, setSupersedeTargetId] = useState<string>("");
  const [submittingReview, setSubmittingReview] = useState<boolean>(false);
  const [reviewError, setReviewError] = useState<string | null>(null);

  // External Source Registry & Official Policy Registry filters/actions
  const [authorityFilter, setAuthorityFilter] = useState<"all" | PolicyAuthority>("all");
  const [submittingPolicyId, setSubmittingPolicyId] = useState<string | null>(null);
  const [syncingUsgs, setSyncingUsgs] = useState(false);
  const [importingIbm, setImportingIbm] = useState(false);
  const [ibmSourceKey, setIbmSourceKey] = useState<"src-reg-ibm-myb" | "src-reg-ibm-nmi">(
    "src-reg-ibm-myb"
  );

  const loadData = useCallback(async () => {
    setState((prev) => (prev.kind === "ready" ? prev : { kind: "loading" }));
    try {
      const [
        findingsPage,
        sources,
        runsPage,
        duplicates,
        registry,
        syncRuns,
        policies,
        mineralsMatrix,
        ibmStatus,
      ] = await Promise.all([
        fetchFindingsPage({
          page: findingsPageNum,
          pageSize: 12,
          agentId: agentFilter,
          status: statusFilter,
          conflictsOnly,
          search: findingSearch,
        }),
        fetchSources(),
        fetchAgentRunsPage({
          page: runsPageNum,
          pageSize: 10,
          agentId: agentFilter,
        }),
        fetchWorkspaceDuplicates(),
        fetchSourceRegistry(),
        fetchSyncRuns(undefined, 15),
        fetchPolicyRegulations(),
        fetchMineralsMatrix(),
        fetchIbmMineralsStatus(),
      ]);
      setState({
        kind: "ready",
        findingsPage,
        sources,
        runsPage,
        duplicates,
        registry,
        syncRuns,
        policies,
        mineralsMatrix,
        ibmStatus,
      });
    } catch (error) {
      setState({
        kind: "error",
        message: error instanceof Error ? error.message : "Failed to load observatory data.",
      });
    }
  }, [agentFilter, conflictsOnly, findingSearch, findingsPageNum, runsPageNum, statusFilter]);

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

  const handleOpenReview = (findingId: string) => {
    setReviewError(null);
    if (activeReviewFindingId === findingId) {
      setActiveReviewFindingId(null);
      return;
    }
    setActiveReviewFindingId(findingId);
    setReviewRationale("");
    setSupersedeTargetId("");
  };

  const handleSubmitFindingReview = async (
    findingId: string,
    targetStatus: "validated" | "needs_validation" | "rejected" | "superseded"
  ) => {
    const rationale = reviewRationale.trim();
    if (rationale.length < 5) {
      setReviewError("Please provide a written rationale (at least 5 characters).");
      return;
    }
    if (targetStatus === "superseded" && !supersedeTargetId) {
      setReviewError("Select a replacement finding when marking a finding as superseded.");
      return;
    }

    setSubmittingReview(true);
    setReviewError(null);
    setActionMsg(null);
    try {
      const res = await reviewFinding(findingId, {
        status: targetStatus,
        reviewer: reviewerName.trim() || "human_analyst",
        rationale,
        superseded_by_finding_id: targetStatus === "superseded" ? supersedeTargetId : null,
      });
      setActionMsg(
        `Finding ${res.finding.finding_id} updated to '${res.finding.status}' (audit ${res.audit_event.event_id}). Historical claim preserved.`
      );
      setActiveReviewFindingId(null);
      setReviewRationale("");
      setSupersedeTargetId("");
      await loadData();
    } catch (error) {
      setReviewError(error instanceof Error ? error.message : "Failed to update finding review.");
    } finally {
      setSubmittingReview(false);
    }
  };

  const handlePolicyReview = async (
    regulationId: string,
    targetStatus: PolicyReviewStatus
  ) => {
    setSubmittingPolicyId(regulationId);
    setActionMsg(null);
    try {
      const updated = await reviewPolicyRegulation(regulationId, {
        review_status: targetStatus,
        reviewer: reviewerName.trim() || "human_analyst",
        rationale:
          targetStatus === "validated"
            ? "Verified regulatory notification text and HS code mapping in Observatory."
            : "Flagged policy entry for additional official notification verification.",
      });
      setActionMsg(
        `Policy ${updated.notification_ref} marked '${updated.review_status}' with immutable audit entry.`
      );
      await loadData();
    } catch (error) {
      setActionMsg(error instanceof Error ? error.message : "Failed to update policy review.");
    } finally {
      setSubmittingPolicyId(null);
    }
  };

  const handleSyncUsgs = async () => {
    setSyncingUsgs(true);
    setActionMsg(null);
    try {
      const res = await syncUsgsMinerals({ strategic_only: true });
      if (res.error) {
        setActionMsg(`USGS MCS sync failed: ${res.error}`);
      } else {
        setActionMsg(
          `USGS MCS sync (${res.sync_run_id}) ingested ${res.rows_parsed} rows into ${res.findings_upserted} idempotent findings (${res.withheld_count} W/XX/NA preserved as NULL).`
        );
      }
      await loadData();
    } catch (error) {
      setActionMsg(error instanceof Error ? error.message : "USGS MCS sync failed.");
    } finally {
      setSyncingUsgs(false);
    }
  };

  const visiblePolicies = useMemo(() => {
    if (state.kind !== "ready") return [];
    return authorityFilter === "all"
      ? state.policies
      : state.policies.filter((p) => p.authority === authorityFilter);
  }, [state, authorityFilter]);

  const visibleRuns = useMemo(() => {
    if (state.kind !== "ready") return [];
    return state.runsPage.items;
  }, [state]);

  const visibleFindings = useMemo(() => {
    if (state.kind !== "ready") return [];
    return state.findingsPage.items;
  }, [state]);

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
            Governance &amp; Ingestion Audit Trail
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
                  Runtime Agent Execution Trail ({state.runsPage.total})
                </h2>

                <div className="flex flex-wrap items-center gap-2">
                  <select
                    aria-label="Filter observatory by runtime agent"
                    value={agentFilter}
                    onChange={(e) => {
                      setAgentFilter(e.target.value);
                      setFindingsPageNum(1);
                      setRunsPageNum(1);
                    }}
                    className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
                  >
                    <option value="all">All Agents</option>
                    {state.findingsPage.summary_counts.agent_ids.map((aid) => (
                      <option key={aid} value={aid}>
                        {aid}
                      </option>
                    ))}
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
                  {visibleRuns.map((run) => (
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

              {state.runsPage.total_pages > 1 && (
                <div className="flex items-center justify-between rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 py-2 text-xs">
                  <span className="text-[var(--text-secondary)]">
                    Runs page <strong className="text-[var(--text-primary)]">{state.runsPage.page}</strong> of{" "}
                    <strong className="text-[var(--text-primary)]">{state.runsPage.total_pages}</strong> (
                    {state.runsPage.total} total)
                  </span>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={!state.runsPage.has_prev}
                      onClick={() => setRunsPageNum((p) => Math.max(1, p - 1))}
                      className="rounded border border-[var(--border-hairline)] px-2.5 py-1 font-medium disabled:opacity-40"
                    >
                      Previous
                    </button>
                    <button
                      type="button"
                      disabled={!state.runsPage.has_next}
                      onClick={() => setRunsPageNum((p) => p + 1)}
                      className="rounded border border-[var(--border-hairline)] px-2.5 py-1 font-medium disabled:opacity-40"
                    >
                      Next
                    </button>
                  </div>
                </div>
              )}
            </section>

            <section aria-label="Structured findings and conflicts" className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="flex items-center gap-2 text-base font-semibold text-[var(--text-primary)]">
                    <FileWarning className="h-4 w-4 text-[var(--semantic-import-exposure)]" aria-hidden="true" />
                    Structured Findings &amp; Human Review ({state.findingsPage.total} matching /{" "}
                    {state.findingsPage.summary_counts.total_all} total)
                  </h2>
                  <p className="mt-1 flex flex-wrap gap-3 text-[11px] text-[var(--text-secondary)]">
                    <span>Validated: {state.findingsPage.summary_counts.validated}</span>
                    <span>Needs validation: {state.findingsPage.summary_counts.needs_validation}</span>
                    <span>Conflicts: {state.findingsPage.summary_counts.conflicts}</span>
                    <span>Live: {state.findingsPage.summary_counts.live}</span>
                    <span>Illustrative: {state.findingsPage.summary_counts.illustrative}</span>
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-3">
                  <input
                    type="search"
                    aria-label="Search findings by ID, title or claim"
                    value={findingSearch}
                    onChange={(e) => {
                      setFindingSearch(e.target.value);
                      setFindingsPageNum(1);
                    }}
                    placeholder="Search ID, mineral, HS..."
                    className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
                  />
                  <select
                    aria-label="Filter findings by review status"
                    value={statusFilter}
                    onChange={(e) => {
                      setStatusFilter(e.target.value);
                      setFindingsPageNum(1);
                    }}
                    className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
                  >
                    <option value="all">All Statuses</option>
                    <option value="needs_validation">Needs Validation</option>
                    <option value="validated">Validated</option>
                    <option value="new">New</option>
                    <option value="rejected">Rejected</option>
                    <option value="superseded">Superseded</option>
                  </select>
                  <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-[var(--text-primary)]">
                    <input
                      type="checkbox"
                      checked={conflictsOnly}
                      onChange={(e) => {
                        setConflictsOnly(e.target.checked);
                        setFindingsPageNum(1);
                      }}
                      className="h-4 w-4 rounded border-stone-300"
                    />
                    Show conflicting claims only
                  </label>
                </div>
              </div>

              {visibleFindings.length === 0 ? (
                <EmptyState
                  title="No matching findings"
                  description="Reset the status, search, or conflict filters to view all structured findings."
                  onReset={() => {
                    setConflictsOnly(false);
                    setStatusFilter("all");
                    setFindingSearch("");
                    setFindingsPageNum(1);
                  }}
                />
              ) : (
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  {visibleFindings.map((finding) => {
                    const isReviewing = activeReviewFindingId === finding.finding_id;
                    return (
                      <article
                        key={finding.finding_id}
                        id={`finding-${finding.finding_id}`}
                        className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5 text-xs"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-mono text-[11px] text-[var(--text-muted)]">
                            {finding.finding_id} · agent:{finding.agent_id} · {finding.claim_type}
                          </span>
                          <div className="flex items-center gap-1.5">
                            <span
                              className={`rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold uppercase ${FINDING_STATUS_BADGE[finding.status]}`}
                            >
                              {finding.status}
                            </span>
                            <FreshnessBadge freshness={finding.freshness} />
                          </div>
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
                        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border-hairline)] pt-2.5 text-[11px] text-[var(--text-muted)]">
                          <span>Next step: {finding.next_validation_step}</span>
                          <button
                            type="button"
                            onClick={() => handleOpenReview(finding.finding_id)}
                            className="inline-flex items-center gap-1 rounded-md border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-2.5 py-1 text-[11px] font-medium text-[var(--text-primary)] hover:bg-[var(--bg-subtle)]"
                          >
                            <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                            {isReviewing ? "Close Review" : "Review Finding"}
                          </button>
                        </div>

                        {isReviewing && (
                          <div className="mt-3 space-y-2.5 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-3">
                            <p className="text-[11px] font-medium text-[var(--text-primary)]">
                              Audited Status Transition (preserves original claim &amp; source attribution)
                            </p>
                            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                              <input
                                type="text"
                                aria-label="Reviewer identity"
                                value={reviewerName}
                                onChange={(e) => setReviewerName(e.target.value)}
                                placeholder="Reviewer (e.g. human_analyst)"
                                className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2 py-1 text-xs text-[var(--text-primary)]"
                              />
                              <select
                                aria-label="Superseding replacement finding"
                                value={supersedeTargetId}
                                onChange={(e) => setSupersedeTargetId(e.target.value)}
                                className="rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2 py-1 text-xs text-[var(--text-primary)]"
                              >
                                <option value="">Supersede replacement (only if superseding)...</option>
                                {state.findingsPage.items
                                  .filter((other) => other.finding_id !== finding.finding_id)
                                  .map((other) => (
                                    <option key={other.finding_id} value={other.finding_id}>
                                      {other.finding_id} — {other.title.slice(0, 48)}
                                    </option>
                                  ))}
                              </select>
                            </div>
                            <textarea
                              aria-label="Evidence review rationale"
                              rows={2}
                              value={reviewRationale}
                              onChange={(e) => setReviewRationale(e.target.value)}
                              placeholder="Enter verification rationale (min 5 characters)..."
                              className="w-full rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
                            />
                            {reviewError && (
                              <p className="text-[11px] font-medium text-red-700" role="alert">
                                {reviewError}
                              </p>
                            )}
                            <div className="flex flex-wrap gap-1.5">
                              <button
                                type="button"
                                disabled={submittingReview}
                                onClick={() => void handleSubmitFindingReview(finding.finding_id, "validated")}
                                className="inline-flex items-center gap-1 rounded bg-emerald-700 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-emerald-800 disabled:opacity-50"
                              >
                                <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                                Validate
                              </button>
                              <button
                                type="button"
                                disabled={submittingReview}
                                onClick={() =>
                                  void handleSubmitFindingReview(finding.finding_id, "needs_validation")
                                }
                                className="rounded border border-amber-300 bg-amber-50 px-2.5 py-1 text-[11px] font-medium text-amber-950 hover:bg-amber-100 disabled:opacity-50"
                              >
                                Needs Validation
                              </button>
                              <button
                                type="button"
                                disabled={submittingReview}
                                onClick={() => void handleSubmitFindingReview(finding.finding_id, "rejected")}
                                className="rounded border border-red-300 bg-red-50 px-2.5 py-1 text-[11px] font-medium text-red-900 hover:bg-red-100 disabled:opacity-50"
                              >
                                Reject
                              </button>
                              <button
                                type="button"
                                disabled={submittingReview}
                                onClick={() =>
                                  void handleSubmitFindingReview(finding.finding_id, "superseded")
                                }
                                className="rounded border border-stone-300 bg-stone-100 px-2.5 py-1 text-[11px] font-medium text-stone-800 hover:bg-stone-200 disabled:opacity-50"
                              >
                                Supersede
                              </button>
                            </div>
                          </div>
                        )}
                      </article>
                    );
                  })}
                </div>
              )}

              {state.findingsPage.total_pages > 1 && (
                <div className="flex items-center justify-between rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 py-2 text-xs">
                  <span className="text-[var(--text-secondary)]">
                    Findings page{" "}
                    <strong className="text-[var(--text-primary)]">
                      {state.findingsPage.page}
                    </strong>{" "}
                    of{" "}
                    <strong className="text-[var(--text-primary)]">
                      {state.findingsPage.total_pages}
                    </strong>{" "}
                    ({state.findingsPage.total} matching)
                  </span>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={!state.findingsPage.has_prev}
                      onClick={() => setFindingsPageNum((p) => Math.max(1, p - 1))}
                      className="rounded border border-[var(--border-hairline)] px-2.5 py-1 font-medium disabled:opacity-40"
                    >
                      Previous
                    </button>
                    <button
                      type="button"
                      disabled={!state.findingsPage.has_next}
                      onClick={() => setFindingsPageNum((p) => p + 1)}
                      className="rounded border border-[var(--border-hairline)] px-2.5 py-1 font-medium disabled:opacity-40"
                    >
                      Next
                    </button>
                  </div>
                </div>
              )}
            </section>

            <section aria-label="Non-destructive duplicate candidate audit" className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="flex items-center gap-2 text-base font-semibold text-[var(--text-primary)]">
                    <GitCompare className="h-4 w-4 text-[var(--semantic-emerging)]" aria-hidden="true" />
                    Duplicate Candidate &amp; Conflict Audit (
                    {state.duplicates.finding_clusters.length +
                      state.duplicates.opportunity_clusters.length}{" "}
                    clusters)
                  </h2>
                  <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
                    Transparent cross-agent overlap detection across{" "}
                    <span className="font-mono">{state.duplicates.canonical_aliases_checked}</span>{" "}
                    canonical aliases. Source records are never silently merged or deleted (
                    <span className="font-mono font-semibold">
                      auto_merged_count = {state.duplicates.auto_merged_count}
                    </span>
                    ).
                  </p>
                </div>
              </div>

              {state.duplicates.finding_clusters.length === 0 &&
              state.duplicates.opportunity_clusters.length === 0 ? (
                <div className="rounded-xl border border-dashed border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5 text-xs text-[var(--text-secondary)]">
                  No overlapping finding or opportunity clusters detected in the current workspace.
                </div>
              ) : (
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  {[...state.duplicates.finding_clusters, ...state.duplicates.opportunity_clusters].map(
                    (cluster) => (
                      <article
                        key={cluster.cluster_id}
                        className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 text-xs"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-mono text-[11px] font-semibold text-[var(--text-primary)]">
                            {cluster.record_type.toUpperCase()} CLUSTER ·{" "}
                            {(cluster.similarity_score * 100).toFixed(0)}% match
                          </span>
                          <span className="rounded-full border border-amber-300 bg-amber-50 px-2.5 py-0.5 text-[11px] font-medium text-amber-950">
                            {CLUSTER_ACTION_LABEL[cluster.recommended_action]}
                          </span>
                        </div>
                        <p className="mt-1.5 text-[11px] text-[var(--text-muted)]">
                          Match reasons: {cluster.match_reasons.join(" · ")}
                        </p>
                        <ul className="mt-3 space-y-2">
                          {cluster.items.map((item) => (
                            <li
                              key={item.record_id}
                              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-3 py-2"
                            >
                              <div className="min-w-0">
                                <p className="truncate font-medium text-[var(--text-primary)]">
                                  {item.title}
                                </p>
                                <p className="font-mono text-[10px] text-[var(--text-muted)]">
                                  {item.record_id} · {item.agent_or_sector} · status: {item.status}
                                  {item.source_id ? ` · src: ${item.source_id}` : ""}
                                </p>
                              </div>
                              {item.record_type === "finding" ? (
                                <a
                                  href={`#finding-${item.record_id}`}
                                  onClick={() => {
                                    setActiveReviewFindingId(item.record_id);
                                    setReviewError(null);
                                  }}
                                  className="shrink-0 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2 py-0.5 text-[11px] font-medium text-[var(--text-primary)] hover:bg-[var(--bg-subtle)]"
                                >
                                  Review
                                </a>
                              ) : (
                                <Link
                                  href={`/opportunities/${encodeURIComponent(item.record_id)}`}
                                  className="shrink-0 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2 py-0.5 text-[11px] font-medium text-[var(--text-primary)] hover:bg-[var(--bg-subtle)]"
                                >
                                  Inspect
                                </Link>
                              )}
                            </li>
                          ))}
                        </ul>
                      </article>
                    )
                  )}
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

            <section aria-label="External source governance registry" className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="flex items-center gap-2 text-base font-semibold text-[var(--text-primary)]">
                    <Globe className="h-4 w-4 text-[var(--text-secondary)]" aria-hidden="true" />
                    External Source Governance Registry ({state.registry.length})
                  </h2>
                  <p className="text-xs text-[var(--text-secondary)]">
                    Explicit API vs. bulk download vs. document-parse access mechanisms, licensing,
                    rate limits, and recent PostgreSQL-persisted sync runs ({state.syncRuns.length} logged).
                  </p>
                </div>
              </div>

              {state.registry.length === 0 ? (
                <EmptyState
                  title="No external sources registered"
                  description="External data connectors will appear here once initialized."
                />
              ) : (
                <div className="overflow-x-auto rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-[var(--border-hairline)] bg-[var(--bg-subtle)] text-[var(--text-muted)]">
                        <th className="px-4 py-2.5 font-medium">Connector / Authority</th>
                        <th className="px-4 py-2.5 font-medium">Access Mechanism</th>
                        <th className="px-4 py-2.5 font-medium">License &amp; Restrictions</th>
                        <th className="px-4 py-2.5 font-medium">Key / Rate Limit</th>
                        <th className="px-4 py-2.5 font-medium">Last Sync</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border-hairline)]">
                      {state.registry.map((src) => (
                        <tr key={src.source_key}>
                          <td className="px-4 py-3">
                            <div className="font-medium text-[var(--text-primary)]">
                              {src.display_name}
                            </div>
                            <div className="text-[11px] text-[var(--text-muted)]">
                              {src.authority} · {src.domain} · {src.cadence}
                            </div>
                          </td>
                          <td className="px-4 py-3">
                            <span className="rounded border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-2 py-0.5 font-mono text-[10px]">
                              {src.access_mechanism}
                            </span>
                          </td>
                          <td className="px-4 py-3 max-w-xs">
                            <div className="font-medium text-[var(--text-primary)]">
                              {src.license_classification}
                            </div>
                            {src.access_restriction_note && (
                              <div className="text-[11px] text-[var(--text-muted)]">
                                {src.access_restriction_note}
                              </div>
                            )}
                          </td>
                          <td className="px-4 py-3 text-[11px]">
                            <div className="flex items-center gap-1.5">
                              <span
                                className={`rounded px-1.5 py-0.5 font-medium ${
                                  src.auth_env_var
                                    ? src.auth_configured
                                      ? "bg-emerald-50 text-emerald-900"
                                      : "bg-amber-50 text-amber-900"
                                    : "bg-slate-100 text-slate-700"
                                }`}
                              >
                                {src.auth_env_var
                                  ? src.auth_configured
                                    ? `${src.auth_env_var} active`
                                    : `${src.auth_env_var} missing`
                                  : "No API key required"}
                              </span>
                            </div>
                            <div className="mt-1 text-[var(--text-muted)]">
                              {src.rate_limit_spec ?? "No published quota"}
                            </div>
                          </td>
                          <td className="px-4 py-3">
                            <div className="flex items-center gap-2">
                              <FreshnessBadge freshness={src.freshness} />
                              <span className="font-mono text-[11px]">
                                {src.last_sync_status}
                              </span>
                            </div>
                            {src.last_sync_summary && (
                              <div className="mt-1 max-w-xs truncate text-[11px] text-[var(--text-muted)]">
                                {src.last_sync_summary}
                              </div>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {state.syncRuns.length > 0 && (
                <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-muted)]">
                    Recent External Sync Runs
                  </h3>
                  <div className="mt-2 divide-y divide-[var(--border-hairline)] text-xs">
                    {state.syncRuns.slice(0, 6).map((run) => (
                      <div
                        key={run.sync_run_id}
                        className="flex flex-wrap items-center justify-between gap-2 py-2"
                      >
                        <div>
                          <span className="font-mono font-medium text-[var(--text-primary)]">
                            {run.source_key}
                          </span>{" "}
                          <span className="rounded bg-[var(--bg-subtle)] px-1.5 py-0.5 font-mono text-[10px]">
                            {run.access_mechanism}
                          </span>{" "}
                          <span className="text-[var(--text-muted)]">{run.endpoint_or_file}</span>
                        </div>
                        <div className="flex items-center gap-3 font-mono text-[11px]">
                          <span>
                            {run.records_upserted}/{run.records_fetched} upserted
                          </span>
                          <span
                            className={`rounded px-1.5 py-0.5 ${
                              run.status === "completed" || run.status === "partial_warning"
                                ? "bg-emerald-50 text-emerald-900"
                                : "bg-amber-50 text-amber-900"
                            }`}
                          >
                            {run.status}
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </section>

            <section aria-label="Official policy and compliance registry" className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="flex items-center gap-2 text-base font-semibold text-[var(--text-primary)]">
                    <Scale className="h-4 w-4 text-[var(--text-secondary)]" aria-hidden="true" />
                    Official Policy &amp; Compliance Registry ({visiblePolicies.length})
                  </h2>
                  <p className="text-xs text-[var(--text-secondary)]">
                    CPCB EPR, MNRE ALMM, MHI PLI ACC, CBIC Customs Tariffs &amp; BIS QCOs. Parsed
                    notifications enter as needs_validation until verified by a human reviewer.
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-1.5 text-xs">
                  {(
                    ["all", "CPCB", "MNRE", "MHI", "CBIC", "BIS", "MINISTRY_OF_MINES"] as const
                  ).map((auth) => (
                    <button
                      key={auth}
                      type="button"
                      onClick={() => setAuthorityFilter(auth)}
                      className={`rounded-lg border px-2.5 py-1 font-medium ${
                        authorityFilter === auth
                          ? "border-slate-900 bg-slate-900 text-white"
                          : "border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-secondary)]"
                      }`}
                    >
                      {auth === "all" ? "All Authorities" : auth}
                    </button>
                  ))}
                </div>
              </div>

              {visiblePolicies.length === 0 ? (
                <EmptyState
                  title="No policy regulations match this authority"
                  description="Clear the authority filter or ingest a new official gazette notification."
                />
              ) : (
                <div className="space-y-3">
                  {visiblePolicies.map((reg) => {
                    const badgeClass =
                      reg.review_status === "validated"
                        ? "border-emerald-300 bg-emerald-50 text-emerald-900"
                        : reg.review_status === "rejected"
                          ? "border-red-300 bg-red-50 text-red-900"
                          : "border-amber-300 bg-amber-50 text-amber-900";
                    return (
                      <div
                        key={reg.regulation_id}
                        className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 text-xs"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="space-y-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="rounded bg-slate-900 px-2 py-0.5 font-mono text-[10px] font-semibold text-white">
                                {reg.authority}
                              </span>
                              <span className="rounded bg-[var(--bg-subtle)] px-2 py-0.5 font-mono text-[10px]">
                                {reg.instrument_type}
                              </span>
                              <span
                                className={`rounded border px-2 py-0.5 font-medium ${badgeClass}`}
                              >
                                {reg.review_status}
                              </span>
                              <span className="rounded border border-[var(--border-hairline)] px-2 py-0.5 font-mono text-[10px] text-[var(--text-muted)]">
                                {reg.access_mechanism}
                              </span>
                              {reg.is_illustrative && (
                                <span className="rounded border border-amber-300 bg-amber-50 px-2 py-0.5 text-[10px] font-medium text-amber-900">
                                  Baseline Reference
                                </span>
                              )}
                            </div>
                            <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                              {reg.title}
                            </h3>
                            <p className="text-[var(--text-secondary)]">{reg.summary}</p>
                          </div>
                          <div className="flex shrink-0 items-center gap-1.5">
                            <button
                              type="button"
                              disabled={submittingPolicyId === reg.regulation_id}
                              onClick={() => handlePolicyReview(reg.regulation_id, "validated")}
                              className="rounded-lg bg-emerald-700 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
                            >
                              {submittingPolicyId === reg.regulation_id ? "Saving…" : "Validate"}
                            </button>
                            <button
                              type="button"
                              disabled={submittingPolicyId === reg.regulation_id}
                              onClick={() =>
                                handlePolicyReview(reg.regulation_id, "needs_validation")
                              }
                              className="rounded-lg border border-amber-300 bg-amber-50 px-2.5 py-1 text-[11px] font-medium text-amber-900 hover:bg-amber-100 disabled:opacity-50"
                            >
                              Needs Validation
                            </button>
                          </div>
                        </div>

                        <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-[var(--border-hairline)] pt-2 text-[11px] text-[var(--text-muted)]">
                          <span>
                            <strong>Ref:</strong> {reg.notification_ref}
                          </span>
                          <span>
                            <strong>Effective:</strong> {reg.effective_date ?? "unknown"}
                          </span>
                          {reg.obligation_or_rate && (
                            <span>
                              <strong>Key Obligation/Rate:</strong> {reg.obligation_or_rate}
                            </span>
                          )}
                          {reg.hs_codes.length > 0 && (
                            <span className="font-mono">
                              <strong>HS Codes:</strong> {reg.hs_codes.join(", ")}
                            </span>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>

            <section aria-label="Agent 6 USGS critical minerals supply matrix" className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="flex items-center gap-2 text-base font-semibold text-[var(--text-primary)]">
                    <Database className="h-4 w-4 text-[var(--text-secondary)]" aria-hidden="true" />
                    Agent 6 · USGS Critical Minerals Supply Matrix ({state.mineralsMatrix.mineral_count})
                  </h2>
                  <p className="text-xs text-[var(--text-secondary)]">
                    USGS MCS 2025 global production vs. Appendix C reserves alongside Agent 1 CY2024
                    HS import exposure ({state.mineralsMatrix.total_findings} findings). Withheld W/XX
                    values stay NULL.
                  </p>
                </div>
                <button
                  type="button"
                  disabled={syncingUsgs}
                  onClick={() => void handleSyncUsgs()}
                  className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
                >
                  {syncingUsgs ? "Syncing USGS MCS…" : "Sync Live USGS MCS 2025"}
                </button>
              </div>

              {state.mineralsMatrix.items.length === 0 ? (
                <EmptyState
                  title="No USGS mineral findings ingested yet"
                  description="Click 'Sync Live USGS MCS 2025' to download and persist official ScienceBase CSV data."
                />
              ) : (
                <div className="overflow-x-auto rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)]">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-[var(--border-hairline)] bg-[var(--bg-subtle)] text-[var(--text-muted)]">
                        <th className="px-4 py-2.5 font-medium">Mineral &amp; USGS Series (TYPE)</th>
                        <th className="px-4 py-2.5 font-medium">World Prod 2023 / 2024 Est (t)</th>
                        <th className="px-4 py-2.5 font-medium">World Reserves 2024 (t)</th>
                        <th className="px-4 py-2.5 font-medium">Capacity 2023 / 2024 Est (t)</th>
                        <th className="px-4 py-2.5 font-medium">Top Producer (Same TYPE)</th>
                        <th className="px-4 py-2.5 font-medium">India Prod / Reserves</th>
                        <th className="px-4 py-2.5 font-medium">Withheld (W/XX)</th>
                        <th className="px-4 py-2.5 font-medium">India CY24 HS Imports</th>
                        <th className="px-4 py-2.5 font-medium">Review Queue</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border-hairline)]">
                      {state.mineralsMatrix.items.map((item) => (
                        <tr key={`${item.mineral_slug}-${item.series_type}`}>
                          <td className="px-4 py-3">
                            <div className="font-semibold text-[var(--text-primary)]">
                              {item.commodity_name}
                            </div>
                            <div className="text-[11px] text-[var(--text-secondary)]">
                              {item.series_type}
                            </div>
                            <div className="font-mono text-[10px] text-[var(--text-muted)]">
                              HS: {item.linked_hs_codes.join(", ") || "upstream_pending"}
                            </div>
                          </td>
                          <td className="px-4 py-3 font-mono text-[11px]">
                            <div>
                              2023:{" "}
                              {item.world_production_2023_t !== null
                                ? item.world_production_2023_t.toLocaleString("en-US")
                                : "unknown"}
                            </div>
                            <div className="text-[var(--text-muted)]">
                              2024e:{" "}
                              {item.world_production_2024_est_t !== null
                                ? item.world_production_2024_est_t.toLocaleString("en-US")
                                : "unknown"}
                            </div>
                          </td>
                          <td className="px-4 py-3 font-mono">
                            {item.world_reserves_2024_t !== null
                              ? item.world_reserves_2024_t.toLocaleString("en-US")
                              : "unknown"}
                          </td>
                          <td className="px-4 py-3 font-mono text-[11px]">
                            <div>
                              2023:{" "}
                              {item.world_capacity_2023_t !== null
                                ? item.world_capacity_2023_t.toLocaleString("en-US")
                                : "n/a"}
                            </div>
                            <div className="text-[var(--text-muted)]">
                              2024e:{" "}
                              {item.world_capacity_2024_est_t !== null
                                ? item.world_capacity_2024_est_t.toLocaleString("en-US")
                                : "n/a"}
                            </div>
                          </td>
                          <td className="px-4 py-3">
                            {item.top_producer_country ? (
                              <span>
                                <strong>{item.top_producer_country}</strong>
                                {item.top_producer_share_pct !== null
                                  ? ` (${item.top_producer_share_pct}%)`
                                  : ""}
                              </span>
                            ) : (
                              "unknown"
                            )}
                          </td>
                          <td className="px-4 py-3 font-mono text-[11px]">
                            {item.india_production_2023_t !== null
                              ? `${item.india_production_2023_t.toLocaleString("en-US")} t`
                              : "not reported"}{" "}
                            /{" "}
                            {item.india_reserves_2024_t !== null
                              ? `${item.india_reserves_2024_t.toLocaleString("en-US")} t`
                              : "not reported"}
                          </td>
                          <td className="px-4 py-3 font-mono">{item.withheld_or_na_count}</td>
                          <td className="px-4 py-3 font-mono">
                            {item.india_cy2024_import_usd_m !== null
                              ? `$${item.india_cy2024_import_usd_m.toLocaleString("en-US")}M`
                              : "n/a"}
                          </td>
                          <td className="px-4 py-3">
                            <span className="rounded border border-amber-300 bg-amber-50 px-2 py-0.5 text-[10px] font-medium text-amber-900">
                              {item.needs_validation_count}/{item.total_findings_count} needs_validation
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            {/* Agent 6.2A: IBM Indian Mineral Intelligence (IMYB & NMI) */}
            <section
              aria-label="Agent 6.2A IBM Indian Mineral Intelligence"
              className="space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="font-serif text-lg font-semibold">
                    Agent 6.2A · IBM Indian Mineral Intelligence (
                    {state.ibmStatus.total_ibm_findings})
                  </h2>
                  <p className="text-xs text-[var(--text-secondary)]">
                    Controlled IMYB &amp; NMI (UNFC) document ingestion — kept separate from USGS
                    CY series &amp; ore vs. contained-metal bases
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <select
                    aria-label="IBM source target"
                    value={ibmSourceKey}
                    onChange={(e) =>
                      setIbmSourceKey(
                        e.target.value as "src-reg-ibm-myb" | "src-reg-ibm-nmi"
                      )
                    }
                    className="rounded border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
                  >
                    <option value="src-reg-ibm-myb">IBM Indian Minerals Yearbook (IMYB)</option>
                    <option value="src-reg-ibm-nmi">IBM National Mineral Inventory (NMI)</option>
                  </select>
                  <label className="cursor-pointer rounded border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--surface-muted)]">
                    {importingIbm ? "Importing IBM File…" : "Import IBM CSV / PDF / XLSX"}
                    <input
                      type="file"
                      accept=".csv,.pdf,.xlsx"
                      disabled={importingIbm}
                      className="sr-only"
                      onChange={async (e) => {
                        const file = e.target.files?.[0];
                        e.target.value = "";
                        if (!file) return;
                        setImportingIbm(true);
                        setActionMsg(null);
                        try {
                          const lower = file.name.toLowerCase();
                          const baseReq = {
                            source_key: ibmSourceKey,
                            document_title: file.name,
                          };
                          let res;
                          if (lower.endsWith(".csv")) {
                            const text = await file.text();
                            res = await importIbmMinerals({ ...baseReq, csv_text: text });
                          } else {
                            const buf = await file.arrayBuffer();
                            const bytes = new Uint8Array(buf);
                            let bin = "";
                            for (let i = 0; i < bytes.length; i++) {
                              bin += String.fromCharCode(bytes[i]);
                            }
                            const b64 = btoa(bin);
                            res = lower.endsWith(".xlsx")
                              ? await importIbmMinerals({ ...baseReq, xlsx_base64: b64 })
                              : await importIbmMinerals({ ...baseReq, pdf_base64: b64 });
                          }
                          setActionMsg(
                            `IBM import (${res.extraction_status}): extracted=${res.rows_extracted}, rejected=${res.rows_rejected}, upserted=${res.findings_upserted}, manual_review=${res.manual_review_count}.`
                          );
                          await loadData();
                        } catch (err) {
                          setActionMsg(
                            err instanceof Error ? err.message : "IBM mineral import failed."
                          );
                        } finally {
                          setImportingIbm(false);
                        }
                      }}
                    />
                  </label>
                </div>
              </div>

              <div className="flex flex-wrap gap-2 text-[11px]">
                <span className="rounded border border-[var(--border)] bg-[var(--surface-muted)] px-2.5 py-1 text-[var(--text-secondary)]">
                  NCMM Policies:{" "}
                  <strong className="text-[var(--text-primary)]">
                    {state.ibmStatus.ncmm_policies_count}
                  </strong>
                </span>
                <span className="rounded border border-[var(--border)] bg-[var(--surface-muted)] px-2.5 py-1 text-[var(--text-secondary)]">
                  Auction Blocks (CL/ML):{" "}
                  <strong className="text-[var(--text-primary)]">
                    {state.ibmStatus.auction_blocks_count}
                  </strong>
                </span>
                <span className="rounded border border-[var(--border)] bg-[var(--surface-muted)] px-2.5 py-1 text-[var(--text-secondary)]">
                  KABIL Disclosures:{" "}
                  <strong className="text-[var(--text-primary)]">
                    {state.ibmStatus.kabil_disclosures_count}
                  </strong>
                </span>
                <span className="rounded border border-[var(--border)] bg-[var(--surface-muted)] px-2.5 py-1 text-[var(--text-secondary)]">
                  GSI/NGDR MERT:{" "}
                  <strong className="text-[var(--text-primary)]">
                    {state.ibmStatus.gsi_ngdr_reports_count}
                  </strong>
                </span>
              </div>

              <div className="grid gap-3 md:grid-cols-2">
                {state.ibmStatus.sources.map((src) => (
                  <div
                    key={src.source_key}
                    className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-3 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-[var(--text-primary)]">
                        {src.display_name}
                      </span>
                      <span className="rounded border border-sky-300 bg-sky-50 px-2 py-0.5 font-mono text-[10px] font-medium text-sky-900">
                        {src.source_status}
                      </span>
                    </div>
                    <div className="mt-1.5 flex flex-wrap gap-3 text-[11px] text-[var(--text-secondary)]">
                      <span>Sync: {src.last_sync_status}</span>
                      <span>Records: {src.imported_records_count}</span>
                      <span>
                        Queue: {src.needs_validation_count} needs_validation / {src.validated_count}{" "}
                        validated
                      </span>
                      <span>
                        Periods:{" "}
                        {src.reporting_periods.length > 0
                          ? src.reporting_periods.join(", ")
                          : "none yet"}
                      </span>
                    </div>
                    {src.extraction_warnings.length > 0 && (
                      <div className="mt-2 rounded border border-amber-200 bg-amber-50 px-2 py-1 text-[11px] text-amber-900">
                        {src.extraction_warnings[0]}
                      </div>
                    )}
                  </div>
                ))}
              </div>

              {state.ibmStatus.findings.length === 0 ? (
                <EmptyState
                  title="No IBM Indian mineral records imported yet"
                  description="Use 'Import IBM CSV / PDF / XLSX' to ingest official IBM IMYB or NMI tables with UNFC and basis safeguards."
                />
              ) : (
                <div className="overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--surface)]">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-[var(--border)] bg-[var(--surface-muted)] text-[var(--text-secondary)]">
                      <tr>
                        <th className="px-4 py-2.5 font-medium">Mineral &amp; Stage</th>
                        <th className="px-4 py-2.5 font-medium">Geography &amp; Period</th>
                        <th className="px-4 py-2.5 font-medium">Normalized Value &amp; Basis</th>
                        <th className="px-4 py-2.5 font-medium">Provenance (Page / Table / UNFC)</th>
                        <th className="px-4 py-2.5 font-medium">Validation</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border)]">
                      {state.ibmStatus.findings.map((f) => (
                        <tr key={f.finding_id} className="align-top">
                          <td className="px-4 py-2.5">
                            <div className="font-semibold text-[var(--text-primary)]">
                              {f.mineral_label}
                            </div>
                            <div className="font-mono text-[10px] text-[var(--text-muted)]">
                              {f.stage_category} ({f.claim_type})
                            </div>
                          </td>
                          <td className="px-4 py-2.5">
                            <div>{f.geography}</div>
                            <div className="font-mono text-[10px] text-[var(--text-muted)]">
                              {f.period}
                            </div>
                          </td>
                          <td className="px-4 py-2.5 font-mono text-[11px]">
                            {f.value_text ?? "unknown"} {f.unit ?? ""}
                          </td>
                          <td className="max-w-xs px-4 py-2.5 text-[11px] text-[var(--text-secondary)]">
                            {f.evidence_excerpt_or_location}
                          </td>
                          <td className="px-4 py-2.5">
                            <span
                              className={`rounded border px-2 py-0.5 text-[10px] font-medium ${
                                FINDING_STATUS_BADGE[f.status as FindingStatus] ??
                                "border-amber-300 bg-amber-50 text-amber-900"
                              }`}
                            >
                              {f.status}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {state.ibmStatus.india_vs_usgs_dossier.length > 0 && (
                <div className="space-y-2 pt-2">
                  <div>
                    <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                      India Domestic vs. Global USGS Supply Dossier (
                      {state.ibmStatus.india_vs_usgs_dossier.length})
                    </h3>
                    <p className="text-[11px] text-[var(--text-secondary)]">
                      Side-by-side comparison — USGS CY contained-metal figures and Indian
                      UNFC/FY/ore-basis counts are never summed or merged.
                    </p>
                  </div>
                  <div className="overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--surface)]">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-[var(--border)] bg-[var(--surface-muted)] text-[var(--text-secondary)]">
                        <tr>
                          <th className="px-4 py-2 font-medium">Strategic Mineral</th>
                          <th className="px-4 py-2 font-medium">USGS India Prod 2023 (CY, t)</th>
                          <th className="px-4 py-2 font-medium">USGS India Res 2024 (CY, t)</th>
                          <th className="px-4 py-2 font-medium">Indian Reserves (UNFC 111-122)</th>
                          <th className="px-4 py-2 font-medium">Indian Resources (G1-G4 / NGDR)</th>
                          <th className="px-4 py-2 font-medium">IBM Mine Prod (FY)</th>
                          <th className="px-4 py-2 font-medium">Auctions &amp; KABIL</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--border)]">
                        {state.ibmStatus.india_vs_usgs_dossier.map((d) => (
                          <tr key={d.mineral_slug}>
                            <td className="px-4 py-2 font-medium text-[var(--text-primary)]">
                              {d.mineral_label}
                              <span className="ml-1.5 font-mono text-[10px] text-[var(--text-muted)]">
                                ({d.usgs_series_count} USGS)
                              </span>
                            </td>
                            <td className="px-4 py-2 font-mono text-[11px]">
                              {d.usgs_india_prod_2023_t !== null
                                ? d.usgs_india_prod_2023_t.toLocaleString("en-US")
                                : "not reported"}
                            </td>
                            <td className="px-4 py-2 font-mono text-[11px]">
                              {d.usgs_india_reserves_2024_t !== null
                                ? d.usgs_india_reserves_2024_t.toLocaleString("en-US")
                                : "not reported"}
                            </td>
                            <td className="px-4 py-2 font-mono text-[11px]">
                              {d.indian_reserve_findings_count}
                            </td>
                            <td className="px-4 py-2 font-mono text-[11px]">
                              {d.indian_resource_findings_count}
                            </td>
                            <td className="px-4 py-2 font-mono text-[11px]">
                              {d.indian_production_findings_count}
                            </td>
                            <td className="px-4 py-2 font-mono text-[11px]">
                              {d.auction_and_kabil_count}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </section>
          </div>
        )}
      </div>
    </AppShell>
  );
}
