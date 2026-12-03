import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  FlaskConical,
  HelpCircle,
  ShieldAlert,
} from "lucide-react";
import type { FreshnessState, ScaleTier } from "@/types/domain";

export function ScoreStatusBadge({
  status,
  score,
}: {
  status: "scored" | "insufficient_evidence";
  score: number | null;
}) {
  if (status === "insufficient_evidence" || score === null) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-red-300 bg-red-50 px-2.5 py-0.5 text-xs font-medium text-red-900">
        <ShieldAlert className="h-3.5 w-3.5 text-[var(--semantic-risk)]" aria-hidden="true" />
        Insufficient Evidence (Gated)
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-300 bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-900">
      <CheckCircle2 className="h-3.5 w-3.5 text-[var(--semantic-validated)]" aria-hidden="true" />
      Score {score.toFixed(1)} / 100
    </span>
  );
}

export function FreshnessBadge({ freshness }: { freshness: FreshnessState }) {
  if (freshness === "stale_data") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-amber-300 bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-900">
        <AlertTriangle className="h-3 w-3 text-[var(--semantic-import-exposure)]" aria-hidden="true" />
        stale_data
      </span>
    );
  }
  if (freshness === "unknown") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-stone-300 bg-stone-100 px-2.5 py-0.5 text-xs font-medium text-stone-700">
        <HelpCircle className="h-3 w-3" aria-hidden="true" />
        unknown freshness
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-slate-300 bg-slate-50 px-2.5 py-0.5 text-xs font-medium text-slate-700">
      <Clock className="h-3 w-3 text-[var(--semantic-freshness)]" aria-hidden="true" />
      within SLA
    </span>
  );
}

export function TrlBadge({ scale }: { scale: ScaleTier }) {
  const isLab = scale === "laboratory";
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${
        isLab
          ? "border-blue-300 bg-blue-50 text-blue-900"
          : "border-[var(--border-hairline)] bg-[var(--bg-subtle)] text-[var(--text-secondary)]"
      }`}
    >
      <FlaskConical className="h-3 w-3" aria-hidden="true" />
      TRL: {scale}
    </span>
  );
}
