import Phaser from "phaser";
import type { ConceptGraphResponse, GraphNode } from "../types/api";

const STATE_COLORS: Record<GraphNode["state"], number> = {
  mastered: 0x059669,
  in_progress: 0x0284c7,
  unlocked: 0x4f46e5,
  locked: 0x64748b,
};

const NODE_LABELS: Record<string, string> = {
  prob_basics: "P",
  pdf: "PDF",
  cdf: "CDF",
  expected_value: "E[X]",
  variance: "Var",
};

export class SkillTreeScene extends Phaser.Scene {
  private graphData: ConceptGraphResponse | null = null;
  private onConceptSelect: ((conceptId: string) => void) | null = null;

  constructor() {
    super({ key: "SkillTreeScene" });
  }

  create(): void {
    this.scale.on(Phaser.Scale.Events.RESIZE, this.drawGraph, this);
    this.drawGraph();
  }

  setGraph(graph: ConceptGraphResponse, onSelect: (conceptId: string) => void): void {
    this.graphData = graph;
    this.onConceptSelect = onSelect;
    this.drawGraph();
  }

  private drawGraph(): void {
    if (!this.sys.isActive()) return;
    this.children.removeAll(true);
    if (!this.graphData) return;

    const width = Math.max(this.scale.width, 320);
    const height = Math.max(this.scale.height, 300);
    const marginX = 58;
    const marginY = 58;
    const usableWidth = width - marginX * 2;
    const usableHeight = height - marginY * 2;
    const points = new Map(
      this.graphData.nodes.map((node) => [node.id, {
        x: marginX + node.tree_x * usableWidth,
        y: marginY + node.tree_y * usableHeight,
      }])
    );

    const edges = this.add.graphics();
    for (const edge of this.graphData.edges) {
      const from = points.get(edge.source);
      const to = points.get(edge.target);
      const source = this.graphData.nodes.find((node) => node.id === edge.source);
      if (!from || !to) continue;
      const edgeColor = source?.state === "mastered" ? 0x34d399 : 0xcbd5e1;
      edges.lineStyle(3, edgeColor, 0.95);
      edges.lineBetween(from.x, from.y, to.x, to.y);
      edges.fillStyle(edgeColor, 1);
      edges.fillTriangle(to.x - 5, to.y - 8, to.x + 5, to.y - 8, to.x, to.y);
    }

    for (const node of this.graphData.nodes) {
      const point = points.get(node.id);
      if (!point) continue;
      const color = STATE_COLORS[node.state];
      const circle = this.add.circle(point.x, point.y, 29, color, node.state === "locked" ? 0.55 : 1);
      circle.setStrokeStyle(3, node.state === "locked" ? 0x94a3b8 : 0xffffff, 1);
      circle.setInteractive({ useHandCursor: true });
      circle.on("pointerdown", () => this.onConceptSelect?.(node.id));
      circle.on("pointerover", () => circle.setScale(1.08));
      circle.on("pointerout", () => circle.setScale(1));
      this.add.text(point.x, point.y, NODE_LABELS[node.id] ?? node.id, {
        fontFamily: "Inter, system-ui, sans-serif",
        fontSize: "13px",
        fontStyle: "bold",
        color: "#ffffff",
      }).setOrigin(0.5);
      this.add.text(point.x, point.y + 42, node.title, {
        fontFamily: "Inter, system-ui, sans-serif",
        fontSize: "11px",
        color: "#334155",
        align: "center",
        wordWrap: { width: Math.min(135, width / 5) },
      }).setOrigin(0.5, 0);
    }
  }
}
