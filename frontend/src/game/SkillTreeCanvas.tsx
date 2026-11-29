import { useEffect, useMemo, useRef, useState } from "react";
import type { ConceptGraphResponse, GraphNode } from "../types/api";

const NODE_RADIUS = 19;
const COLUMN_GAP = 230;
const SIDE_PADDING = 66;
const TOP_PADDING = 58;

const STATE_STYLE: Record<GraphNode["state"], { fill: string; stroke: string; label: string }> = {
  locked: { fill: "#e2e8f0", stroke: "#94a3b8", label: "Locked" },
  unlocked: { fill: "#4f46e5", stroke: "#4338ca", label: "Available" },
  in_progress: { fill: "#0284c7", stroke: "#0369a1", label: "In progress" },
  mastered: { fill: "#059669", stroke: "#047857", label: "Mastered" },
};

interface PositionedNode {
  node: GraphNode;
  x: number;
  y: number;
}

function wrapLabel(label: string, maxCharacters = 24): string[] {
  const words = label.split(/\s+/).filter(Boolean).flatMap((word) => {
    if (word.length <= maxCharacters) return [word];
    return word.match(new RegExp(`.{1,${maxCharacters}}`, "g")) ?? [word];
  });
  const lines: string[] = [];
  let current = "";
  for (const word of words) {
    const next = current ? `${current} ${word}` : word;
    if (current && next.length > maxCharacters) {
      lines.push(current);
      current = word;
    } else {
      current = next;
    }
  }
  if (current) lines.push(current);
  return lines;
}

function layoutNodes(nodes: GraphNode[], edges: ConceptGraphResponse["edges"]): PositionedNode[] {
  if (!nodes.length) return [];
  const levelValues = [...new Set(nodes.map((node) => node.tree_x))].sort((a, b) => a - b);
  const groups = levelValues.map((level) => nodes.filter((node) => node.tree_x === level));
  const positions = new Map<string, { x: number; y: number }>();
  const rowCount = Math.max(1, ...groups.map((group) => group.length));
  const maxLabelLines = Math.max(1, ...nodes.map((node) => wrapLabel(node.title).length));
  const rowGap = Math.max(142, 70 + maxLabelLines * 16);

  groups.forEach((group, layerIndex) => {
    const ordered = [...group].sort((left, right) => {
      const parentY = (node: GraphNode) => {
        const ys = edges
          .filter((edge) => edge.target === node.id)
          .map((edge) => positions.get(edge.source)?.y)
          .filter((value): value is number => value !== undefined);
        return ys.length ? ys.reduce((total, value) => total + value, 0) / ys.length : Number.POSITIVE_INFINITY;
      };
      return parentY(left) - parentY(right) || left.title.localeCompare(right.title);
    });
    const x = SIDE_PADDING + layerIndex * COLUMN_GAP;
    const top = TOP_PADDING + ((rowCount - ordered.length) * rowGap) / 2;
    ordered.forEach((node, index) => positions.set(node.id, { x, y: top + index * rowGap }));
  });

  return nodes.map((node) => ({ node, ...positions.get(node.id)! }));
}

export function SkillTreeCanvas({
  graph,
  onSelectConcept,
  selectedConceptId,
}: {
  graph: ConceptGraphResponse;
  onSelectConcept: (conceptId: string) => void;
  selectedConceptId: string | null;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [containerWidth, setContainerWidth] = useState(900);

  useEffect(() => {
    const element = containerRef.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => {
      if (entry) setContainerWidth(Math.max(280, entry.contentRect.width));
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const positionedNodes = useMemo(() => layoutNodes(graph.nodes, graph.edges), [graph.nodes, graph.edges]);
  const positionById = useMemo(
    () => new Map(positionedNodes.map((item) => [item.node.id, item])),
    [positionedNodes],
  );
  const layerCount = new Set(graph.nodes.map((node) => node.tree_x)).size;
  const rowCount = Math.max(1, ...[...new Set(graph.nodes.map((node) => node.tree_x))].map(
    (layer) => graph.nodes.filter((node) => node.tree_x === layer).length,
  ));
  const maxLabelLines = Math.max(1, ...graph.nodes.map((node) => wrapLabel(node.title).length));
  const rowGap = Math.max(142, 70 + maxLabelLines * 16);
  const svgWidth = Math.max(containerWidth, SIDE_PADDING * 2 + Math.max(0, layerCount - 1) * COLUMN_GAP + 170);
  const svgHeight = Math.max(350, TOP_PADDING * 2 + (rowCount - 1) * rowGap + 116);

  return (
    <div ref={containerRef} className="overflow-auto rounded-xl border border-slate-200 bg-white" aria-label="Interactive skill tree">
      {graph.nodes.length === 0 ? (
        <div className="flex min-h-72 items-center justify-center px-5 text-center text-sm text-slate-500">
          No learning concepts are available yet.
        </div>
      ) : (
        <svg
          aria-label="Learning skill tree. Lines show confirmed prerequisites. Select a circle or title to view details."
          className="block"
          height={svgHeight}
          role="group"
          viewBox={`0 0 ${svgWidth} ${svgHeight}`}
          width={svgWidth}
        >
          <g aria-hidden="true" fill="none" stroke="#cbd5e1" strokeWidth="1.5">
            {graph.edges.map((edge) => {
              const from = positionById.get(edge.source);
              const to = positionById.get(edge.target);
              if (!from || !to) return null;
              const startX = from.x + NODE_RADIUS;
              const endX = to.x - NODE_RADIUS;
              const controlX = (startX + endX) / 2;
              return (
                <path
                  key={`${edge.source}-${edge.target}`}
                  d={`M ${startX} ${from.y} C ${controlX} ${from.y}, ${controlX} ${to.y}, ${endX} ${to.y}`}
                />
              );
            })}
          </g>

          {positionedNodes.map(({ node, x, y }) => {
            const style = STATE_STYLE[node.state];
            const isSelected = node.id === selectedConceptId;
            const lines = wrapLabel(node.title);
            return (
              <g
                aria-label={`${node.title}, ${style.label}. Select to view details.`}
                aria-pressed={isSelected}
                className="cursor-pointer outline-none"
                key={node.id}
                onClick={() => onSelectConcept(node.id)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    onSelectConcept(node.id);
                  }
                }}
                role="button"
                tabIndex={0}
              >
                <circle
                  cx={x}
                  cy={y}
                  fill={style.fill}
                  fillOpacity={node.state === "locked" ? 0.85 : 1}
                  r={NODE_RADIUS}
                  stroke={isSelected ? "#0f172a" : style.stroke}
                  strokeWidth={isSelected ? 3 : 1.5}
                />
                <text
                  fill="#334155"
                  fontFamily="Inter, ui-sans-serif, system-ui, sans-serif"
                  fontSize="13"
                  fontWeight={isSelected ? 700 : 500}
                  textAnchor="middle"
                  x={x}
                  y={y + NODE_RADIUS + 24}
                >
                  {lines.map((line, index) => (
                    <tspan key={`${node.id}-line-${index}`} x={x} dy={index === 0 ? 0 : 16}>
                      {line}
                    </tspan>
                  ))}
                </text>
                <title>{`${node.title} · ${style.label}`}</title>
              </g>
            );
          })}
        </svg>
      )}
    </div>
  );
}
