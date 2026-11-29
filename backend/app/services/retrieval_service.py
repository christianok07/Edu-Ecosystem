"""Deterministic, graph-scoped retrieval over persisted lecture slides."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

from app.seed_data import SLIDES
from app.services.concept_recognition import ConceptRecognizer
from app.services.graph_service import ConceptGraph, build_concept_graph


_WORD_RE = re.compile(r"[a-z0-9]+", re.IGNORECASE)
MAX_RETRIEVED_SLIDES = 3
_QUESTION_NOISE = {
    "a", "about", "an", "and", "are", "can", "could", "define", "describe", "does", "explain",
    "for", "give", "help", "how", "i", "in", "is", "it", "mean", "me", "of", "on", "please",
    "show", "tell", "that", "the", "this", "to", "understand", "use", "using", "what", "when",
    "where", "which", "why", "with", "would",
}


def _tokens(text: str) -> set[str]:
    return {token.casefold() for token in _WORD_RE.findall(text)}


def _token_sequence(text: str) -> tuple[str, ...]:
    return tuple(token.casefold() for token in _WORD_RE.findall(text))


def _contains_phrase(text: str, phrase_tokens: tuple[str, ...]) -> bool:
    tokens = _token_sequence(text)
    width = len(phrase_tokens)
    return bool(width) and any(
        tokens[index:index + width] == phrase_tokens
        for index in range(len(tokens) - width + 1)
    )


def _contains_query_evidence(text: str, phrase_tokens: tuple[str, ...]) -> bool:
    """Match the full term or the question's meaningful terms within one sentence."""
    if _contains_phrase(text, phrase_tokens):
        return True
    meaningful = set(phrase_tokens) - _QUESTION_NOISE
    if not meaningful:
        return False
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    max_span = len(meaningful) + 2
    for sentence in sentences:
        sequence = _token_sequence(sentence)
        positions = [index for index, token in enumerate(sequence) if token in meaningful]
        if meaningful <= set(sequence) and positions and max(positions) - min(positions) + 1 <= max_span:
            return True
    return False


class SlideRetrievalService:
    """Search only slides attached to the target concept or its ancestors."""

    def __init__(
        self,
        slides: Iterable[Mapping[str, Any]] = SLIDES,
        graph: ConceptGraph | None = None,
    ) -> None:
        self._slides = tuple(dict(slide) for slide in slides)
        self._graph = graph or build_concept_graph()
        self._recognizer = ConceptRecognizer(self._graph)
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
        has_query = search_term is not None and bool(search_term.strip())
        phrase_tokens = _token_sequence(search_term or "")
        query_tokens = set(phrase_tokens)
        if has_query and not phrase_tokens:
            return {
                "status": "no_matching_material",
                "evidence_status": "no_matching_material",
                "concept_id": concept_id,
                "allowed_concept_ids": [*ancestors, concept_id],
                "slides": [],
                "direct_support_slides": [],
                "context_slides": [],
            }

        direct_support_ids: set[int] = set()
        incidental_slide_ids: set[int] = set()
        if has_query:
            recognized_id, recognition_status = self._recognizer.resolve(search_term)
            recognized_in_scope = (
                recognition_status == "recognized" and recognized_id in allowed_concepts
            )
            for slide in candidates:
                content = str(slide.get("content_md", ""))
                body_supports_query = _contains_query_evidence(content, phrase_tokens)
                if body_supports_query and (
                    len(phrase_tokens) > 1 or recognized_in_scope or _contains_phrase(content, phrase_tokens)
                ):
                    direct_support_ids.add(int(slide["id"]))
                elif query_tokens & _tokens(content):
                    incidental_slide_ids.add(int(slide["id"]))

            if not direct_support_ids:
                return {
                    "status": "no_matching_material",
                    "evidence_status": (
                        "incidental_overlap" if incidental_slide_ids else "no_matching_material"
                    ),
                    "concept_id": concept_id,
                    "allowed_concept_ids": [*ancestors, concept_id],
                    "slides": [],
                    "direct_support_slides": [],
                    "context_slides": [],
                }

        ranked: list[tuple[tuple[int, int, int, int], dict[str, Any], list[str]]] = []
        for slide in candidates:
            concept = str(slide["concept_id"])
            body_lines = str(slide.get("content_md", "")).splitlines()
            body_tokens = _tokens(" ".join(body_lines))
            matched_tokens = query_tokens & body_tokens
            is_direct_support = int(slide["id"]) in direct_support_ids

            # Once a slide directly supports the query, also retain the diagnosed-focus
            # concept as prerequisite context even when it does not repeat the term.
            if has_query and not is_direct_support and concept != focus_concept_id:
                continue

            focus_rank = 2 if concept == focus_concept_id else 1 if concept == concept_id else 0
            distance = ancestors.index(concept) + 1 if concept in ancestors else 0
            relevance = len(matched_tokens) if has_query else 0
            if has_query and is_direct_support:
                rank = (3, relevance, int(concept == concept_id), -distance)
            elif has_query:
                rank = (2 if concept == focus_concept_id else 0, relevance, int(concept == concept_id), -distance)
            else:
                # On a concept-only request, target and diagnosed focus material rank first.
                rank = (focus_rank, relevance, int(concept == concept_id), -distance)

            if is_direct_support:
                excerpt_lines = [
                    line for line in body_lines
                    if _contains_query_evidence(line, phrase_tokens)
                ]
            else:
                excerpt_lines = body_lines
            if not excerpt_lines:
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
            for field in ("document_id", "document_name", "page_number"):
                if slide.get(field) is not None:
                    result[field] = slide[field]
            ranked.append((rank, result, excerpt_lines))

        ranked.sort(key=lambda item: (
            tuple(-value for value in item[0]),
            int(item[1]["slide_number"]),
        ))
        if has_query:
            direct_ranked = [item for item in ranked if int(item[1]["slide_id"]) in direct_support_ids]
            context_ranked = [
                item for item in ranked
                if int(item[1]["slide_id"]) not in direct_support_ids
                and item[1]["concept_id"] == focus_concept_id
            ]
            direct_results = [item[1] for item in direct_ranked[:limit]]
            context_results = [item[1] for item in context_ranked[: max(0, limit - len(direct_results))]]
            results = [*direct_results, *context_results]
        else:
            direct_results = []
            context_results = []
            results = [item[1] for item in ranked[:limit]]
        return {
            "status": "grounded" if results else "no_matching_material",
            "evidence_status": "direct_support" if has_query else "concept_material",
            "concept_id": concept_id,
            "allowed_concept_ids": [*ancestors, concept_id],
            "slides": results,
            "direct_support_slides": direct_results,
            "context_slides": context_results,
        }


def retrieve_slides(
    concept_id: str,
    search_term: str | None = None,
    focus_concept_id: str | None = None,
    limit: int = MAX_RETRIEVED_SLIDES,
) -> dict[str, Any]:
    """Convenience function using the canonical seeded slides and graph."""
    return SlideRetrievalService().retrieve(concept_id, search_term, focus_concept_id, limit)
