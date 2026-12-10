"use client";

import { useMemo } from "react";
import {
  Background,
  Controls,
  MarkerType,
  MiniMap,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import type { HydratedMaterialLink, MaterialToMarketNode } from "@/types/domain";

interface MaterialChainFlowProps {
  nodes: MaterialToMarketNode[];
  links: HydratedMaterialLink[];
  agentFilter: "all" | "import_intelligence" | "advanced_recycling" | "manufacturing_opportunity";
  selectedEntityId: string | null;
  selectedLinkId: string | null;
  onSelectNode: (node: MaterialToMarketNode) => void;
  onSelectLink: (link: HydratedMaterialLink) => void;
}

const ROLE_COLUMN: Record<MaterialToMarketNode["node_role"], number> = {
  import_flow: 0,
  policy_lever: 0,
  recycling_feedstock: 1,
  recovery_route: 2,
  recovered_material: 3,
  domestic_demand: 4,
  manufacturing_product: 4,
  end_market: 6,
};

function getNodePalette(node: MaterialToMarketNode): {
  border: string;
  bg: string;
  tag: string;
} {
  if (node.node_role === "import_flow") {
    return {
      border: node.is_illustrative ? "#b45309" : "#166534",
      bg: node.is_illustrative ? "#fffbeb" : "#f0fdf4",
      tag: node.is_illustrative ? "Import (Snapshot)" : "Import (Live UN Comtrade)",
    };
  }
  if (node.node_role === "policy_lever") {
    return { border: "#475569", bg: "#f8fafc", tag: "Policy / EPR" };
  }
  if (node.node_role === "recycling_feedstock") {
    return { border: "#0f766e", bg: "#f0fdfa", tag: "Recycling Feedstock" };
  }
  if (node.node_role === "recovery_route") {
    const isPilot = node.trl_scale === "pilot" || node.trl_scale === "laboratory";
    return {
      border: isPilot ? "#b45309" : "#0f766e",
      bg: isPilot ? "#fffbeb" : "#f0fdfa",
      tag: isPilot ? "Route (Pilot / Lab Gate)" : "Route (Commercial)",
    };
  }
  if (node.node_role === "recovered_material") {
    return { border: "#0f766e", bg: "#ecfeff", tag: "Recovered Salt (Grade Gate)" };
  }
  if (node.node_role === "manufacturing_product") {
    return { border: "#1d4ed8", bg: "#eff6ff", tag: "Mfg Priority (Agent 3)" };
  }
  if (node.node_role === "domestic_demand") {
    return { border: "#334155", bg: "#f1f5f9", tag: "Domestic Pull" };
  }
  return { border: "#166534", bg: "#f0fdf4", tag: "End / Export Market" };
}

export function MaterialChainFlow({
  nodes,
  links,
  agentFilter,
  selectedEntityId,
  selectedLinkId,
  onSelectNode,
  onSelectLink,
}: MaterialChainFlowProps) {
  const visibleNodes = useMemo(() => {
    if (agentFilter === "all") return nodes;
    const directIds = new Set(nodes.filter((n) => n.agent_id === agentFilter).map((n) => n.entity_id));
    // Include adjacent connected entities so cross-agent handoffs remain readable
    for (const lk of links) {
      if (lk.agent_id === agentFilter) {
        directIds.add(lk.from_entity_id);
        directIds.add(lk.to_entity_id);
      }
    }
    return nodes.filter((n) => directIds.has(n.entity_id));
  }, [nodes, links, agentFilter]);

  const { flowNodes, flowEdges } = useMemo(() => {
    const rowCounters: Record<number, number> = {};
    const mfgPriorityOrder: Record<string, number> = {
      "ent-mfg-li-refining": 4,
      "ent-mfg-pcam": 4,
      "ent-mfg-lfp-cam": 5,
      "ent-mfg-cell-acc": 5,
    };

    const visibleIdSet = new Set(visibleNodes.map((n) => n.entity_id));
    const rfNodes: Node[] = visibleNodes.map((node) => {
      const col = mfgPriorityOrder[node.entity_id] ?? ROLE_COLUMN[node.node_role] ?? 3;
      const rowIdx = rowCounters[col] ?? 0;
      rowCounters[col] = rowIdx + 1;

      const palette = getNodePalette(node);
      const isSelected = selectedEntityId === node.entity_id;
      const chinaShare =
        typeof node.key_metrics.china_share_pct === "number"
          ? `${node.key_metrics.china_share_pct}% China`
          : null;
      const purity =
        typeof node.key_metrics.technical_purity_pct === "number"
          ? `${node.key_metrics.technical_purity_pct}% tech grade`
          : null;
      const priorityRank =
        typeof node.key_metrics.priority_rank === "number"
          ? `Priority ${node.key_metrics.priority_rank}`
          : null;

      const findingLabel = `${node.finding_ids.length} finding${node.finding_ids.length === 1 ? "" : "s"}`;
      const metricLine = chinaShare || purity || priorityRank || findingLabel;

      return {
        id: node.entity_id,
        position: { x: col * 245, y: rowIdx * 140 + (col % 2) * 24 },
        data: {
          label: (
            <div className="text-left">
              <div className="flex items-center justify-between gap-1 text-[10px] font-semibold uppercase tracking-wide text-stone-600">
                <span>{palette.tag}</span>
                {node.hs_code && <span className="font-mono">HS {node.hs_code}</span>}
              </div>
              <div className="mt-1 text-xs font-semibold leading-snug text-stone-900">
                {node.label}
              </div>
              <div className="mt-1.5 flex items-center justify-between gap-1 text-[10px] text-stone-600">
                <span className="font-mono">{metricLine}</span>
                {node.unknown_metrics.length > 0 && (
                  <span className="rounded bg-stone-200/80 px-1 py-0.5 font-mono text-[9px] text-stone-800">
                    unknowns
                  </span>
                )}
              </div>
            </div>
          ),
        },
        style: {
          width: 215,
          padding: "10px 12px",
          borderRadius: 10,
          backgroundColor: palette.bg,
          border: isSelected ? `3px solid #17191c` : `1.5px solid ${palette.border}`,
          boxShadow: isSelected ? "0 6px 18px rgba(23,25,28,0.14)" : "none",
          cursor: "pointer",
        },
      };
    });

    const rfEdges: Edge[] = links
      .filter((lk) => visibleIdSet.has(lk.from_entity_id) && visibleIdSet.has(lk.to_entity_id))
      .map((lk) => {
        const isSel = selectedLinkId === lk.link_id;
        const isSub = lk.relationship_type === "substitutes_import";
        const strokeColor = isSel ? "#17191c" : isSub ? "#b45309" : "#475569";
        return {
          id: lk.link_id,
          source: lk.from_entity_id,
          target: lk.to_entity_id,
          label: lk.relationship_type.replaceAll("_", " "),
          labelStyle: { fontSize: 10, fill: "#334155", fontWeight: 500 },
          labelBgStyle: { fill: "#ffffff", fillOpacity: 0.9 },
          style: {
            stroke: strokeColor,
            strokeWidth: isSel ? 2.5 : 1.5,
            strokeDasharray: isSub ? "5 4" : undefined,
          },
          markerEnd: {
            type: MarkerType.ArrowClosed,
            color: strokeColor,
            width: 16,
            height: 16,
          },
        };
      });

    return { flowNodes: rfNodes, flowEdges: rfEdges };
  }, [visibleNodes, links, selectedEntityId, selectedLinkId]);

  const nodeMap = useMemo(() => new Map(nodes.map((n) => [n.entity_id, n])), [nodes]);
  const linkMap = useMemo(() => new Map(links.map((lk) => [lk.link_id, lk])), [links]);

  return (
    <div className="space-y-3">
      <div
        className="h-[480px] w-full overflow-hidden rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-canvas)]"
        role="region"
        aria-label="Interactive Material-to-Market dependency graph"
      >
        <ReactFlow
          nodes={flowNodes}
          edges={flowEdges}
          fitView
          fitViewOptions={{ padding: 0.2 }}
          minZoom={0.35}
          maxZoom={1.5}
          nodesDraggable={false}
          nodesConnectable={false}
          onNodeClick={(_evt, rfNode) => {
            const matched = nodeMap.get(rfNode.id);
            if (matched) onSelectNode(matched);
          }}
          onEdgeClick={(_evt, rfEdge) => {
            const matched = linkMap.get(rfEdge.id);
            if (matched) onSelectLink(matched);
          }}
        >
          <Background gap={20} size={1} color="#e2dfd7" />
          <Controls showInteractive={false} />
          <MiniMap
            pannable
            zoomable
            style={{ backgroundColor: "#ffffff", border: "1px solid #e2dfd7" }}
          />
        </ReactFlow>
      </div>

      {/* Keyboard-accessible node jump strip */}
      <div className="flex flex-wrap items-center gap-1.5" aria-label="Keyboard graph node selector">
        <span className="mr-1 text-[11px] font-medium text-[var(--text-muted)]">
          Quick inspect nodes:
        </span>
        {visibleNodes.map((node) => {
          const active = selectedEntityId === node.entity_id;
          return (
            <button
              key={node.entity_id}
              type="button"
              onClick={() => onSelectNode(node)}
              className={`rounded-md border px-2 py-1 text-[11px] font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-stone-900 ${
                active
                  ? "border-stone-900 bg-stone-900 text-white"
                  : "border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)]"
              }`}
            >
              {node.label}
            </button>
          );
        })}
      </div>
    </div>
  );
}
