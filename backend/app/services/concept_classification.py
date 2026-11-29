"""Conservative deterministic concept assignment for uploaded PDF pages."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from typing import Any

from app.services.graph_service import ConceptGraph


# A short acronym alone is deliberately not evidence for a concept. PDF is also
# the usual file-format abbreviation, so density wording or mathematical context
# must support that classification.
_SIGNALS: dict[str, tuple[tuple[str, int], ...]] = {
    "prob_basics": (
        ("probability axioms", 8), ("probability measure", 7),
        ("probability space", 7), ("classical probability", 8),
        ("geometric probability", 8), ("conditional probability", 8),
        ("finite sample space", 7), ("finite sample spaces", 7),
        ("sample space", 5), ("complement rule", 5),
        ("equally likely", 5), ("disjoint events", 5),
        ("pairwise disjoint", 4), ("event probability", 4),
        ("probability of", 3), ("outcome", 1),
    ),
    "pdf": (
        ("probability density function", 7), ("probability density", 6),
        ("density function", 5), ("density curve", 5),
        ("continuous probability density", 6),
        ("density", 2),
    ),
    "cdf": (
        ("cumulative distribution function", 7), ("cumulative distribution", 6),
        ("cumulative probability", 5), ("cdf", 4),
    ),
    "expected_value": (
        ("expected value", 7), ("probability-weighted average", 6),
        ("weighted average", 4), ("expectation", 5), ("mean", 1),
    ),
    "variance": (
        ("variance", 7), ("standard deviation", 6), ("spread around the mean", 6),
        ("spread", 2), ("deviation", 1),
    ),
}
_FORMULA_SIGNALS: dict[str, tuple[tuple[re.Pattern[str], int], ...]] = {
    "pdf": ((re.compile(r"\bf\s*\(\s*x\s*\)", re.I), 2),),
    "cdf": (
        (re.compile(r"\bf\s*\(\s*x\s*\)\s*=\s*p\s*\(\s*x\s*[<≤]", re.I), 6),
        (re.compile(r"\bp\s*\(\s*x\s*[<≤]", re.I), 2),
    ),
    "expected_value": ((re.compile(r"\be\s*\[\s*x\s*\]", re.I), 6),),
    "variance": (
        (re.compile(r"\bvar\s*\(\s*x\s*\)", re.I), 7),
        (re.compile(r"σ\s*(?:\^\s*2|²)", re.I), 4),
    ),
}
_CONTINUATION_RE = re.compile(
    r"\b(?:continued|continuation|therefore|thus|from above|as shown above|using this result|result above)\b",
    re.I,
)
_PREVIOUS_CONTEXT_RE = re.compile(
    r"\b(?:from above|as shown above|result above|previous page|preceding page)\b", re.I
)
_NEXT_CONTEXT_RE = re.compile(
    r"\b(?:next page|following page|on the next page|shown below)\b", re.I
)
_TITLE_SUFFIX_RE = re.compile(r"\s*\([^)]*\)\s*$")
_MIN_CONFIDENCE = 5
SUPPORTED_PAGE_CONCEPT_IDS = frozenset(_SIGNALS)


class PageConceptClassifier:
    """Classify each page to an existing graph node, falling back when uncertain."""

    def __init__(self, graph: ConceptGraph) -> None:
        self.graph = graph
        # PDF page classification remains scoped to the original course concepts;
        # uploaded curriculum nodes are learning milestones, not page labels.
        self._concept_ids = set(SUPPORTED_PAGE_CONCEPT_IDS).intersection(graph.graph.nodes)

    def classify_pages(self, pages: Sequence[Any], fallback_concept_id: str) -> list[str]:
        """Return one valid graph concept ID per page, preserving source page order."""
        if fallback_concept_id not in self._concept_ids:
            raise ValueError("Fallback concept is not in the supported concept graph")

        direct = [self._direct_match(self._page_text(page)) for page in pages]
        result: list[str] = []
        for index, page in enumerate(pages):
            concept_id = direct[index]
            if concept_id is None and self._is_continuation(self._page_text(page)):
                concept_id = self._neighboring_topic(index, pages, direct)
            result.append(concept_id or fallback_concept_id)
        return result

    @staticmethod
    def _page_text(page: Any) -> str:
        return str(page.text if hasattr(page, "text") else page.get("text", ""))

    def _direct_match(self, text: str) -> str | None:
        searchable = " ".join(text.casefold().split())
        if not searchable:
            return None
        scores: Counter[str] = Counter()
        for concept_id in self._concept_ids:
            title = str(self.graph.graph.nodes[concept_id].get("title", ""))
            title_phrase = _TITLE_SUFFIX_RE.sub("", title).casefold()
            if title_phrase and self._contains_phrase(searchable, title_phrase):
                scores[concept_id] += 6
            for phrase, weight in _SIGNALS.get(concept_id, ()):
                if self._contains_phrase(searchable, phrase):
                    scores[concept_id] += weight
            for pattern, weight in _FORMULA_SIGNALS.get(concept_id, ()):
                if pattern.search(text):
                    scores[concept_id] += weight

        if not scores:
            return None
        ranked = sorted(scores.items(), key=lambda entry: (-entry[1], entry[0]))
        best_id, best_score = ranked[0]
        runner_up = ranked[1][1] if len(ranked) > 1 else 0
        if best_score < _MIN_CONFIDENCE or best_score - runner_up < 2:
            return None
        return best_id

    @staticmethod
    def _contains_phrase(text: str, phrase: str) -> bool:
        words = re.findall(r"[a-z0-9]+", phrase.casefold())
        pattern = r"(?<![a-z0-9])" + r"[\W_]+".join(map(re.escape, words)) + r"(?![a-z0-9])"
        return re.search(pattern, text) is not None

    @classmethod
    def _neighboring_topic(
        cls,
        index: int,
        pages: Sequence[Any],
        direct: list[str | None],
    ) -> str | None:
        """Use a nearby strong page label across a short run of continuations."""
        text = cls._page_text(pages[index])
        if _PREVIOUS_CONTEXT_RE.search(text):
            directions = (-1,)
        elif _NEXT_CONTEXT_RE.search(text):
            directions = (1,)
        else:
            directions = (-1, 1)

        candidates: list[tuple[int, str]] = []
        for direction in directions:
            for distance in (1, 2):
                neighbor = index + direction * distance
                if not 0 <= neighbor < len(pages):
                    break
                intervening = range(min(index, neighbor) + 1, max(index, neighbor))
                if any(
                    direct[position] is not None
                    or not cls._is_continuation(cls._page_text(pages[position]))
                    for position in intervening
                ):
                    break
                if direct[neighbor] is not None:
                    candidates.append((distance, direct[neighbor]))
                    break

        if not candidates:
            return None
        nearest = min(distance for distance, _ in candidates)
        nearest_topics = {topic for distance, topic in candidates if distance == nearest}
        return next(iter(nearest_topics)) if len(nearest_topics) == 1 else None

    @staticmethod
    def _is_continuation(text: str) -> bool:
        stripped = text.strip()
        if not stripped:
            return False
        return (
            _CONTINUATION_RE.search(stripped) is not None
            or (
                len(stripped) <= 180
                and len(stripped.split()) >= 3
                and not re.search(r"[.!?]\s*$", stripped)
            )
        )
