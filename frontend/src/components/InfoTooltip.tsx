"use client";

import { useId, useState } from "react";
import { Info } from "lucide-react";

export function InfoTooltip({
  label,
  explanation,
}: {
  label: string;
  explanation: string;
}) {
  const [open, setOpen] = useState(false);
  const tooltipId = useId();

  return (
    <span className="relative inline-flex items-center">
      <button
        type="button"
        aria-label={`Explain ${label}`}
        aria-describedby={open ? tooltipId : undefined}
        onClick={() => setOpen((prev) => !prev)}
        onMouseEnter={() => setOpen(true)}
        onMouseLeave={() => setOpen(false)}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        className="ml-1 inline-flex items-center justify-center rounded-full p-0.5 text-[var(--text-muted)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-stone-900"
      >
        <Info className="h-3.5 w-3.5" aria-hidden="true" />
      </button>
      {open && (
        <span
          id={tooltipId}
          role="tooltip"
          className="absolute bottom-full left-1/2 z-40 mb-2 w-64 -translate-x-1/2 rounded-lg border border-stone-700 bg-stone-900 p-2.5 text-left text-xs font-normal leading-relaxed text-stone-100 shadow-lg"
        >
          <span className="block font-semibold text-white">{label}</span>
          {explanation}
        </span>
      )}
    </span>
  );
}
