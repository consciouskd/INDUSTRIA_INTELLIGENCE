"use client";

import { useEffect, useRef } from "react";
import * as echarts from "echarts";
import { Download } from "lucide-react";
import type { ProcessRoute } from "@/types/domain";

interface ProcessRouteCompareChartProps {
  routes: ProcessRoute[];
  selectedRouteId: string | null;
  onSelectRoute: (routeId: string) => void;
}

function extractRouteMetrics(route: ProcessRoute): {
  yieldPct: number;
  purityPct: number;
} {
  const yields = route.stages
    .map((s) => s.recovery_yield_pct)
    .filter((v): v is number => v !== null && v !== undefined);
  const purities = route.stages
    .map((s) => s.purity_pct)
    .filter((v): v is number => v !== null && v !== undefined);

  const yieldPct =
    yields.length > 0 ? yields[yields.length - 1] : 0;
  const purityPct =
    purities.length > 0 ? purities[purities.length - 1] : 0;
  return { yieldPct, purityPct };
}

export function ProcessRouteCompareChart({
  routes,
  selectedRouteId,
  onSelectRoute,
}: ProcessRouteCompareChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);
  const onSelectRef = useRef(onSelectRoute);

  useEffect(() => {
    onSelectRef.current = onSelectRoute;
  }, [onSelectRoute]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const chart = echarts.init(el);
    chartRef.current = chart;

    const handleClick = (params: unknown) => {
      const p = params as { dataIndex?: number };
      if (typeof p.dataIndex === "number" && routes[p.dataIndex]) {
        onSelectRef.current(routes[p.dataIndex].route_id);
      }
    };
    chart.on("click", handleClick);

    const observer = new ResizeObserver(() => {
      if (!chart.isDisposed()) chart.resize();
    });
    observer.observe(el);

    return () => {
      observer.disconnect();
      if (!chart.isDisposed()) {
        chart.off("click", handleClick);
        chart.clear();
        chart.dispose();
      }
      chartRef.current = null;
    };
  }, [routes]);

  useEffect(() => {
    const chart = chartRef.current;
    if (!chart || chart.isDisposed()) return;

    const reducedMotion =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const labels = routes.map(
      (r) =>
        `${r.route_id === "route-li-hydromet-commercial" ? "Hydromet" : r.route_id === "route-lfp-direct-pilot" ? "Direct LFP" : "Pyromet + Slag"} (${r.trl_scale.toUpperCase()} TRL ${r.trl_level ?? "?"})`
    );
    const metrics = routes.map(extractRouteMetrics);

    const option: echarts.EChartsOption = {
      animation: !reducedMotion,
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        backgroundColor: "#17191c",
        borderColor: "#334155",
        textStyle: { color: "#f8fafc", fontSize: 12 },
        formatter: (params: unknown) => {
          const list = Array.isArray(params) ? params : [params];
          const first = list[0] as { dataIndex?: number } | undefined;
          const idx = first?.dataIndex ?? 0;
          const route = routes[idx];
          if (!route) return "";
          const m = metrics[idx];
          return [
            `<strong>${route.route_name}</strong>`,
            `Scale: ${route.trl_scale.toUpperCase()} (TRL ${route.trl_level ?? "unknown"})`,
            `Terminal Stage Recovery: ${m.yieldPct > 0 ? `${m.yieldPct}%` : "unreported"}`,
            `Product Purity: ${m.purityPct > 0 ? `${m.purityPct}%` : "unreported (slag/alloy)"}`,
            `<span style="color:#fbbf24">Feedstock: ${route.feedstock_basis}</span>`,
          ].join("<br/>");
        },
      },
      legend: {
        bottom: 0,
        textStyle: { fontSize: 11, color: "#4e5560" },
      },
      grid: { top: 20, left: 46, right: 20, bottom: 48 },
      xAxis: {
        type: "category",
        data: labels,
        axisLabel: { interval: 0, fontSize: 11, color: "#17191c" },
      },
      yAxis: {
        type: "value",
        max: 100,
        axisLabel: { formatter: "{value}%", fontSize: 11, color: "#4e5560" },
        splitLine: { lineStyle: { color: "#e2dfd7", type: "dashed" } },
      },
      series: [
        {
          name: "Terminal Stage Li Recovery (%)",
          type: "bar",
          barMaxWidth: 36,
          data: metrics.map((m, idx) => ({
            value: m.yieldPct,
            itemStyle: {
              color:
                routes[idx]?.trl_scale === "pilot" || routes[idx]?.trl_scale === "laboratory"
                  ? "#b45309"
                  : "#0f766e",
              borderColor: routes[idx]?.route_id === selectedRouteId ? "#17191c" : "transparent",
              borderWidth: routes[idx]?.route_id === selectedRouteId ? 2 : 0,
              borderRadius: [6, 6, 0, 0],
            },
          })),
        },
        {
          name: "Reported Product Purity (%)",
          type: "bar",
          barMaxWidth: 36,
          data: metrics.map((m) => ({
            value: m.purityPct,
            itemStyle: { color: "#1d4ed8", borderRadius: [6, 6, 0, 0] },
          })),
        },
      ],
    };

    chart.setOption(option, true);
  }, [routes, selectedRouteId]);

  const handleExport = () => {
    const chart = chartRef.current;
    if (!chart || chart.isDisposed()) return;
    const url = chart.getDataURL({ type: "png", pixelRatio: 2, backgroundColor: "#ffffff" });
    const link = document.createElement("a");
    link.href = url;
    link.download = "industria-recycling-route-comparison.png";
    link.click();
  };

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <p className="text-xs text-[var(--text-secondary)]">
          Click any bar group to inspect stage mass balance, reagents &amp; boundary caveats.
        </p>
        <button
          type="button"
          onClick={handleExport}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-1 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)]"
        >
          <Download className="h-3.5 w-3.5" aria-hidden="true" />
          Export PNG
        </button>
      </div>
      <div
        ref={containerRef}
        className="h-[290px] w-full"
        aria-label="Competing recycling routes recovery yield vs purity chart"
      />
    </div>
  );
}
