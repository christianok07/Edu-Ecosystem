from types import SimpleNamespace

from app.services.concept_classification import PageConceptClassifier
from app.services.graph_service import build_concept_graph


def _pages(*texts: str):
    return [SimpleNamespace(page_number=index, text=text) for index, text in enumerate(texts, 1)]


def test_mixed_topic_pages_are_classified_independently():
    classifier = PageConceptClassifier(build_concept_graph())
    pages = _pages(
        "A probability density function describes a continuous random variable.",
        "The cumulative distribution function F(x) gives probability up to x.",
        "Expected Value is a probability-weighted average of outcomes.",
        "Variance measures spread around the mean; Var(X) is its formula.",
    )

    assert classifier.classify_pages(pages, "prob_basics") == [
        "pdf", "cdf", "expected_value", "variance"
    ]


def test_pdf_abbreviation_and_ambiguous_page_fall_back_to_lecturer_concept():
    classifier = PageConceptClassifier(build_concept_graph())
    pages = _pages(
        "Download the PDF file for the lecture.",
        "This page contains definitions and examples.",
    )

    assert classifier.classify_pages(pages, "expected_value") == [
        "expected_value", "expected_value"
    ]


def test_probability_alone_does_not_classify_as_density_function():
    classifier = PageConceptClassifier(build_concept_graph())
    assert classifier.classify_pages(
        _pages("Probability is studied in this course."), "variance"
    ) == ["variance"]


def test_week_one_probability_pages_18_28_and_34_override_pdf_fallback():
    classifier = PageConceptClassifier(build_concept_graph())
    pages = [
        SimpleNamespace(
            page_number=18,
            text=(
                "Probability Events A1, A2 are disjoint. Probability (measure) is a function "
                "P satisfying P(Ω) = 1. The triple (Ω, F, P) is a probability space."
            ),
        ),
        SimpleNamespace(
            page_number=28,
            text=(
                "Classical probability. Let Ω be a non-empty finite set. For each A subset Ω, "
                "define P(A) as the size of A divided by the size of Ω."
            ),
        ),
        SimpleNamespace(
            page_number=34,
            text=(
                "Geometric probability. For each measurable A subset Ω, define P(A) as "
                "Vol(A) divided by Vol(Ω)."
            ),
        ),
    ]

    assert [page.page_number for page in pages] == [18, 28, 34]
    assert classifier.classify_pages(pages, "pdf") == [
        "prob_basics", "prob_basics", "prob_basics"
    ]


def test_probability_basics_recognizes_axioms_and_conditional_probability():
    classifier = PageConceptClassifier(build_concept_graph())
    pages = _pages(
        "The probability axioms define a probability measure on a sample space.",
        "Conditional probability is computed for events A given B.",
    )
    assert classifier.classify_pages(pages, "pdf") == ["prob_basics", "prob_basics"]


def test_continuation_page_uses_adjacent_page_classification():
    classifier = PageConceptClassifier(build_concept_graph())
    pages = _pages(
        "A probability density function integrates to one over the full range.",
        "Using the result above, integrate between the two specified values",
        "The cumulative distribution function records accumulated probability.",
    )

    assert classifier.classify_pages(pages, "expected_value") == [
        "pdf", "pdf", "cdf"
    ]


def test_continuation_chain_inherits_nearby_strong_topic():
    classifier = PageConceptClassifier(build_concept_graph())
    pages = _pages(
        "Classical probability assigns equal likelihood to outcomes in a finite sample space.",
        "As shown above, apply the same argument to the next collection of events",
        "Continuing the argument, add the probabilities for disjoint sets",
    )
    assert classifier.classify_pages(pages, "pdf") == [
        "prob_basics", "prob_basics", "prob_basics"
    ]


def test_blank_page_keeps_fallback_instead_of_inheriting_neighbor():
    classifier = PageConceptClassifier(build_concept_graph())
    assert classifier.classify_pages(
        _pages("A probability density function integrates to one.", ""), "cdf"
    ) == ["pdf", "cdf"]


def test_classifier_never_returns_unknown_concept_ids():
    classifier = PageConceptClassifier(build_concept_graph())
    assert classifier.classify_pages(_pages("Quantum entanglement."), "variance") == ["variance"]
