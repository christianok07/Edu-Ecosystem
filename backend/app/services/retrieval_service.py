"""Deterministic, graph-scoped retrieval over seeded lecture slides."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

from app.seed_data import SLIDES
from app.services.graph_service import ConceptGraph, build_concept_graph


_WORD_RE = re.compile(r"[a-z0-9]+", re.IGNORECASE)
MAX_RETRIEVED_SLIDES = 3


def _tokens(text: str) -> set[str]:
    return {token.casefold() for token in _WORD_RE.findall(text)}


class SlideRetrievalService:
    """Search only slides attached to the target concept or its ancestors."""

    def __init__(
        self,
        slides: Iterable[Mapping[str, Any]] = SLIDES,
        graph: ConceptGraph | None = None,
    ) -> None:
        self._slides = tuple(dict(slide) for slide in slides)
        self._graph = graph or build_concept_graph()
        for slide in self._slides:
            if slide.get("concept_id") not in self._graph.graph:
                raise ValueError(f"Slide {slide.get('id')} references an unknown concept")

    def retrieve(
        self,
        concept_id: str,
        search_term: str | None = None,
        focus_concept_id: str | None = None,
        limit: int = MAX_RETRIEVED_SLIDES,
    ) -> dict[str, Any]:
        """Return matching source slides and verbatim excerpts, capped at three."""
        if concept_id not in self._graph.graph:
            raise KeyError(f"Unknown concept: {concept_id}")
        if not 1 <= limit <= MAX_RETRIEVED_SLIDES:
            raise ValueError(f"limit must be between 1 and {MAX_RETRIEVED_SLIDES}")

        ancestors = self._graph.prerequisite_ancestors(concept_id)
        allowed_concepts = {concept_id, *ancestors}
        if focus_concept_id is not None and focus_concept_id not in allowed_concepts:
            raise ValueError("focus_concept_id must be the target concept or one of its prerequisites")

        candidates = [
            slide for slide in self._slides
            if slide["concept_id"] in allowed_concepts
        ]
        query_tokens = _tokens(search_term or "")
        if query_tokens and not any(
            query_tokens & _tokens(str(slide.get("content_md", "")))
            for slide in candidates
        ):
            return {
                "status": "no_matching_material",
                "concept_id": concept_id,
                "allowed_concept_ids": [*ancestors, concept_id],
                "slides": [],
            }

        ranked: list[tuple[tuple[int, int, int, int], dict[str, Any], list[str]]] = []
        for slide in candidates:
            concept = str(slide["concept_id"])
            body_lines = str(slide.get("content_md", "")).splitlines()
            body_tokens = _tokens(" ".join(body_lines))
            matched_tokens = query_tokens & body_tokens

            # Keep diagnosed-focus material even when the highlighted term appears only
            # on the investigated concept's slide; it is still prerequisite evidence.
            if query_tokens and not matched_tokens and (
                concept != focus_concept_id or focus_concept_id == concept_id
            ):
                continue

            focus_rank = 2 if concept == focus_concept_id else 1 if concept == concept_id else 0
            distance = ancestors.index(concept) + 1 if concept in ancestors else 0
            # On a concept-only request, target and explicitly diagnosed focus material
            # rank first, followed by nearer prerequisite material.
            relevance = len(matched_tokens) if query_tokens else 0
            rank = (focus_rank, relevance, int(concept == concept_id), distance)

            if query_tokens and matched_tokens:
                excerpt_lines = [
                    line for line in body_lines
                    if _tokens(line) & matched_tokens
                ]
            else:
                excerpt_lines = body_lines
            excerpt = "\n".join(excerpt_lines).strip()
            if not excerpt:
                continue

            result = {
                "slide_id": slide["id"],
                "slide_number": slide["slide_number"],
                "concept_id": concept,
                "title": slide["title"],
                "excerpt": excerpt,
                "content_md": slide["content_md"],
            }
            ranked.append((rank, result, excerpt_lines))

        ranked.sort(key=lambda item: (
            tuple(-value for value in item[0]),
            int(item[1]["slide_number"]),
        ))
        results = [item[1] for item in ranked[:limit]]
        return {
            "status": "grounded" if results else "no_matching_material",
            "concept_id": concept_id,
            "allowed_concept_ids": [*ancestors, concept_id],
            "slides": results,
        }


def retrieve_slides(
    concept_id: str,
    search_term: str | None = None,
    focus_concept_id: str | None = None,
    limit: int = MAX_RETRIEVED_SLIDES,
) -> dict[str, Any]:
    """Convenience function using the canonical seeded slides and graph."""
    return SlideRetrievalService().retrieve(concept_id, search_term, focus_concept_id, limit)
