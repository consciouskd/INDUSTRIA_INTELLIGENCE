"use client";

import { useEffect, useMemo, useRef } from "react";
import * as echarts from "echarts";
import { Download } from "lucide-react";
import type { TornadoBar, YearlyCashFlowRow } from "@/types/domain";

function EChartsPanel({
  title,
  subtitle,
  ariaLabel,
  exportFileName,
  option,
  heightClass = "h-80",
}: {
  title: string;
  subtitle: string;
  ariaLabel: string;
  exportFileName: string;
  option: echarts.EChartsOption;
  heightClass?: string;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const chart = echarts.init(el);
    chartRef.current = chart;

    const observer = new ResizeObserver(() => {
      if (!chart.isDisposed()) chart.resize();
    });
    observer.observe(el);

    return () => {
      observer.disconnect();
      if (!chart.isDisposed()) {
        chart.clear();
        chart.dispose();
      }
      chartRef.current = null;
    };
  }, []);

  useEffect(() => {
    const chart = chartRef.current;
    if (!chart || chart.isDisposed()) return;
    chart.setOption(option, { notMerge: true });
  }, [option]);

  const handleExportPng = () => {
    const chart = chartRef.current;
    if (!chart || chart.isDisposed()) return;
    const url = chart.getDataURL({
      type: "png",
      pixelRatio: 2,
      backgroundColor: "#ffffff",
    });
    const link = document.createElement("a");
    link.href = url;
    link.download = exportFileName;
    link.click();
  };

  return (
    <div className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-5">
      <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-[var(--text-primary)]">{title}</h3>
          <p className="text-xs text-[var(--text-muted)]">{subtitle}</p>
        </div>
        <button
          type="button"
          onClick={handleExportPng}
          className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-subtle)]"
        >
          <Download className="h-3.5 w-3.5" aria-hidden="true" />
          Export PNG
        </button>
      </div>
      <div ref={containerRef} role="img" aria-label={ariaLabel} className={`w-full ${heightClass}`} />
    </div>
  );
}

export function CashFlowBreakEvenChart({
  schedule,
  currencyBasis,
}: {
  schedule: YearlyCashFlowRow[];
  currencyBasis: string;
}) {
  const option = useMemo<echarts.EChartsOption>(() => {
    const reducedMotion =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const years = schedule.map((r) => `Yr ${r.year}`);

    return {
      animation: !reducedMotion,
      tooltip: {
        trigger: "axis",
        backgroundColor: "#17191c",
        borderColor: "#334155",
        textStyle: { color: "#f8fafc", fontSize: 12 },
        valueFormatter: (value) =>
          typeof value === "number" ? `₹${value.toFixed(2)} Cr` : String(value),
      },
      legend: {
        top: 0,
        textStyle: { fontSize: 11, color: "#475569" },
      },
      grid: { left: 56, right: 24, top: 40, bottom: 32 },
      xAxis: {
        type: "category",
        data: years,
        axisLabel: { color: "#475569", fontSize: 11 },
      },
      yAxis: {
        type: "value",
        name: "INR Crore",
        nameTextStyle: { color: "#64748b", fontSize: 11 },
        axisLabel: { color: "#475569", fontSize: 11, formatter: "₹{value}" },
        splitLine: { lineStyle: { color: "#e2e8f0" } },
      },
      series: [
        {
          name: "Annual FCFF",
          type: "bar",
          data: schedule.map((r) => ({
            value: Number(r.free_cash_flow_inr_crore.toFixed(2)),
            itemStyle: {
              color: r.free_cash_flow_inr_crore >= 0 ? "#0f766e" : "#b91c1c",
            },
          })),
        },
        {
          name: "Cumulative Undiscounted FCF",
          type: "line",
          smooth: false,
          symbolSize: 6,
          lineStyle: { width: 2, color: "#1d4ed8" },
          itemStyle: { color: "#1d4ed8" },
          data: schedule.map((r) => Number(r.cumulative_fcf_inr_crore.toFixed(2))),
        },
        {
          name: "Cumulative Discounted FCF (NPV Path)",
          type: "line",
          smooth: false,
          symbolSize: 6,
          lineStyle: { width: 2, type: "dashed", color: "#d97706" },
          itemStyle: { color: "#d97706" },
          data: schedule.map((r) => Number(r.cumulative_discounted_fcf_inr_crore.toFixed(2))),
          markLine: {
            silent: true,
            symbol: "none",
            lineStyle: { color: "#334155", type: "dotted" },
            data: [{ yAxis: 0, name: "Break-even ₹0 Cr" }],
          },
        },
      ],
    };
  }, [schedule]);

  return (
    <EChartsPanel
      title={`Project Cash Flow & Cumulative Break-Even (${currencyBasis})`}
      subtitle="Annual Free Cash Flow to Firm (INR Cr) vs. undiscounted & WACC-discounted cumulative recovery"
      ariaLabel="Project cash flow and cumulative break-even line chart in INR Crore"
      exportFileName="industria-cashflow-breakeven.png"
      option={option}
    />
  );
}

export function TornadoSensitivityChart({
  bars,
  baseNpvInrCrore,
}: {
  bars: TornadoBar[];
  baseNpvInrCrore: number;
}) {
  const option = useMemo<echarts.EChartsOption>(() => {
    const reducedMotion =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const ordered = [...bars].reverse();

    return {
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
          const idx = first?.dataIndex;
          if (typeof idx !== "number" || !ordered[idx]) return "";
          const row = ordered[idx];
          return [
            `<strong>${row.parameter_label}</strong> (Base: ${row.base_value_display})`,
            `Base NPV: ₹${baseNpvInrCrore.toFixed(2)} Cr`,
            `-${row.swing_pct}% input → NPV: ₹${row.low_input_npv_inr_crore.toFixed(2)} Cr${
              row.low_case_irr_pct !== null ? ` (IRR ${row.low_case_irr_pct}%)` : ""
            }`,
            `+${row.swing_pct}% input → NPV: ₹${row.high_input_npv_inr_crore.toFixed(2)} Cr${
              row.high_case_irr_pct !== null ? ` (IRR ${row.high_case_irr_pct}%)` : ""
            }`,
            `Total NPV Swing: ₹${row.npv_spread_inr_crore.toFixed(2)} Cr`,
          ].join("<br/>");
        },
      },
      legend: {
        top: 0,
        textStyle: { fontSize: 11, color: "#475569" },
      },
      grid: { left: 175, right: 28, top: 38, bottom: 32 },
      xAxis: {
        type: "value",
        name: "Δ NPV vs Base (INR Cr)",
        nameLocation: "middle",
        nameGap: 22,
        nameTextStyle: { color: "#64748b", fontSize: 11 },
        axisLabel: {
          color: "#475569",
          fontSize: 11,
          formatter: (val: number) => `${val >= 0 ? "+" : ""}₹${val.toFixed(0)}`,
        },
        splitLine: { lineStyle: { color: "#e2e8f0" } },
      },
      yAxis: {
        type: "category",
        data: ordered.map((b) => b.parameter_label),
        axisLabel: { color: "#1e293b", fontSize: 11 },
      },
      series: [
        {
          name: "-20% Input Swing",
          type: "bar",
          barGap: "-100%",
          barWidth: 16,
          itemStyle: { color: "#b45309" },
          data: ordered.map((b) =>
            Number((b.low_input_npv_inr_crore - baseNpvInrCrore).toFixed(2))
          ),
        },
        {
          name: "+20% Input Swing",
          type: "bar",
          barGap: "-100%",
          barWidth: 16,
          itemStyle: { color: "#0f766e" },
          data: ordered.map((b) =>
            Number((b.high_input_npv_inr_crore - baseNpvInrCrore).toFixed(2))
          ),
          markLine: {
            silent: true,
            symbol: "none",
            lineStyle: { color: "#0f172a", width: 1.5 },
            data: [{ xAxis: 0 }],
          },
        },
      ],
    };
  }, [bars, baseNpvInrCrore]);

  return (
    <EChartsPanel
      title={`Sensitivity Tornado (±20% One-at-a-Time vs Base NPV ₹${baseNpvInrCrore.toFixed(2)} Cr)`}
      subtitle="Drivers ordered top-to-bottom by total NPV sensitivity spread in Constant FY26 INR Crore"
      ariaLabel="Sensitivity tornado chart comparing NPV deltas for plus or minus 20 percent assumption swings"
      exportFileName="industria-sensitivity-tornado.png"
      option={option}
      heightClass="h-96"
    />
  );
}
