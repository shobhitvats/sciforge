import React, { useMemo, useState } from "react";
import type { ProjectGraphResponse } from "../../api/client";

interface ProvenanceGraphCanvasProps {
  graph: ProjectGraphResponse | null;
}

interface PositionedNode {
  id: string;
  kind: string;
  label: string;
  x: number;
  y: number;
  colIdx: number;
}

function resolveColumn(kind: string): number {
  const k = kind.toLowerCase();
  if (k.includes("dataset") || k.includes("input")) return 0;
  if (k.includes("run") || k.includes("workflow")) return 1;
  return 2;
}

export const ProvenanceGraphCanvas: React.FC<ProvenanceGraphCanvasProps> = ({ graph }) => {
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);

  const layout = useMemo(() => {
    const rawNodes = graph?.nodes ?? [];
    const rawEdges = graph?.edges ?? [];
    const connectedIds = new Set<string>();
    for (const e of rawEdges) {
      connectedIds.add(e.source);
      connectedIds.add(e.target);
    }

    const cols: Array<typeof rawNodes> = [[], [], []];
    for (const node of rawNodes) {
      cols[resolveColumn(node.kind)].push(node);
    }
    // Keep up to 6 nodes per column, prioritizing nodes connected by real lineage edges
    const slicedCols = cols.map((c) => {
      const sorted = [...c].sort((a, b) => Number(connectedIds.has(b.id)) - Number(connectedIds.has(a.id)));
      return sorted.slice(0, 6);
    });

    const colX = [24, 244, 464];
    const nodeWidth = 172;
    const nodeHeight = 42;
    const rowGap = 56;
    const maxRows = Math.max(1, slicedCols[0].length, slicedCols[1].length, slicedCols[2].length);
    const svgHeight = Math.max(170, maxRows * rowGap + 28);

    const positioned: PositionedNode[] = [];
    const byId: Record<string, PositionedNode> = {};

    slicedCols.forEach((colNodes, cIdx) => {
      colNodes.forEach((n, rIdx) => {
        const pn: PositionedNode = {
          id: n.id,
          kind: n.kind,
          label: n.label,
          x: colX[cIdx],
          y: 26 + rIdx * rowGap,
          colIdx: cIdx,
        };
        positioned.push(pn);
        byId[n.id] = pn;
      });
    });

    const edges = (graph?.edges ?? [])
      .map((e) => {
        const src = byId[e.source];
        const dst = byId[e.target];
        if (!src || !dst) return null;
        const x1 = src.x + nodeWidth;
        const y1 = src.y + nodeHeight / 2;
        const x2 = dst.x;
        const y2 = dst.y + nodeHeight / 2;
        const mx = (x1 + x2) / 2;
        return {
          id: e.id,
          relation: e.relation,
          d: `M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`,
          active: selectedNodeId === src.id || selectedNodeId === dst.id,
        };
      })
      .filter((x): x is NonNullable<typeof x> => x !== null);

    return { positioned, edges, svgHeight, nodeWidth, nodeHeight, byId };
  }, [graph, selectedNodeId]);

  if (!graph || graph.nodes.length === 0) {
    return (
      <div className="p-4 rounded-xl sci-subtle text-xs text-[var(--ink-muted)]">
        No linked datasets, runs, or reports recorded yet. Execute a workflow or upload a dataset to grow your visual lineage graph.
      </div>
    );
  }

  const selectedNode = selectedNodeId ? layout.byId[selectedNodeId] ?? null : null;

  return (
    <div className="space-y-2.5">
      <div className="w-full overflow-x-auto rounded-xl sci-subtle p-2">
        <svg
          viewBox={`0 0 660 ${layout.svgHeight}`}
          className="w-full min-w-[540px] h-auto select-none"
          role="img"
          aria-label="Interactive Project Provenance Lineage Graph"
        >
          <text x="24" y="14" fontSize="10" fontWeight="600" fill="var(--ink-muted)">
            DATASETS
          </text>
          <text x="244" y="14" fontSize="10" fontWeight="600" fill="var(--ink-muted)">
            WORKFLOW RUNS
          </text>
          <text x="464" y="14" fontSize="10" fontWeight="600" fill="var(--ink-muted)">
            REPORTS &amp; NOTES
          </text>

          {layout.edges.map((edge) => (
            <path
              key={edge.id}
              d={edge.d}
              fill="none"
              stroke={edge.active ? "var(--accent-primary)" : "var(--border-strong)"}
              strokeWidth={edge.active ? 2.2 : 1.3}
              strokeOpacity={edge.active ? 0.95 : 0.7}
            />
          ))}

          {layout.positioned.map((node) => {
            const isSel = selectedNodeId === node.id;
            const accent =
              node.colIdx === 0
                ? "var(--accent-primary)"
                : node.colIdx === 1
                  ? "var(--accent-verified)"
                  : "var(--ink-secondary)";
            const shortLabel = node.label.length > 22 ? `${node.label.slice(0, 21)}...` : node.label;
            return (
              <g
                key={node.id}
                onClick={() => setSelectedNodeId(isSel ? null : node.id)}
                style={{ cursor: "pointer" }}
              >
                <rect
                  x={node.x}
                  y={node.y}
                  width={layout.nodeWidth}
                  height={layout.nodeHeight}
                  rx="8"
                  fill="var(--bg-elevated)"
                  stroke={isSel ? "var(--accent-primary)" : "var(--border-subtle)"}
                  strokeWidth={isSel ? 2 : 1}
                />
                <circle cx={node.x + 12} cy={node.y + 15} r="4" fill={accent} />
                <text x={node.x + 22} y={node.y + 18} fontSize="10.5" fontWeight="600" fill="var(--ink-primary)">
                  {shortLabel}
                </text>
                <text x={node.x + 22} y={node.y + 32} fontSize="9" fill="var(--ink-muted)">
                  {node.kind}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      {selectedNode && (
        <div className="p-2.5 rounded-xl sci-subtle flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="min-w-0">
            <span className="font-semibold text-[var(--ink-primary)]">{selectedNode.label}</span>
            <span className="ml-2 px-2 py-0.5 rounded-full text-[10px] sci-badge-neutral">{selectedNode.kind}</span>
          </div>
          <span className="text-[10px] font-mono-data text-[var(--ink-muted)] truncate">{selectedNode.id}</span>
        </div>
      )}
    </div>
  );
};
