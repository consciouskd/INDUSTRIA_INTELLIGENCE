"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  Calculator,
  Compass,
  GitBranch,
  Globe2,
  Layers,
  MessageSquareText,
  ShieldAlert,
} from "lucide-react";

const NAV_ITEMS = [
  { href: "/", label: "Command Centre", icon: Compass },
  { href: "/imports", label: "Import Flows", icon: Globe2 },
  { href: "/journey", label: "Material Journey", icon: GitBranch },
  { href: "/opportunities", label: "Opportunity Explorer", icon: Layers },
  { href: "/feasibility", label: "Feasibility Lab", icon: Calculator },
  { href: "/observatory", label: "Agent Observatory", icon: Activity },
  { href: "/canvas", label: "Research Canvas", icon: MessageSquareText },
];

export function AppShell({
  children,
  isIllustrative = true,
}: {
  children: React.ReactNode;
  isIllustrative?: boolean;
}) {
  const pathname = usePathname();

  return (
    <div className="min-h-screen bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      <header className="sticky top-0 z-30 border-b border-[var(--border-hairline)] bg-[var(--bg-surface)]/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-6 py-3.5">
          <div className="flex items-center gap-6">
            <Link
              href="/"
              className="group focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-stone-900"
            >
              <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--text-muted)]">
                India 2035 Ecosystem
              </p>
              <span className="text-lg font-semibold tracking-tight text-[var(--text-primary)] group-hover:text-stone-700">
                INDUSTRIA INTELLIGENCE
              </span>
            </Link>

            <nav aria-label="Primary navigation" className="flex flex-wrap items-center gap-1">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                const isActive =
                  item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    aria-current={isActive ? "page" : undefined}
                    className={`inline-flex items-center gap-2 rounded-lg px-3 py-1.5 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-stone-900 ${
                      isActive
                        ? "bg-stone-900 text-white"
                        : "text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    <Icon className="h-4 w-4" aria-hidden="true" />
                    {item.label}
                  </Link>
                );
              })}
            </nav>
          </div>

          <div className="flex items-center gap-2">
            {isIllustrative && (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-300 bg-amber-50 px-3 py-1 text-xs font-medium text-amber-900">
                <ShieldAlert className="h-3.5 w-3.5 text-[var(--semantic-import-exposure)]" aria-hidden="true" />
                Phase 1 Illustrative Fixtures
              </span>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-6 py-8">{children}</main>
    </div>
  );
}
