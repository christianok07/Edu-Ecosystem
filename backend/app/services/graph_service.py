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
        for concept_id, attributes in self.graph.nodes(data=True):
            score = mastery.get(concept_id)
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
            })
        edges = [
            {"source": source, "target": target}
            for source, target in sorted(self.graph.edges())
        ]
        return {"threshold": MASTERY_THRESHOLD, "nodes": nodes, "edges": edges}


def build_concept_graph() -> ConceptGraph:
    """Create the canonical seeded graph."""
    return ConceptGraph()
