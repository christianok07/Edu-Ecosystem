"""Concept prerequisite graph and mastery-derived skill-tree state."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import networkx as nx

from app.config import MASTERY_THRESHOLD


CONCEPTS: tuple[dict[str, Any], ...] = (
    {"id": "prob_basics", "title": "Probability Basics", "summary": "Events, outcomes, and probability.", "xp_reward": 60, "tree_x": 0.1, "tree_y": 0.5},
    {"id": "pdf", "title": "Probability Density Function (PDF)", "summary": "A density representation for continuous probability.", "xp_reward": 60, "tree_x": 0.32, "tree_y": 0.28},
    {"id": "cdf", "title": "Cumulative Distribution Function (CDF)", "summary": "Accumulated probability up to a value.", "xp_reward": 60, "tree_x": 0.54, "tree_y": 0.18},
    {"id": "expected_value", "title": "Expected Value", "summary": "The probability-weighted average of possible values.", "xp_reward": 60, "tree_x": 0.54, "tree_y": 0.68},
    {"id": "variance", "title": "Variance", "summary": "A measure of spread around the expected value.", "xp_reward": 60, "tree_x": 0.8, "tree_y": 0.68},
)

PREREQUISITE_EDGES: tuple[tuple[str, str], ...] = (
    ("prob_basics", "pdf"),
    ("pdf", "cdf"),
    ("prob_basics", "expected_value"),
    ("pdf", "expected_value"),
    ("expected_value", "variance"),
)


class ConceptGraph:
    """NetworkX DAG where each edge points from prerequisite to dependent."""

    def __init__(
        self,
        concepts: tuple[dict[str, Any], ...] | list[dict[str, Any]] = CONCEPTS,
        edges: tuple[tuple[str, str], ...] | list[tuple[str, str]] = PREREQUISITE_EDGES,
    ) -> None:
        self.graph = nx.DiGraph()
        concept_ids = {concept["id"] for concept in concepts}
        for concept in concepts:
            self.graph.add_node(concept["id"], **{key: value for key, value in concept.items() if key != "id"})
        unknown_endpoints = {
            endpoint
            for edge in edges
            for endpoint in edge
            if endpoint not in concept_ids
        }
        if unknown_endpoints:
            raise ValueError(f"Edges reference undefined concepts: {sorted(unknown_endpoints)}")
        self.graph.add_edges_from(edges)
        if not nx.is_directed_acyclic_graph(self.graph):
            raise ValueError("Concept prerequisite graph must be a directed acyclic graph")
        self.suggested_edges: list[dict[str, Any]] = []

    def load_uploaded_curriculum(
        self,
        concepts: list[Mapping[str, Any]],
        confirmed_edges: list[Mapping[str, Any]],
        suggested_edges: list[Mapping[str, Any]],
    ) -> None:
        """Replace document-backed nodes and relationships without touching seeded graph data."""
        uploaded_ids = [
            concept_id for concept_id, attributes in self.graph.nodes(data=True)
            if attributes.get("source_type") == "uploaded"
        ]
        self.graph.remove_nodes_from(uploaded_ids)
        for concept in concepts:
            concept_id = str(concept["id"])
            if concept_id in self.graph:
                raise ValueError(f"Uploaded concept collides with a seeded concept: {concept_id}")
            attributes = {key: value for key, value in concept.items() if key != "id"}
            attributes["source_type"] = "uploaded"
            self.graph.add_node(concept_id, **attributes)

        for edge in confirmed_edges:
            prerequisite_id = str(edge["prerequisite_id"])
            dependent_id = str(edge["dependent_id"])
            if prerequisite_id == dependent_id or prerequisite_id not in self.graph or dependent_id not in self.graph:
                raise ValueError("Uploaded prerequisite relationship has invalid endpoints")
            if nx.has_path(self.graph, dependent_id, prerequisite_id):
                raise ValueError("Uploaded prerequisite relationships must remain acyclic")
            self.graph.add_edge(prerequisite_id, dependent_id)
        if not nx.is_directed_acyclic_graph(self.graph):
            raise ValueError("Concept prerequisite graph must be a directed acyclic graph")
        self.suggested_edges = [
            {
                "edge_id": int(edge["edge_id"]),
                "source": str(edge["prerequisite_id"]),
                "target": str(edge["dependent_id"]),
                "source_type": str(edge["source"]),
                "evidence": str(edge["evidence"]),
            }
            for edge in suggested_edges
            if edge["prerequisite_id"] in self.graph and edge["dependent_id"] in self.graph
        ]

    def _require_concept(self, concept_id: str) -> None:
        if concept_id not in self.graph:
            raise KeyError(f"Unknown concept: {concept_id}")

    def direct_prerequisites(self, concept_id: str) -> list[str]:
        self._require_concept(concept_id)
        return sorted(self.graph.predecessors(concept_id))

    def prerequisite_ancestors(self, concept_id: str) -> list[str]:
        """Return all prerequisite ancestors in deterministic topological order."""
        self._require_concept(concept_id)
        ancestors = nx.ancestors(self.graph, concept_id)
        return [node for node in nx.lexicographical_topological_sort(self.graph) if node in ancestors]

    def descendants(self, concept_id: str) -> list[str]:
        """Return all dependent concepts in deterministic topological order."""
        self._require_concept(concept_id)
        descendants = nx.descendants(self.graph, concept_id)
        return [node for node in nx.lexicographical_topological_sort(self.graph) if node in descendants]

    def is_unlockable(
        self,
        concept_id: str,
        mastery: Mapping[str, float | None],
        threshold: float = MASTERY_THRESHOLD,
    ) -> bool:
        """Whether a non-mastered node's direct prerequisites meet the threshold."""
        self._require_concept(concept_id)
        if mastery.get(concept_id) is not None and mastery[concept_id] >= threshold:
            return False
        return all(
            mastery.get(prerequisite) is not None and mastery[prerequisite] >= threshold
            for prerequisite in self.graph.predecessors(concept_id)
        )

    def skill_tree(self, mastery: Mapping[str, float | None] | None = None) -> dict[str, Any]:
        """Return the graph payload shape required by GET /api/concepts/graph."""
        mastery = mastery or {}
        nodes = []
        topological = list(nx.lexicographical_topological_sort(self.graph))
        depth: dict[str, int] = {}
        for concept_id in topological:
            parents = list(self.graph.predecessors(concept_id))
            depth[concept_id] = max((depth[parent] + 1 for parent in parents), default=0)
        by_layer: dict[int, list[str]] = {}
        for concept_id in topological:
            by_layer.setdefault(depth[concept_id], []).append(concept_id)
        max_layer = max(by_layer, default=0)
        positions: dict[str, tuple[float, float]] = {}
        for layer, concept_ids in by_layer.items():
            x = 0.08 + 0.84 * layer / max_layer if max_layer else 0.5
            for index, concept_id in enumerate(concept_ids):
                positions[concept_id] = (x, (index + 1) / (len(concept_ids) + 1))
        for concept_id, attributes in self.graph.nodes(data=True):
            score = mastery.get(concept_id)
            if score is None and attributes.get("source_type") == "uploaded":
                score = 0.0
            if score is not None and score >= MASTERY_THRESHOLD:
                state = "mastered"
            elif self.is_unlockable(concept_id, mastery):
                state = "in_progress" if score is not None and score > 0 else "unlocked"
            else:
                state = "locked"
            nodes.append({
                "id": concept_id,
                **attributes,
                "mastery": score,
                "state": state,
                "tree_x": positions[concept_id][0],
                "tree_y": positions[concept_id][1],
            })
        edges = [
            {"source": source, "target": target}
            for source, target in sorted(self.graph.edges())
        ]
        response = {"threshold": MASTERY_THRESHOLD, "nodes": nodes, "edges": edges}
        if self.suggested_edges:
            response["suggested_edges"] = list(self.suggested_edges)
        return response


def build_concept_graph() -> ConceptGraph:
    """Create the canonical seeded graph."""
    return ConceptGraph()
