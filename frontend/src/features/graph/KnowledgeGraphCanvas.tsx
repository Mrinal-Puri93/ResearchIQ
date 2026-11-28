import { useCallback, useMemo, useRef, useState } from "react";
import { Maximize2, RotateCcw, ZoomIn, ZoomOut } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { SimpleTooltip } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import type { EntityLabel, GraphEdge, GraphNode } from "@/types/api";

export const ENTITY_COLORS: Record<EntityLabel, string> = {
  Paper: "#A78BFA",
  Algorithm: "#34D399",
  Dataset: "#60A5FA",
  Author: "#FBBF24",
  ResearchTopic: "#EC4899",
  Methodology: "#2DD4BF",
  Limitation: "#F87171",
};

export const RELATION_LABELS: Record<string, string> = {
  USES_ALGORITHM: "uses Algorithm",
  USES_DATASET: "evaluates Dataset",
  AUTHORED_BY: "written by Author",
  BELONGS_TO_TOPIC: "belongs to Topic",
  USES_METHODOLOGY: "uses Methodology",
  IDENTIFIES_LIMITATION: "identifies Limitation",
  CITES: "cites",
  EXTENDS: "extends",
};

export function formatRelationLabel(relationType: string): string {
  return RELATION_LABELS[relationType] ?? relationType.toLowerCase().replace(/_/g, " ");
}

interface PositionedNode extends GraphNode {
  x: number;
  y: number;
}

const VIEW_WIDTH = 820;
const VIEW_HEIGHT = 480;

function computeForceLayout(nodes: GraphNode[], edges: GraphEdge[]): PositionedNode[] {
  const cx = VIEW_WIDTH / 2;
  const cy = VIEW_HEIGHT / 2;

  if (nodes.length === 0) return [];

  const pos = new Map<string, { x: number; y: number }>();
  nodes.forEach((node, idx) => {
    const angle = (2 * Math.PI * idx) / Math.max(1, nodes.length);
    const radius = node.label === "Paper" ? 110 : 200;
    pos.set(node.node_id, {
      x: cx + Math.cos(angle) * radius,
      y: cy + Math.sin(angle) * radius,
    });
  });

  // Bound iterations smoothly for large graphs while keeping small graphs crisp
  const iterations = nodes.length > 90 ? 30 : Math.min(70, 22 + nodes.length * 2);
  for (let step = 0; step < iterations; step += 1) {
    const forces = new Map<string, { fx: number; fy: number }>();
    nodes.forEach((n) => forces.set(n.node_id, { fx: 0, fy: 0 }));

    for (let i = 0; i < nodes.length; i += 1) {
      for (let j = i + 1; j < nodes.length; j += 1) {
        const a = pos.get(nodes[i].node_id)!;
        const b = pos.get(nodes[j].node_id)!;
        const dx = a.x - b.x;
        const dy = a.y - b.y;
        const distSq = Math.max(90, dx * dx + dy * dy);
        const dist = Math.sqrt(distSq);
        const repulse = 2600 / distSq;
        const fx = (dx / dist) * repulse;
        const fy = (dy / dist) * repulse;
        forces.get(nodes[i].node_id)!.fx += fx;
        forces.get(nodes[i].node_id)!.fy += fy;
        forces.get(nodes[j].node_id)!.fx -= fx;
        forces.get(nodes[j].node_id)!.fy -= fy;
      }
    }

    for (const edge of edges) {
      const a = pos.get(edge.source_id);
      const b = pos.get(edge.target_id);
      if (!a || !b) continue;
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const dist = Math.max(1, Math.sqrt(dx * dx + dy * dy));
      const desired = 128;
      const spring = (dist - desired) * 0.045;
      const fx = (dx / dist) * spring;
      const fy = (dy / dist) * spring;
      forces.get(edge.source_id)!.fx += fx;
      forces.get(edge.source_id)!.fy += fy;
      forces.get(edge.target_id)!.fx -= fx;
      forces.get(edge.target_id)!.fy -= fy;
    }

    for (const node of nodes) {
      const p = pos.get(node.node_id)!;
      const f = forces.get(node.node_id)!;
      f.fx += (cx - p.x) * 0.015;
      f.fy += (cy - p.y) * 0.015;
      p.x = Math.max(48, Math.min(VIEW_WIDTH - 48, p.x + Math.max(-18, Math.min(18, f.fx))));
      p.y = Math.max(42, Math.min(VIEW_HEIGHT - 42, p.y + Math.max(-18, Math.min(18, f.fy))));
    }
  }

  return nodes.map((node) => {
    const p = pos.get(node.node_id)!;
    return { ...node, x: p.x, y: p.y };
  });
}

interface KnowledgeGraphCanvasProps {
  nodes: GraphNode[];
  edges: GraphEdge[];
  selectedNodeId: string | null;
  onSelectNode: (nodeId: string) => void;
}

export function KnowledgeGraphCanvas({
  nodes,
  edges,
  selectedNodeId,
  onSelectNode,
}: KnowledgeGraphCanvasProps) {
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [legendFilter, setLegendFilter] = useState<EntityLabel | null>(null);
  const [dragOverrides, setDragOverrides] = useState<Record<string, { x: number; y: number }>>({});
  const [isPanning, setIsPanning] = useState(false);

  const svgRef = useRef<SVGSVGElement | null>(null);
  const dragStateRef = useRef<{
    type: "pan" | "node";
    nodeId?: string;
    startClientX: number;
    startClientY: number;
    origX: number;
    origY: number;
    moved: boolean;
  } | null>(null);

  const basePositioned = useMemo(() => computeForceLayout(nodes, edges), [nodes, edges]);
  const positioned = useMemo(
    () =>
      basePositioned.map((node) => {
        const custom = dragOverrides[node.node_id];
        return custom ? { ...node, x: custom.x, y: custom.y } : node;
      }),
    [basePositioned, dragOverrides]
  );

  const nodeById = useMemo(
    () => new Map(positioned.map((n) => [n.node_id, n])),
    [positioned]
  );

  const labelCounts = useMemo(() => {
    const counts: Partial<Record<EntityLabel, number>> = {};
    for (const node of nodes) {
      counts[node.label] = (counts[node.label] ?? 0) + 1;
    }
    return counts;
  }, [nodes]);

  const activeId = hoveredId ?? selectedNodeId;
  const connectedIds = useMemo(() => {
    const set = new Set<string>();
    if (!activeId) return set;
    set.add(activeId);
    for (const edge of edges) {
      if (edge.source_id === activeId) set.add(edge.target_id);
      if (edge.target_id === activeId) set.add(edge.source_id);
    }
    return set;
  }, [activeId, edges]);

  const hoveredNode = hoveredId ? nodeById.get(hoveredId) ?? null : null;
  const hoveredConnections = useMemo(() => {
    if (!hoveredId) return [];
    const results: { relation: string; neighborName: string }[] = [];
    for (const edge of edges) {
      if (edge.source_id === hoveredId) {
        const target = nodeById.get(edge.target_id);
        if (target) {
          results.push({
            relation: formatRelationLabel(edge.relation_type),
            neighborName: target.name,
          });
        }
      } else if (edge.target_id === hoveredId) {
        const source = nodeById.get(edge.source_id);
        if (source) {
          results.push({
            relation: formatRelationLabel(edge.relation_type),
            neighborName: source.name,
          });
        }
      }
      if (results.length >= 4) break;
    }
    return results;
  }, [edges, hoveredId, nodeById]);

  const hoveredPopupCoords = useMemo(() => {
    if (!hoveredNode) return null;
    const screenX = VIEW_WIDTH / 2 + pan.x + (hoveredNode.x - VIEW_WIDTH / 2) * zoom;
    const screenY = VIEW_HEIGHT / 2 + pan.y + (hoveredNode.y - VIEW_HEIGHT / 2) * zoom;
    const leftPct = Math.min(Math.max((screenX / VIEW_WIDTH) * 100, 12), 68);
    const showBelow = screenY < 165;
    const topPx = showBelow
      ? (screenY / VIEW_HEIGHT) * 460 + 22
      : Math.max(12, (screenY / VIEW_HEIGHT) * 460 - 120);
    return { leftPct, topPx };
  }, [hoveredNode, pan.x, pan.y, zoom]);

  const getSvgScaleFactor = useCallback(() => {
    const rect = svgRef.current?.getBoundingClientRect();
    if (!rect || rect.width === 0 || rect.height === 0) return { sx: 1, sy: 1 };
    return {
      sx: VIEW_WIDTH / rect.width,
      sy: VIEW_HEIGHT / rect.height,
    };
  }, []);

  const handleFitGraph = useCallback(() => {
    if (positioned.length === 0) return;
    let minX = Infinity;
    let maxX = -Infinity;
    let minY = Infinity;
    let maxY = -Infinity;
    for (const n of positioned) {
      if (n.x < minX) minX = n.x;
      if (n.x > maxX) maxX = n.x;
      if (n.y < minY) minY = n.y;
      if (n.y > maxY) maxY = n.y;
    }
    const spanX = Math.max(120, maxX - minX + 110);
    const spanY = Math.max(120, maxY - minY + 110);
    const fitZoom = Math.min(1.6, Math.max(0.55, Math.min(VIEW_WIDTH / spanX, VIEW_HEIGHT / spanY)));
    const midX = (minX + maxX) / 2;
    const midY = (minY + maxY) / 2;
    setZoom(+fitZoom.toFixed(2));
    setPan({
      x: (VIEW_WIDTH / 2 - midX) * fitZoom,
      y: (VIEW_HEIGHT / 2 - midY) * fitZoom,
    });
  }, [positioned]);

  const handleResetGraph = useCallback(() => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
    setDragOverrides({});
    setLegendFilter(null);
  }, []);

  const handlePointerDownCanvas = (event: React.PointerEvent<SVGSVGElement>) => {
    if (event.button !== 0) return;
    dragStateRef.current = {
      type: "pan",
      startClientX: event.clientX,
      startClientY: event.clientY,
      origX: pan.x,
      origY: pan.y,
      moved: false,
    };
    setIsPanning(true);
  };

  const handlePointerDownNode = (
    event: React.PointerEvent<SVGGElement>,
    node: PositionedNode
  ) => {
    if (event.button !== 0) return;
    event.stopPropagation();
    dragStateRef.current = {
      type: "node",
      nodeId: node.node_id,
      startClientX: event.clientX,
      startClientY: event.clientY,
      origX: node.x,
      origY: node.y,
      moved: false,
    };
  };

  const handlePointerMove = (event: React.PointerEvent<SVGSVGElement>) => {
    const state = dragStateRef.current;
    if (!state) return;

    const dxRaw = event.clientX - state.startClientX;
    const dyRaw = event.clientY - state.startClientY;
    if (!state.moved && Math.hypot(dxRaw, dyRaw) >= 4) {
      state.moved = true;
    }

    const { sx, sy } = getSvgScaleFactor();
    const dxSvg = dxRaw * sx;
    const dySvg = dyRaw * sy;

    if (state.type === "pan") {
      setPan({ x: state.origX + dxSvg, y: state.origY + dySvg });
    } else if (state.type === "node" && state.nodeId) {
      const nextX = state.origX + dxSvg / zoom;
      const nextY = state.origY + dySvg / zoom;
      setDragOverrides((prev) => ({
        ...prev,
        [state.nodeId!]: { x: nextX, y: nextY },
      }));
    }
  };

  const handlePointerUp = (nodeIdOnClick?: string) => {
    const state = dragStateRef.current;
    dragStateRef.current = null;
    setIsPanning(false);
    if (nodeIdOnClick && (!state || !state.moved)) {
      onSelectNode(nodeIdOnClick);
    }
  };

  const handleWheel = (event: React.WheelEvent<SVGSVGElement>) => {
    event.preventDefault();
    const delta = event.deltaY < 0 ? 0.12 : -0.12;
    setZoom((z) => Math.min(2.4, Math.max(0.45, +(z + delta).toFixed(2))));
  };

  const tx = VIEW_WIDTH / 2 + pan.x - (VIEW_WIDTH / 2) * zoom;
  const ty = VIEW_HEIGHT / 2 + pan.y - (VIEW_HEIGHT / 2) * zoom;

  return (
    <div className="relative overflow-hidden rounded-[14px] border border-border bg-muted/20 dark:border-[#292929] dark:bg-[#080808]">
      {/* Glass Control Toolbar */}
      <div className="rq-glass absolute right-3 top-3 z-10 flex items-center gap-1 rounded-lg border border-border bg-card/90 p-1 shadow-sm dark:border-[#292929] dark:bg-[#151515]/88 dark:shadow-lg">
        <SimpleTooltip label="Zoom out" side="bottom">
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            onClick={() => setZoom((z) => Math.max(0.45, +(z - 0.15).toFixed(2)))}
            aria-label="Zoom out graph"
          >
            <ZoomOut className="h-3.5 w-3.5" />
          </Button>
        </SimpleTooltip>
        <span className="px-1 text-xs font-medium tabular-nums text-muted-foreground">
          {Math.round(zoom * 100)}%
        </span>
        <SimpleTooltip label="Zoom in" side="bottom">
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            onClick={() => setZoom((z) => Math.min(2.4, +(z + 0.15).toFixed(2)))}
            aria-label="Zoom in graph"
          >
            <ZoomIn className="h-3.5 w-3.5" />
          </Button>
        </SimpleTooltip>
        <div className="mx-0.5 h-4 w-px bg-border dark:bg-[#292929]" />
        <SimpleTooltip label="Fit graph to screen" side="bottom">
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            onClick={handleFitGraph}
            aria-label="Fit graph to screen"
          >
            <Maximize2 className="h-3.5 w-3.5" />
          </Button>
        </SimpleTooltip>
        <SimpleTooltip label="Reset layout, pan & zoom" side="bottom">
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            onClick={handleResetGraph}
            aria-label="Reset graph"
          >
            <RotateCcw className="h-3.5 w-3.5" />
          </Button>
        </SimpleTooltip>
      </div>

      {/* Interactive Helper Hint */}
      <div className="pointer-events-none absolute left-3 top-3 z-10 hidden rounded-md border border-border/60 bg-card/75 px-2.5 py-1 text-[11px] text-muted-foreground backdrop-blur-sm sm:block dark:border-[#292929] dark:bg-[#151515]/80 dark:text-[#A1A1AA]">
        Drag canvas to pan • Drag nodes to arrange • Scroll to zoom
      </div>

      {/* Floating Glass Hovercard */}
      {hoveredNode && hoveredPopupCoords && (
        <div
          role="status"
          className="rq-hovercard-content rq-glass pointer-events-none absolute z-20 w-64 rounded-[14px] border border-border bg-card p-3 text-xs text-card-foreground shadow-xl dark:border-[#292929] dark:bg-[#151515]/92 dark:text-white"
          data-state="open"
          style={{
            left: `${hoveredPopupCoords.leftPct}%`,
            top: `${hoveredPopupCoords.topPx}px`,
          }}
        >
          <div className="flex items-center justify-between gap-2">
            <Badge
              className="text-[10px]"
              style={{
                backgroundColor: ENTITY_COLORS[hoveredNode.label],
                color: "#080808",
              }}
            >
              {hoveredNode.label}
            </Badge>
            <span className="text-[11px] text-muted-foreground dark:text-[#A1A1AA]">
              {Math.max(0, connectedIds.size - 1)} connected
            </span>
          </div>
          <p className="mt-1.5 font-semibold leading-snug">{hoveredNode.name}</p>
          {hoveredConnections.length > 0 && (
            <ul className="mt-2 space-y-1 border-t border-border pt-1.5 text-[11px] text-muted-foreground dark:border-[#262626] dark:text-[#A1A1AA]">
              {hoveredConnections.map((rel, idx) => (
                <li key={`${rel.relation}-${idx}`} className="truncate">
                  <span className="font-medium text-foreground dark:text-white">
                    {rel.relation}
                  </span>{" "}
                  → {rel.neighborName}
                </li>
              ))}
            </ul>
          )}
          <p className="mt-1.5 text-[10px] text-muted-foreground dark:text-[#A1A1AA]">
            Click node to open detail inspector
          </p>
        </div>
      )}

      <svg
        ref={svgRef}
        viewBox={`0 0 ${VIEW_WIDTH} ${VIEW_HEIGHT}`}
        className={cn(
          "h-[460px] w-full select-none touch-none",
          isPanning ? "cursor-grabbing" : "cursor-grab"
        )}
        role="img"
        aria-label="Research Knowledge Graph"
        onPointerDown={handlePointerDownCanvas}
        onPointerMove={handlePointerMove}
        onPointerUp={() => handlePointerUp()}
        onPointerCancel={() => handlePointerUp()}
        onWheel={handleWheel}
      >
        <defs>
          <pattern id="rq-graph-grid" width="22" height="22" patternUnits="userSpaceOnUse">
            <circle cx="1.5" cy="1.5" r="0.95" fill="currentColor" fillOpacity="0.18" />
          </pattern>
          <marker
            id="rq-edge-arrow"
            viewBox="0 0 8 8"
            refX="7"
            refY="4"
            markerWidth="5"
            markerHeight="5"
            orient="auto-start-reverse"
          >
            <path d="M 0 1 L 7 4 L 0 7 z" fill="currentColor" fillOpacity="0.45" />
          </marker>
          <marker
            id="rq-edge-arrow-active"
            viewBox="0 0 8 8"
            refX="7"
            refY="4"
            markerWidth="5.5"
            markerHeight="5.5"
            orient="auto-start-reverse"
          >
            <path d="M 0 1 L 7 4 L 0 7 z" fill="#A78BFA" />
          </marker>
        </defs>

        <rect width={VIEW_WIDTH} height={VIEW_HEIGHT} fill="url(#rq-graph-grid)" />

        <g transform={`translate(${tx}, ${ty}) scale(${zoom})`}>
          {edges.map((edge, idx) => {
            const src = nodeById.get(edge.source_id);
            const dst = nodeById.get(edge.target_id);
            if (!src || !dst) return null;

            const highlighted =
              activeId !== null &&
              (edge.source_id === activeId || edge.target_id === activeId);
            const legendDimmed =
              legendFilter !== null &&
              src.label !== legendFilter &&
              dst.label !== legendFilter;

            const dx = dst.x - src.x;
            const dy = dst.y - src.y;
            const len = Math.max(1, Math.hypot(dx, dy));
            const endOffset = dst.label === "Paper" ? 15 : 11;
            const endX = dst.x - (dx / len) * endOffset;
            const endY = dst.y - (dy / len) * endOffset;

            // Gentle curve so bidirectional/adjacent paper relationships remain distinct
            const curveShift = idx % 2 === 0 ? 12 : -12;
            const ctrlX = (src.x + endX) / 2 - (dy / len) * curveShift;
            const ctrlY = (src.y + endY) / 2 + (dx / len) * curveShift;
            const midX = 0.25 * src.x + 0.5 * ctrlX + 0.25 * endX;
            const midY = 0.25 * src.y + 0.5 * ctrlY + 0.25 * endY;
            const relText = formatRelationLabel(edge.relation_type);

            return (
              <g key={`${edge.source_id}-${edge.target_id}-${edge.relation_type}-${idx}`}>
                <path
                  d={`M ${src.x} ${src.y} Q ${ctrlX} ${ctrlY} ${endX} ${endY}`}
                  fill="none"
                  stroke={highlighted ? "#A78BFA" : "currentColor"}
                  strokeOpacity={
                    legendDimmed
                      ? 0.08
                      : activeId
                      ? highlighted
                        ? 0.9
                        : 0.1
                      : 0.26
                  }
                  strokeWidth={highlighted ? 2 : 1.2}
                  markerEnd={
                    highlighted ? "url(#rq-edge-arrow-active)" : "url(#rq-edge-arrow)"
                  }
                  style={{ transition: "stroke-opacity 180ms ease-out" }}
                />
                {highlighted && (
                  <g transform={`translate(${midX}, ${midY})`}>
                    <rect
                      x={-(relText.length * 2.6 + 6)}
                      y={-8}
                      width={relText.length * 5.2 + 12}
                      height={14}
                      rx={4}
                      className="fill-card stroke-border dark:fill-[#151515] dark:stroke-[#292929]"
                      strokeWidth={0.8}
                    />
                    <text
                      y={2}
                      textAnchor="middle"
                      className="fill-foreground text-[7.5px] font-medium dark:fill-white"
                    >
                      {relText}
                    </text>
                  </g>
                )}
              </g>
            );
          })}

          {positioned.map((node) => {
            const color = ENTITY_COLORS[node.label] ?? "#64748b";
            const isSelected = node.node_id === selectedNodeId;
            const isHovered = node.node_id === hoveredId;
            const activeDimmed = activeId !== null && !connectedIds.has(node.node_id);
            const legendDimmed = legendFilter !== null && node.label !== legendFilter;
            const isDimmed = activeDimmed || legendDimmed;
            const radius = node.label === "Paper" ? 13 : 9;
            const shortName =
              node.name.length > 22 ? `${node.name.slice(0, 21)}…` : node.name;

            return (
              <g
                key={node.node_id}
                transform={`translate(${node.x}, ${node.y})`}
                className="cursor-pointer outline-none"
                tabIndex={0}
                role="button"
                aria-label={`${node.label}: ${node.name}`}
                style={{
                  opacity: isDimmed ? 0.22 : 1,
                  transition: "opacity 180ms ease-out",
                }}
                onPointerDown={(event) => handlePointerDownNode(event, node)}
                onPointerUp={(event) => {
                  event.stopPropagation();
                  handlePointerUp(node.node_id);
                }}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    onSelectNode(node.node_id);
                  }
                }}
                onMouseEnter={() => setHoveredId(node.node_id)}
                onMouseLeave={() => setHoveredId(null)}
                onFocus={() => setHoveredId(node.node_id)}
                onBlur={() => setHoveredId((prev) => (prev === node.node_id ? null : prev))}
              >
                <g
                  className="rq-graph-node"
                  data-hovered={isHovered ? "true" : undefined}
                  style={{
                    transform: isHovered ? "scale(1.08)" : "scale(1)",
                    transformBox: "fill-box",
                    transformOrigin: "center",
                    transition: "transform 180ms ease-out",
                  }}
                >
                  {(isSelected || isHovered) && (
                    <circle
                      r={radius + 4}
                      fill="none"
                      stroke="#A78BFA"
                      strokeOpacity={0.75}
                      strokeWidth={1.6}
                    />
                  )}
                  <circle
                    r={radius}
                    fill={color}
                    stroke={isSelected || isHovered ? "#ffffff" : color}
                    strokeWidth={isSelected || isHovered ? 2 : 1.5}
                    style={{ transition: "stroke-width 180ms ease-out" }}
                  />
                  <text
                    y={radius + 11}
                    textAnchor="middle"
                    className="fill-foreground text-[9px] font-medium"
                  >
                    {shortName}
                  </text>
                </g>
              </g>
            );
          })}
        </g>
      </svg>

      {/* Interactive Color Legend */}
      <div className="rq-glass flex flex-wrap items-center gap-2 border-t border-border bg-card px-4 py-2.5 text-xs dark:border-[#292929] dark:bg-[#151515]/90">
        {(Object.keys(ENTITY_COLORS) as EntityLabel[]).map((lbl) => {
          const isActiveLegend = legendFilter === lbl;
          const count = labelCounts[lbl] ?? 0;
          return (
            <button
              key={lbl}
              type="button"
              onClick={() => setLegendFilter((prev) => (prev === lbl ? null : lbl))}
              className={cn(
                "rq-zoom-btn inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 transition-colors",
                isActiveLegend
                  ? "border-primary bg-primary/10 font-medium text-foreground dark:border-[#A78BFA]/70 dark:bg-[#1C1C1C]"
                  : "border-transparent text-muted-foreground hover:border-border hover:text-foreground dark:hover:border-[#292929]"
              )}
              title={`Highlight ${lbl} nodes`}
            >
              <span
                className="h-2.5 w-2.5 shrink-0 rounded-full"
                style={{ backgroundColor: ENTITY_COLORS[lbl] }}
              />
              <span>{lbl}</span>
              <span className="tabular-nums opacity-70">({count})</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
