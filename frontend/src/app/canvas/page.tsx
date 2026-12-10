"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  FilePlus2,
  Pin,
  PinOff,
  Send,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { EmptyState, ErrorState, LoadingState } from "@/components/StateFeedback";
import {
  askResearchCanvas,
  createResearchNote,
  fetchFindingsPage,
  fetchPinnedEvidence,
  fetchResearchHistory,
  fetchResearchNotes,
  pinEvidenceFinding,
  promoteFindingToCandidate,
  unpinEvidenceFinding,
} from "@/lib/api";
import type {
  CitationRef,
  EvidenceFinding,
  PromoteCandidateResponse,
  ResearchAskResponse,
  ResearchNote,
} from "@/types/domain";

const SUGGESTED_PROMPTS = [
  "Compare LiFePO4 direct relithiation lithium recovery claims",
  "What is India's HS 8507 dependency on China and EPR policy?",
  "What is the CAPEX and IRR for hydrometallurgical black mass?",
  "What evidence exists for green hydrogen electrolysers in India?",
];

export default function ResearchCanvasPage() {
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [askError, setAskError] = useState<string | null>(null);
  const [responses, setResponses] = useState<ResearchAskResponse[]>([]);

  const [allFindings, setAllFindings] = useState<EvidenceFinding[]>([]);
  const [pinnedIds, setPinnedIds] = useState<string[]>([]);
  const [notes, setNotes] = useState<ResearchNote[]>([]);
  const [loadingWorkspace, setLoadingWorkspace] = useState(true);
  const [workspaceError, setWorkspaceError] = useState<string | null>(null);

  const [noteTitle, setNoteTitle] = useState("");
  const [noteBody, setNoteBody] = useState("");
  const [savingNote, setSavingNote] = useState(false);
  const [noteStatus, setNoteStatus] = useState<string | null>(null);

  const [promoteTarget, setPromoteTarget] = useState<CitationRef | null>(null);
  const [candTitle, setCandTitle] = useState("");
  const [candSector, setCandSector] = useState("Advanced Recycling & Critical Minerals");
  const [candRationale, setCandRationale] = useState("");
  const [promoting, setPromoting] = useState(false);
  const [promotedResult, setPromotedResult] = useState<PromoteCandidateResponse | null>(null);

  const loadWorkspace = useCallback(async () => {
    setLoadingWorkspace(true);
    setWorkspaceError(null);
    try {
      const [notesData, pinsData, historyData] = await Promise.all([
        fetchResearchNotes(),
        fetchPinnedEvidence(),
        fetchResearchHistory(),
      ]);
      const pinIdsList = pinsData.map((pin) => pin.finding_id);
      let hydratedFindings: EvidenceFinding[] = [];
      if (pinIdsList.length > 0) {
        const pageRes = await fetchFindingsPage({
          findingIds: pinIdsList,
          pageSize: Math.min(100, pinIdsList.length),
        });
        hydratedFindings = pageRes.items;
      }
      setAllFindings(hydratedFindings);
      setNotes(notesData);
      setPinnedIds(pinIdsList);
      setResponses(historyData);
    } catch (error) {
      setWorkspaceError(
        error instanceof Error ? error.message : "Unable to load Research Canvas workspace."
      );
    } finally {
      setLoadingWorkspace(false);
    }
  }, []);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  const pinnedFindings = useMemo(
    () => allFindings.filter((f) => pinnedIds.includes(f.finding_id)),
    [allFindings, pinnedIds]
  );

  const submitQuestion = async (rawQuestion: string) => {
    const trimmed = rawQuestion.trim();
    if (trimmed.length < 3) return;
    setAsking(true);
    setAskError(null);
    try {
      const res = await askResearchCanvas(trimmed);
      setResponses((prev) => [res, ...prev]);
      setQuestion("");
    } catch (error) {
      setAskError(error instanceof Error ? error.message : "Research query failed.");
    } finally {
      setAsking(false);
    }
  };

  const togglePin = async (findingId: string) => {
    const currentlyPinned = pinnedIds.includes(findingId);
    const nextIds = currentlyPinned
      ? pinnedIds.filter((id) => id !== findingId)
      : [...pinnedIds, findingId];
    setPinnedIds(nextIds);
    try {
      if (currentlyPinned) {
        await unpinEvidenceFinding(findingId);
      } else {
        await pinEvidenceFinding(findingId);
        if (!allFindings.some((f) => f.finding_id === findingId)) {
          const fetched = await fetchFindingsPage({ findingIds: [findingId], pageSize: 1 });
          if (fetched.items.length > 0) {
            setAllFindings((prev) => [...prev, ...fetched.items]);
          }
        }
      }
    } catch (error) {
      setPinnedIds(pinnedIds);
      setWorkspaceError(
        error instanceof Error ? error.message : "Unable to persist pinned finding."
      );
    }
  };

  const handleSaveNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (noteTitle.trim().length < 2 || noteBody.trim().length < 3) return;
    setSavingNote(true);
    setNoteStatus(null);
    try {
      const created = await createResearchNote({
        title: noteTitle.trim(),
        body: noteBody.trim(),
        pinned_finding_ids: pinnedIds,
      });
      setNotes((prev) => [created, ...prev]);
      setNoteTitle("");
      setNoteBody("");
      setNoteStatus("Research note saved with linked evidence IDs.");
    } catch (error) {
      setNoteStatus(error instanceof Error ? error.message : "Failed to save note.");
    } finally {
      setSavingNote(false);
    }
  };

  const openPromoteModal = (citation: CitationRef) => {
    setPromoteTarget(citation);
    setCandTitle(citation.title.replace(/^\[DEMO\]\s*/i, ""));
    setCandRationale(`Candidate generated from finding ${citation.finding_id}: ${citation.claim}`);
    setPromotedResult(null);
  };

  const handlePromoteSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!promoteTarget) return;
    setPromoting(true);
    try {
      const res = await promoteFindingToCandidate({
        finding_id: promoteTarget.finding_id,
        title: candTitle.trim(),
        sector: candSector.trim(),
        rationale: candRationale.trim(),
      });
      setPromotedResult(res);
      setPromoteTarget(null);
    } catch (error) {
      setAskError(error instanceof Error ? error.message : "Candidate promotion failed.");
    } finally {
      setPromoting(false);
    }
  };

  return (
    <AppShell>
      <div className="space-y-8">
        <header className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-hairline)] pb-5">
          <div className="max-w-3xl space-y-1.5">
            <p className="text-xs font-semibold uppercase tracking-widest text-[var(--text-muted)]">
              Research Canvas / Ask Industria
            </p>
            <h1 className="text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
              Evidence-grounded synthesis, pinning, and candidate promotion
            </h1>
            <p className="text-sm text-[var(--text-secondary)]">
              Answers strictly from stored platform records, cites provenance dates, preserves
              conflicting claims, and explicitly reports <code className="font-mono text-xs">insufficient_evidence</code> when coverage is missing.
            </p>
          </div>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-blue-200 bg-blue-50 px-3 py-1 text-xs font-medium text-blue-900">
            <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
            AI-Assisted · Deterministic Mock Provider
          </span>
        </header>

        {loadingWorkspace && <LoadingState message="Loading evidence index and research notes..." />}

        {workspaceError && (
          <ErrorState
            title="Research Canvas API unavailable"
            message={workspaceError}
            onRetry={() => void loadWorkspace()}
          />
        )}

        {!loadingWorkspace && !workspaceError && (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <div className="space-y-6 lg:col-span-7">
              <section
                aria-label="Ask Industria query box"
                className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5"
              >
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    void submitQuestion(question);
                  }}
                  className="space-y-3"
                >
                  <label htmlFor="canvas-question" className="block text-sm font-semibold">
                    Ask against the evidence database
                  </label>
                  <div className="flex flex-col gap-2 sm:flex-row">
                    <input
                      id="canvas-question"
                      type="text"
                      value={question}
                      onChange={(e) => setQuestion(e.target.value)}
                      placeholder="Ask about HS 8507 imports, LiFePO4 yields, CAPEX unknowns, or Solar PV..."
                      className="flex-1 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-3.5 py-2 text-sm text-[var(--text-primary)] focus-visible:outline-2 focus-visible:outline-stone-900"
                    />
                    <button
                      type="submit"
                      disabled={asking || question.trim().length < 3}
                      className="inline-flex items-center justify-center gap-2 rounded-lg bg-stone-900 px-4 py-2 text-sm font-medium text-white hover:bg-stone-800 disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-stone-900"
                    >
                      <Send className="h-4 w-4" aria-hidden="true" />
                      {asking ? "Querying..." : "Ask"}
                    </button>
                  </div>
                </form>

                <div className="mt-3 flex flex-wrap gap-1.5">
                  {SUGGESTED_PROMPTS.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => void submitQuestion(prompt)}
                      className="rounded-md border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-2.5 py-1 text-left text-xs text-[var(--text-secondary)] hover:bg-stone-200 hover:text-[var(--text-primary)]"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>

                {askError && (
                  <p role="alert" className="mt-3 text-xs text-[var(--semantic-risk)]">
                    {askError}
                  </p>
                )}
              </section>

              {promotedResult && (
                <div
                  role="status"
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-300 bg-emerald-50 p-4 text-xs text-emerald-950"
                >
                  <div>
                    <p className="font-semibold">
                      Candidate promoted: {promotedResult.candidate.title}
                    </p>
                    <p className="mt-0.5">
                      Locked as <code className="font-mono">insufficient_evidence</code> and queued
                      for human review ({promotedResult.audit_event.event_id}).
                    </p>
                  </div>
                  <Link
                    href={`/opportunities/${promotedResult.candidate.opportunity_id}`}
                    className="inline-flex items-center gap-1 font-semibold underline"
                  >
                    Open Candidate <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Link>
                </div>
              )}

              {promoteTarget && (
                <form
                  onSubmit={(e) => void handlePromoteSubmit(e)}
                  className="space-y-3 rounded-xl border-2 border-stone-900 bg-[var(--bg-surface)] p-5 text-xs"
                >
                  <div className="flex items-center justify-between">
                    <h2 className="text-sm font-semibold">
                      Promote Finding {promoteTarget.finding_id} to Opportunity Candidate
                    </h2>
                    <button
                      type="button"
                      onClick={() => setPromoteTarget(null)}
                      className="text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                    >
                      Cancel
                    </button>
                  </div>
                  <label className="block">
                    <span className="font-medium text-[var(--text-muted)]">Candidate Title</span>
                    <input
                      type="text"
                      required
                      value={candTitle}
                      onChange={(e) => setCandTitle(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-3 py-1.5 text-sm"
                    />
                  </label>
                  <label className="block">
                    <span className="font-medium text-[var(--text-muted)]">Sector</span>
                    <input
                      type="text"
                      required
                      value={candSector}
                      onChange={(e) => setCandSector(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-3 py-1.5 text-sm"
                    />
                  </label>
                  <label className="block">
                    <span className="font-medium text-[var(--text-muted)]">Rationale</span>
                    <textarea
                      required
                      rows={2}
                      value={candRationale}
                      onChange={(e) => setCandRationale(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-3 py-1.5 text-sm"
                    />
                  </label>
                  <button
                    type="submit"
                    disabled={promoting}
                    className="rounded-lg bg-stone-900 px-4 py-2 text-xs font-medium text-white hover:bg-stone-800"
                  >
                    {promoting ? "Promoting..." : "Create Human-Review Candidate"}
                  </button>
                </form>
              )}

              <section aria-label="Research answers" className="space-y-4">
                {responses.length === 0 ? (
                  <EmptyState
                    title="Ask a question or click a prompt above"
                    description="Every response links directly to underlying findings and flags insufficient evidence or conflicting claims."
                  />
                ) : (
                  responses.map((res, idx) => (
                    <article
                      key={`${res.question}-${idx}`}
                      className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5 space-y-3"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                          {res.question}
                        </h2>
                        {res.evidence_status === "insufficient_evidence" ? (
                          <span className="inline-flex items-center gap-1 rounded-full border border-red-300 bg-red-50 px-2.5 py-0.5 text-xs font-medium text-red-900">
                            <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                            insufficient_evidence
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-300 bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-900">
                            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                            Evidence-Grounded ({res.citations.length} citations)
                          </span>
                        )}
                      </div>

                      <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
                        {res.answer}
                      </p>

                      {res.conflicting_claims_detected && (
                        <div className="flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 p-2.5 text-xs text-amber-950">
                          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                          <span>
                            Conflicting claims detected across linked sources; inspect pinned
                            comparison on the right before drawing conclusions.
                          </span>
                        </div>
                      )}

                      {res.citations.length > 0 && (
                        <div className="space-y-2 border-t border-[var(--border-hairline)] pt-3">
                          <p className="text-xs font-semibold text-[var(--text-muted)]">
                            Linked Citations
                          </p>
                          {res.citations.map((cit) => {
                            const isPinned = pinnedIds.includes(cit.finding_id);
                            return (
                              <div
                                key={cit.finding_id}
                                className="flex flex-wrap items-start justify-between gap-2 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-3 text-xs"
                              >
                                <div className="space-y-1">
                                  <div className="flex flex-wrap items-center gap-1.5">
                                    <span className="font-mono text-[11px] font-semibold">
                                      {cit.finding_id}
                                    </span>
                                    <span className="rounded bg-stone-200 px-1.5 py-0.5 font-mono text-[10px]">
                                      {cit.claim_type}
                                    </span>
                                    {cit.has_conflict && (
                                      <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-900">
                                        conflict
                                      </span>
                                    )}
                                  </div>
                                  <p className="font-medium text-[var(--text-primary)]">
                                    {cit.title}
                                  </p>
                                  <p className="text-[11px] text-[var(--text-muted)]">
                                    {cit.publisher} · Pub {cit.publication_date ?? "unknown"}
                                    {cit.opportunity_id && (
                                      <>
                                        {" · "}
                                        <Link
                                          href={`/opportunities/${cit.opportunity_id}`}
                                          className="underline hover:text-[var(--text-primary)]"
                                        >
                                          View Opportunity
                                        </Link>
                                      </>
                                    )}
                                  </p>
                                </div>
                                <div className="flex items-center gap-1.5">
                                  <button
                                    type="button"
                                    onClick={() => togglePin(cit.finding_id)}
                                    className="inline-flex items-center gap-1 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2 py-1 text-[11px] font-medium hover:bg-[var(--bg-subtle)]"
                                  >
                                    {isPinned ? (
                                      <>
                                        <PinOff className="h-3 w-3" aria-hidden="true" /> Unpin
                                      </>
                                    ) : (
                                      <>
                                        <Pin className="h-3 w-3" aria-hidden="true" /> Pin
                                      </>
                                    )}
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => openPromoteModal(cit)}
                                    className="inline-flex items-center gap-1 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2 py-1 text-[11px] font-medium hover:bg-[var(--bg-subtle)]"
                                  >
                                    <FilePlus2 className="h-3 w-3" aria-hidden="true" /> Promote
                                  </button>
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </article>
                  ))
                )}
              </section>
            </div>

            <aside className="space-y-6 lg:col-span-5">
              <section
                aria-label="Pinned evidence comparison"
                className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5"
              >
                <div className="flex items-center justify-between border-b border-[var(--border-hairline)] pb-3">
                  <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                    Pinned Evidence &amp; Claim Comparison ({pinnedFindings.length})
                  </h2>
                  {pinnedFindings.length > 0 && (
                    <button
                      type="button"
                      onClick={() => setPinnedIds([])}
                      className="text-xs text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                    >
                      Clear pins
                    </button>
                  )}
                </div>

                {pinnedFindings.length === 0 ? (
                  <p className="mt-3 text-xs leading-relaxed text-[var(--text-secondary)]">
                    Pin findings from any answer to compare claims, confidence scores, and source
                    limitations side-by-side or attach them to a research note.
                  </p>
                ) : (
                  <div className="mt-3 space-y-3">
                    {pinnedFindings.map((item) => (
                      <div
                        key={item.finding_id}
                        className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-3 text-xs"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-mono font-semibold">{item.finding_id}</span>
                          <button
                            type="button"
                            onClick={() => togglePin(item.finding_id)}
                            className="text-[11px] text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                          >
                            Remove
                          </button>
                        </div>
                        <p className="mt-1 font-medium text-[var(--text-primary)]">{item.claim}</p>
                        <p className="mt-1 font-mono text-[11px] text-[var(--text-muted)]">
                          Value: {item.value ?? "unknown"} {item.unit ?? ""} · Confidence:{" "}
                          {(item.confidence_score * 100).toFixed(0)}%
                        </p>
                        <p className="mt-1 text-[11px] text-[var(--text-secondary)]">
                          Limitations: {item.limitations}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </section>

              <section
                aria-label="Research notes"
                className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5 space-y-4"
              >
                <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                  Research Notes ({notes.length})
                </h2>

                <form onSubmit={(e) => void handleSaveNote(e)} className="space-y-2.5 text-xs">
                  <input
                    type="text"
                    required
                    value={noteTitle}
                    onChange={(e) => setNoteTitle(e.target.value)}
                    placeholder="Note title (e.g., Direct LFP pilot discrepancy)"
                    className="w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-3 py-1.5 text-sm"
                  />
                  <textarea
                    required
                    rows={3}
                    value={noteBody}
                    onChange={(e) => setNoteBody(e.target.value)}
                    placeholder="Synthesize evidence gaps, open questions, or next validation checks..."
                    className="w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-3 py-1.5 text-sm"
                  />
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] text-[var(--text-muted)]">
                      Attaches {pinnedIds.length} pinned finding(s)
                    </span>
                    <button
                      type="submit"
                      disabled={savingNote}
                      className="rounded-lg bg-stone-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-stone-800 disabled:opacity-50"
                    >
                      {savingNote ? "Saving..." : "Save Note"}
                    </button>
                  </div>
                  {noteStatus && <p className="text-[11px] text-emerald-800">{noteStatus}</p>}
                </form>

                {notes.length > 0 && (
                  <ul className="space-y-2.5 border-t border-[var(--border-hairline)] pt-3">
                    {notes.map((note) => (
                      <li
                        key={note.note_id}
                        className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] p-3 text-xs"
                      >
                        <p className="font-semibold text-[var(--text-primary)]">{note.title}</p>
                        <p className="mt-1 text-[var(--text-secondary)]">{note.body}</p>
                        {note.pinned_finding_ids.length > 0 && (
                          <p className="mt-1.5 font-mono text-[10px] text-[var(--text-muted)]">
                            Refs: {note.pinned_finding_ids.join(", ")}
                          </p>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </aside>
          </div>
        )}
      </div>
    </AppShell>
  );
}
