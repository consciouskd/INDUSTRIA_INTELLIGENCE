import { Compass, Factory, GitBranch, Layers, LineChart, ShieldAlert } from "lucide-react";
import { SystemHealthPanel } from "@/components/SystemHealthPanel";

const PLANNED_SURFACES = [
  {
    name: "Industrial Command Centre",
    phase: "Phase 1",
    summary: "Newly validated discoveries, import exposure shifts, and review queue.",
    icon: Compass,
  },
  {
    name: "Import Flow Explorer",
    phase: "Phase 2",
    summary: "Interactive HS-code Sankey flows from origin country to Indian buyer sector.",
    icon: Layers,
  },
  {
    name: "Material Journey Studio",
    phase: "Phase 4",
    summary: "Waste feedstock to recovered product route comparisons with TRL separation.",
    icon: GitBranch,
  },
  {
    name: "Opportunity Explorer",
    phase: "Phase 1–3",
    summary: "9-dimension evidence-gated ranking with confidence separated from upside.",
    icon: Factory,
  },
  {
    name: "Feasibility Lab",
    phase: "Phase 4",
    summary: "Deterministic Indian CAPEX, OPEX, unit economics, and sensitivity scenarios.",
    icon: LineChart,
  },
  {
    name: "Agent Observatory",
    phase: "Phase 1–5",
    summary: "Run trails, source freshness SLAs, contradictions, and human review gates.",
    icon: ShieldAlert,
  },
];

export default function HomePage() {
  return (
    <div className="min-h-screen">
      <header className="border-b border-[var(--border-hairline)] bg-[var(--bg-surface)]">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-widest text-[var(--text-muted)]">
              India 2035 Industrial Intelligence
            </p>
            <h1 className="text-xl font-semibold tracking-tight text-[var(--text-primary)]">
              INDUSTRIA INTELLIGENCE
            </h1>
          </div>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-300 bg-amber-50 px-3 py-1 text-xs font-medium text-amber-900">
            Phase 0 Foundation — Illustrative Shell
          </span>
        </div>
      </header>

      <main className="mx-auto flex max-w-6xl flex-col gap-8 px-6 py-8">
        <section className="max-w-3xl space-y-3">
          <h2 className="text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
            Evidence-first industrial exploration for India
          </h2>
          <p className="text-base leading-relaxed text-[var(--text-secondary)]">
            Connecting HS-coded import exposure, advanced recycling pathways, global technology
            readiness, Indian policy levers, and deterministic unit economics—without fabricated
            numbers or AI vendor lock-in.
          </p>
        </section>

        <SystemHealthPanel />

        <section aria-label="Planned platform experiences" className="space-y-4">
          <div className="flex items-baseline justify-between">
            <h2 className="text-base font-semibold text-[var(--text-primary)]">
              Core Interactive Modules (Roadmap)
            </h2>
            <span className="text-xs text-[var(--text-muted)]">
              Primary Phase 1–2 anchor: Li-ion / LFP recycling &amp; cathode precursor substitution
            </span>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {PLANNED_SURFACES.map((surface) => {
              const Icon = surface.icon;
              return (
                <article
                  key={surface.name}
                  className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <Icon className="h-5 w-5 text-[var(--text-secondary)]" aria-hidden="true" />
                    <span className="rounded bg-[var(--bg-subtle)] px-2 py-0.5 text-xs font-medium text-[var(--text-secondary)]">
                      {surface.phase}
                    </span>
                  </div>
                  <h3 className="mt-3 text-sm font-semibold text-[var(--text-primary)]">
                    {surface.name}
                  </h3>
                  <p className="mt-1 text-sm leading-relaxed text-[var(--text-secondary)]">
                    {surface.summary}
                  </p>
                </article>
              );
            })}
          </div>
        </section>
      </main>
    </div>
  );
}
