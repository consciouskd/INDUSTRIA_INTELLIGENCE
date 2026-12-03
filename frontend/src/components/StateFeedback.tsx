import { AlertTriangle, Clock, Inbox, RefreshCw } from "lucide-react";
import { API_BASE_URL } from "@/lib/api";

export function LoadingState({ message = "Loading intelligence records..." }: { message?: string }) {
  return (
    <div
      role="status"
      className="flex items-center gap-3 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-6 text-sm text-[var(--text-secondary)]"
    >
      <Clock className="h-4 w-4 animate-spin text-[var(--text-muted)]" aria-hidden="true" />
      <span>{message}</span>
    </div>
  );
}

export function ErrorState({
  title = "Unable to load intelligence API",
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-950"
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1.5">
          <p className="flex items-center gap-2 font-semibold">
            <AlertTriangle className="h-4 w-4 text-[var(--semantic-risk)]" aria-hidden="true" />
            {title}
          </p>
          <p className="text-red-900">
            Error: <code className="font-mono text-xs">{message}</code> (endpoint{" "}
            <code className="font-mono text-xs">{API_BASE_URL}</code>)
          </p>
          <p className="text-xs text-red-800">
            Start the FastAPI backend locally with{" "}
            <code className="font-mono">uv run uvicorn app.main:app --reload</code> inside{" "}
            <code className="font-mono">backend/</code>.
          </p>
        </div>
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex items-center gap-2 rounded-lg border border-red-300 bg-white px-3 py-1.5 text-xs font-medium text-red-900 hover:bg-red-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-red-900"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Retry
          </button>
        )}
      </div>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  onReset,
}: {
  title: string;
  description: string;
  onReset?: () => void;
}) {
  return (
    <div className="flex flex-col items-start gap-3 rounded-xl border border-dashed border-[var(--border-hairline)] bg-[var(--bg-surface)] p-8 text-sm">
      <div className="flex items-center gap-2 font-semibold text-[var(--text-primary)]">
        <Inbox className="h-4 w-4 text-[var(--text-muted)]" aria-hidden="true" />
        {title}
      </div>
      <p className="max-w-xl text-[var(--text-secondary)]">{description}</p>
      {onReset && (
        <button
          type="button"
          onClick={onReset}
          className="rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:bg-stone-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-stone-900"
        >
          Reset Filters
        </button>
      )}
    </div>
  );
}
