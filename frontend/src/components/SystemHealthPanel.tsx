"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Clock, RefreshCw, ShieldCheck } from "lucide-react";
import type { SystemStatusResponse } from "@/types/system";

type LoadState =
  | { kind: "loading" }
  | { kind: "ready"; data: SystemStatusResponse }
  | { kind: "error"; message: string };

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ?? "http://localhost:8000";

export function SystemHealthPanel() {
  const [state, setState] = useState<LoadState>({ kind: "loading" });

  const fetchStatus = useCallback(async () => {
    setState({ kind: "loading" });
    try {
      const response = await fetch(`${API_BASE_URL}/api/v1/system/status`, {
        cache: "no-store",
      });
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }
      const data: SystemStatusResponse = await response.json();
      setState({ kind: "ready", data });
    } catch (error) {
      const message =
        error instanceof Error ? error.message : "Unable to reach backend status endpoint.";
      setState({ kind: "error", message });
    }
  }, []);

  useEffect(() => {
    void fetchStatus();
  }, [fetchStatus]);

  return (
    <section
      aria-label="Backend system status"
      className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-hairline)] pb-4">
        <div>
          <h2 className="text-base font-semibold text-[var(--text-primary)]">
            Modular Monolith Runtime Check
          </h2>
          <p className="text-sm text-[var(--text-secondary)]">
            Live probe to <code className="font-mono text-xs">{API_BASE_URL}/api/v1/system/status</code>
          </p>
        </div>
        <button
          type="button"
          onClick={() => void fetchStatus()}
          className="inline-flex items-center gap-2 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-3 py-1.5 text-sm font-medium text-[var(--text-primary)] hover:bg-stone-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-stone-900"
        >
          <RefreshCw className="h-4 w-4" aria-hidden="true" />
          Refresh Check
        </button>
      </div>

      <div className="mt-4">
        {state.kind === "loading" && (
          <div className="flex items-center gap-2 text-sm text-[var(--text-secondary)]" role="status">
            <Clock className="h-4 w-4 animate-spin" aria-hidden="true" />
            Checking backend API readiness...
          </div>
        )}

        {state.kind === "error" && (
          <div
            role="alert"
            className="flex flex-col gap-2 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-900"
          >
            <div className="flex items-center gap-2 font-medium">
              <AlertTriangle className="h-4 w-4 text-[var(--semantic-risk)]" aria-hidden="true" />
              Backend unreachable ({state.message})
            </div>
            <p className="text-red-800">
              Start FastAPI locally with <code className="font-mono text-xs">uv run uvicorn app.main:app --reload</code> inside <code className="font-mono text-xs">backend/</code> to verify live API connectivity.
            </p>
          </div>
        )}

        {state.kind === "ready" && (
          <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-lg bg-[var(--bg-subtle)] p-3">
              <dt className="text-xs font-medium uppercase tracking-wide text-[var(--text-muted)]">
                API Health
              </dt>
              <dd className="mt-1 flex items-center gap-1.5 text-sm font-semibold text-[var(--semantic-validated)]">
                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                Online (Spec v{state.data.spec_version})
              </dd>
            </div>
            <div className="rounded-lg bg-[var(--bg-subtle)] p-3">
              <dt className="text-xs font-medium uppercase tracking-wide text-[var(--text-muted)]">
                Data Provenance Mode
              </dt>
              <dd className="mt-1 flex items-center gap-1.5 text-sm font-semibold text-[var(--semantic-import-exposure)]">
                <AlertTriangle className="h-4 w-4" aria-hidden="true" />
                {state.data.data_mode === "illustrative_fixture"
                  ? "Illustrative Phase 0 Mode"
                  : "Live Database"}
              </dd>
            </div>
            <div className="rounded-lg bg-[var(--bg-subtle)] p-3">
              <dt className="text-xs font-medium uppercase tracking-wide text-[var(--text-muted)]">
                AI Model Provider
              </dt>
              <dd className="mt-1 flex items-center gap-1.5 text-sm font-semibold text-[var(--semantic-emerging)]">
                <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                {state.data.ai_provider.provider} (paid key:{" "}
                {state.data.ai_provider.paid_api_required ? "required" : "not required"})
              </dd>
            </div>
            <div className="rounded-lg bg-[var(--bg-subtle)] p-3">
              <dt className="text-xs font-medium uppercase tracking-wide text-[var(--text-muted)]">
                Checked At (UTC)
              </dt>
              <dd className="mt-1 font-mono text-xs text-[var(--text-secondary)]">
                {state.data.timestamp_utc}
              </dd>
            </div>
          </dl>
        )}
      </div>
    </section>
  );
}
