"""Provider-independent, evidence-bound bridge explanations."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol, Any

from app.seed_data import SLIDES
from app.services.graph_service import ConceptGraph, build_concept_graph
from app.services.retrieval_service import SlideRetrievalService


@dataclass(frozen=True)
class BridgeContext:
    student_id: str
    target_concept_id: str
    focus_concept_id: str
    query: str | None
    slides: tuple[Mapping[str, Any], ...]
    focus_title: str
    target_title: str
    original_topic_title: str
    highlight_relationship: str


class BridgeProvider(Protocol):
    """Interface for an optional LLM provider or deterministic fallback."""

    name: str

    def generate(self, context: BridgeContext) -> str: ...


class DeterministicBridgeProvider:
    """Create a repeatable response using only retrieved slide text and graph links."""

    name = "deterministic"

    def generate(self, context: BridgeContext) -> str:
        first_excerpt = str(context.slides[0]["excerpt"])
        context_note = ""
        if context.highlight_relationship == "mentioned_non_prerequisite":
            context_note = (
                f"**Slide context:** {context.target_title} is mentioned on the slide, but it is not a "
                f"prerequisite of the slide's main topic, {context.original_topic_title}. "
                "This explanation follows the highlighted concept and its own prerequisites.\n\n"
            )
        if context.focus_concept_id != context.target_concept_id:
            bridge = (
                f"**Prerequisite bridge:** {context.focus_title} is a prerequisite for "
                f"{context.target_title}. In simple terms, the supplied lecture material says: {first_excerpt}"
            )
        else:
            bridge = f"**In simple terms:** The supplied lecture material explains {context.target_title}: {first_excerpt}"

        example = next((
            line.strip()
            for slide in context.slides
            for line in str(slide["excerpt"]).splitlines()
            if re.search(r"\bexample\b", line, re.IGNORECASE)
        ), None)
        if example:
            bridge += f"\n\n**Worked example from the slides:** {example}"

        if context.focus_concept_id != context.target_concept_id:
            check = f"**Check your understanding:** How does {context.focus_title} help build toward {context.target_title}?"
        else:
            check = f"**Check your understanding:** What is one main idea about {context.target_title} in the supplied slide?"
        return f"{context_note}{bridge}\n\n{check}"


class BridgeExplanationService:
    """Retrieve evidence, invoke a provider, and attach only verified citations."""

    def __init__(
        self,
        retrieval: SlideRetrievalService | None = None,
        provider: BridgeProvider | None = None,
        graph: ConceptGraph | None = None,
        source_slides: Sequence[Mapping[str, Any]] = SLIDES,
    ) -> None:
        self.graph = graph or build_concept_graph()
        self.retrieval = retrieval or SlideRetrievalService(source_slides, self.graph)
        self.provider = provider or DeterministicBridgeProvider()
        self.fallback = DeterministicBridgeProvider()
        self._source_by_id = {int(slide["id"]): dict(slide) for slide in source_slides}

    def explain(
        self,
        student_id: str,
        target_concept_id: str,
        highlighted_term: str | None = None,
        question: str | None = None,
        focus_concept_id: str | None = None,
        retrieved_material: Mapping[str, Any] | None = None,
        original_topic_concept_id: str | None = None,
        highlight_relationship: str = "not_provided",
    ) -> dict[str, Any]:
        query = highlighted_term or question
        if retrieved_material is None:
            retrieved_material = self.retrieval.retrieve(
                target_concept_id,
                search_term=query,
                focus_concept_id=focus_concept_id,
            )
        else:
            self._validate_material(target_concept_id, retrieved_material)

        raw_slides = tuple(retrieved_material.get("slides", ()))
        if not raw_slides:
            return {
                "grounded_status": "no_matching_material",
                "explanation_md": "The supplied module slides do not contain enough material to support this request.",
                "citations": [],
            }

        verified_slides = tuple(self._verified_slide(slide) for slide in raw_slides[:3])
        focus = focus_concept_id or target_concept_id
        target_attrs = self.graph.graph.nodes[target_concept_id]
        focus_attrs = self.graph.graph.nodes[focus]
        original_topic_id = original_topic_concept_id or target_concept_id
        if original_topic_id not in self.graph.graph:
            raise KeyError(f"Unknown concept: {original_topic_id}")
        original_attrs = self.graph.graph.nodes[original_topic_id]
        context = BridgeContext(
            student_id=student_id,
            target_concept_id=target_concept_id,
            focus_concept_id=focus,
            query=query,
            slides=verified_slides,
            focus_title=focus_attrs.get("title", focus),
            target_title=target_attrs.get("title", target_concept_id),
            original_topic_title=original_attrs.get("title", original_topic_id),
            highlight_relationship=highlight_relationship,
        )
        if highlight_relationship == "mentioned_non_prerequisite":
            # Deterministic wording prevents a provider from asserting a false prerequisite link.
            explanation = self.fallback.generate(context)
        else:
            try:
                explanation = self.provider.generate(context)
                if not isinstance(explanation, str) or not explanation.strip():
                    raise ValueError("Bridge provider returned an empty response")
            except Exception:
                explanation = self.fallback.generate(context)

        citations = [
            {
                "slide_id": int(slide["slide_id"]),
                "slide_number": int(slide["slide_number"]),
                "title": str(slide["title"]),
                "excerpt": str(slide["excerpt"]),
            }
            for slide in verified_slides
        ]
        return {
            "grounded_status": "grounded",
            "explanation_md": explanation,
            "citations": citations,
        }

    def _validate_material(self, target_concept_id: str, material: Mapping[str, Any]) -> None:
        if target_concept_id not in self.graph.graph:
            raise KeyError(f"Unknown concept: {target_concept_id}")
        allowed = {target_concept_id, *self.graph.prerequisite_ancestors(target_concept_id)}
        declared_scope = set(material.get("allowed_concept_ids", allowed))
        if not declared_scope <= allowed:
            raise ValueError("Retrieved material contains concepts outside the prerequisite scope")
        if len(material.get("slides", ())) > 3:
            raise ValueError("Retrieved material exceeds the three-slide contract limit")
        for slide in material.get("slides", ()):
            source = self._source_by_id.get(int(slide["slide_id"]))
            if (
                source is None
                or slide.get("concept_id") not in allowed
                or slide.get("concept_id") != source.get("concept_id")
            ):
                raise ValueError("Retrieved material contains an unknown or out-of-scope slide")
            if (
                slide.get("slide_number") != source.get("slide_number")
                or slide.get("title") != source.get("title")
                or not self._excerpt_is_verbatim(slide.get("excerpt"), str(source.get("content_md", "")))
            ):
                raise ValueError("Retrieved slide reference or excerpt does not match seeded material")

    def _verified_slide(self, slide: Mapping[str, Any]) -> Mapping[str, Any]:
        source = self._source_by_id.get(int(slide["slide_id"]))
        if source is None:
            raise ValueError("Retrieved material references an unknown slide")
        if (
            slide.get("slide_number") != source.get("slide_number")
            or slide.get("title") != source.get("title")
            or slide.get("concept_id") != source.get("concept_id")
            or not self._excerpt_is_verbatim(slide.get("excerpt"), str(source.get("content_md", "")))
        ):
            raise ValueError("Retrieved material failed source verification")
        return dict(slide)

    @staticmethod
    def _excerpt_is_verbatim(excerpt: Any, content: str) -> bool:
        source_lines = set(content.splitlines())
        excerpt_lines = str(excerpt).splitlines()
        return bool(excerpt_lines) and all(line in source_lines for line in excerpt_lines)
