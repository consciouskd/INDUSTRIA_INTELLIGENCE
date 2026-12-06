"use client";

import { useEffect, useRef } from "react";
import * as echarts from "echarts";
import { Download } from "lucide-react";
import type { SankeyLink, SankeyNode } from "@/types/domain";

interface ImportSankeyChartProps {
  nodes: SankeyNode[];
  links: SankeyLink[];
  onSelectLink: (link: SankeyLink) => void;
  onSelectNode: (nodeName: string) => void;
}

function getNodeColor(node: SankeyNode): string {
  if (node.name === "Origin: China") return "#b45309";
  if (node.layer === "origin") return "#475569";
  if (node.layer === "hs_chapter") return "#334155";
  if (node.layer === "product") return "#1d4ed8";
  if (node.layer === "application") return "#0f766e";
  return "#166534";
}

export function ImportSankeyChart({
  nodes,
  links,
  onSelectLink,
  onSelectNode,
}: ImportSankeyChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);
  const onSelectLinkRef = useRef(onSelectLink);
  const onSelectNodeRef = useRef(onSelectNode);

  useEffect(() => {
    onSelectLinkRef.current = onSelectLink;
    onSelectNodeRef.current = onSelectNode;
  }, [onSelectLink, onSelectNode]);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const chart = echarts.init(container);
    chartRef.current = chart;

    const handleChartClick = (params: unknown) => {
      const p = params as { dataType?: string; name?: string; data?: SankeyLink };
      if (p.dataType === "edge" && p.data) {
        onSelectLinkRef.current(p.data);
      } else if (p.dataType === "node" && p.name) {
        onSelectNodeRef.current(p.name);
      }
    };
    chart.on("click", handleChartClick);

    const observer = new ResizeObserver(() => {
      if (!chart.isDisposed()) {
        chart.resize();
      }
    });
    observer.observe(container);

    return () => {
      observer.disconnect();
      if (!chart.isDisposed()) {
        chart.off("click", handleChartClick);
        chart.clear();
        chart.dispose();
      }
      chartRef.current = null;
    };
  }, []);

  useEffect(() => {
    const chart = chartRef.current;
    if (!chart || chart.isDisposed()) return;

    const reducedMotion =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const option: echarts.EChartsOption = {
      animation: !reducedMotion,
      tooltip: {
        trigger: "item",
        triggerOn: "mousemove",
        backgroundColor: "#17191c",
        borderColor: "#334155",
        textStyle: { color: "#f8fafc", fontSize: 12 },
        formatter: (params: unknown) => {
          const item = params as {
            dataType?: string;
            name?: string;
            value?: number;
            data?: SankeyLink;
          };
          if (item.dataType === "edge" && item.data) {
            const shareText =
              item.data.china_share_pct !== null
                ? `<br/>China Share (HS): <b>${item.data.china_share_pct.toFixed(1)}%</b>`
                : "";
            return (
              `<b>${item.data.source} → ${item.data.target}</b>` +
              `<br/>Import Value: <b>$${item.data.value.toLocaleString("en-US")}M USD</b>` +
              `<br/>HS: ${item.data.hs_code} (${item.data.hs_revision})` +
              shareText +
              `<br/><i>Click flow to inspect underlying observations</i>`
            );
          }
          return `<b>${item.name ?? ""}</b><br/>Total Flow: <b>$${(item.value ?? 0).toLocaleString("en-US")}M USD</b>`;
        },
      },
      series: [
        {
          type: "sankey",
          left: 12,
          right: 175,
          top: 16,
          bottom: 16,
          emphasis: { focus: "adjacency" },
          nodeAlign: "left",
          nodeWidth: 16,
          nodeGap: 18,
          layoutIterations: 32,
          lineStyle: {
            color: "gradient",
            curveness: 0.45,
            opacity: 0.35,
          },
          label: {
            color: "#17191c",
            fontSize: 11,
            fontWeight: 500,
            width: 140,
            overflow: "truncate",
          },
          labelLayout: {
            hideOverlap: true,
          },
          data: nodes.map((node) => ({
            name: node.name,
            itemStyle: { color: getNodeColor(node), borderColor: "#ffffff", borderWidth: 1 },
          })),
          links: links.map((link) => ({ ...link })),
        },
      ],
    };

    chart.setOption(option, { notMerge: true });
  }, [nodes, links]);

  const handleExportPng = () => {
    if (!chartRef.current || chartRef.current.isDisposed()) return;
    const dataUrl = chartRef.current.getDataURL({
      type: "png",
      pixelRatio: 2,
      backgroundColor: "#ffffff",
    });
    const anchor = document.createElement("a");
    anchor.href = dataUrl;
    anchor.download = "industria-import-flow-sankey.png";
    anchor.click();
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--text-muted)]">
        <div className="flex flex-wrap items-center gap-3">
          <span>
            Flow Layers: Origin Country → HS Chapter → Product (HS) → Industrial Application →
            Indian Buyer Sector
          </span>
        </div>
        <button
          type="button"
          onClick={handleExportPng}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-subtle)] px-3 py-1 text-xs font-medium text-[var(--text-primary)] hover:bg-stone-200 focus-visible:outline-2 focus-visible:outline-stone-900"
        >
          <Download className="h-3.5 w-3.5" aria-hidden="true" />
          Export PNG
        </button>
      </div>
      <div
        ref={containerRef}
        role="img"
        aria-label="Interactive Sankey diagram of Indian strategic import flows from origin countries to Indian buyer sectors"
        className="h-[460px] w-full rounded-lg border border-[var(--border-hairline)] bg-white"
      />
    </div>
  );
}
