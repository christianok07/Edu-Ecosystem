"""Exact, deterministic mapping from highlighted text to seeded concepts."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

from app.services.graph_service import ConceptGraph


_TOKEN_RE = re.compile(r"[a-z0-9]+", re.IGNORECASE)

DEFAULT_ALIASES: dict[str, tuple[str, ...]] = {
    "prob_basics": ("probability basics",),
    "pdf": ("pdfs", "probability density function", "probability density"),
    "cdf": ("cdfs", "cumulative distribution function", "cumulative distribution"),
    "expected_value": ("expected value", "expectation"),
    "variance": ("variance",),
}


def normalize_term(value: str) -> str:
    """Normalize case, punctuation and whitespace while retaining whole tokens."""
    return " ".join(token.casefold() for token in _TOKEN_RE.findall(value))


class ConceptRecognizer:
    """Recognize only exact IDs, names, or configured aliases; ambiguous aliases fail closed."""

    def __init__(
        self,
        graph: ConceptGraph,
        aliases: Mapping[str, Iterable[str]] | None = None,
    ) -> None:
        self.graph = graph
        alias_map: dict[str, set[str]] = defaultdict(set)
        configured = DEFAULT_ALIASES if aliases is None else aliases
        self._labels_by_concept: dict[str, set[str]] = {}
        for concept_id, attributes in graph.graph.nodes(data=True):
            labels = [concept_id, str(attributes.get("title", concept_id))]
            labels.extend(configured.get(concept_id, ()))
            self._labels_by_concept[concept_id] = set(labels)
            for label in labels:
                normalized = normalize_term(str(label))
                if normalized:
                    alias_map[normalized].add(concept_id)
        self._alias_map = dict(alias_map)

    def resolve(self, highlighted_term: str | None) -> tuple[str | None, str]:
        if highlighted_term is None or not normalize_term(highlighted_term):
            return None, "unknown"
        candidates = self._alias_map.get(normalize_term(highlighted_term), set())
        if not candidates:
            return None, "unknown"
        if len(candidates) != 1:
            return None, "ambiguous"
        return next(iter(candidates)), "recognized"

    def is_mentioned(self, concept_id: str, material: Mapping[str, Any]) -> bool:
        """Check whole-token alias mentions in one slide, never arbitrary substrings."""
        labels = self._labels_by_concept[concept_id]
        text_parts = [
            str(material.get("title", "")),
            str(material.get("content_md", "")),
            *(str(term) for term in material.get("key_terms", ())),
        ]
        normalized_text = f" {normalize_term(' '.join(text_parts))} "
        return any(
            f" {normalize_term(label)} " in normalized_text
            for label in labels
            if normalize_term(label)
        )
