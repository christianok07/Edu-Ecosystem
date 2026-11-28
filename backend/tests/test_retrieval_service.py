import pytest

from app.seed_data import SLIDES
from app.services.graph_service import ConceptGraph
from app.services.retrieval_service import SlideRetrievalService


@pytest.fixture
def retrieval() -> SlideRetrievalService:
    return SlideRetrievalService()


def test_seed_contains_two_authored_slides_per_concept() -> None:
    assert len(SLIDES) == 10
    assert {concept: sum(s["concept_id"] == concept for s in SLIDES) for concept in {
        "prob_basics", "pdf", "cdf", "expected_value", "variance"
    }} == {
        "prob_basics": 2, "pdf": 2, "cdf": 2, "expected_value": 2, "variance": 2
    }


def test_retrieves_term_from_target_and_prerequisite_slides(retrieval: SlideRetrievalService) -> None:
    result = retrieval.retrieve("cdf", search_term="PDF")
    assert result["status"] == "grounded"
    assert result["slides"]
    assert all(slide["concept_id"] in {"cdf", "pdf", "prob_basics"} for slide in result["slides"])
    assert any(slide["concept_id"] == "pdf" for slide in result["slides"])
    assert all("PDF" in slide["content_md"] for slide in result["slides"])


def test_retrieval_excludes_downstream_and_unrelated_concepts(retrieval: SlideRetrievalService) -> None:
    result = retrieval.retrieve("pdf", search_term="variance")
    assert result["status"] == "no_matching_material"
    assert result["slides"] == []
    assert "cdf" not in result["allowed_concept_ids"]
    assert "variance" not in result["allowed_concept_ids"]


def test_concept_request_includes_selected_topic_and_prerequisite_content(retrieval: SlideRetrievalService) -> None:
    result = retrieval.retrieve("expected_value", focus_concept_id="pdf")
    assert len(result["slides"]) <= 3
    assert result["slides"][0]["concept_id"] == "pdf"
    assert {slide["concept_id"] for slide in result["slides"]} & {"expected_value", "pdf"}


def test_highlight_query_keeps_diagnosed_prerequisite_evidence(retrieval: SlideRetrievalService) -> None:
    result = retrieval.retrieve("cdf", search_term="CDF", focus_concept_id="pdf")
    assert result["status"] == "grounded"
    assert result["slides"][0]["concept_id"] == "cdf"
    assert {slide["concept_id"] for slide in result["slides"]} <= {"prob_basics", "pdf", "cdf"}
    assert result["direct_support_slides"]
    assert all(slide["concept_id"] == "cdf" for slide in result["direct_support_slides"])
    assert result["context_slides"]
    assert all(slide["concept_id"] == "pdf" for slide in result["context_slides"])


def test_highlight_query_with_no_support_stays_unsubstantiated(retrieval: SlideRetrievalService) -> None:
    result = retrieval.retrieve("pdf", search_term="unprovided term", focus_concept_id="pdf")
    assert result["status"] == "no_matching_material"
    assert result["slides"] == []
    prerequisite_focus = retrieval.retrieve(
        "cdf", search_term="unprovided term", focus_concept_id="pdf"
    )
    assert prerequisite_focus["status"] == "no_matching_material"
    assert prerequisite_focus["slides"] == []


def test_incidental_token_overlap_is_not_grounded_evidence() -> None:
    graph = ConceptGraph([{"id": "topic"}], [])
    service = SlideRetrievalService([
        {
            "id": 1,
            "slide_number": 1,
            "concept_id": "topic",
            "title": "Topic notes",
            "content_md": "The expected result follows from this theorem.",
        }
    ], graph)

    result = service.retrieve("topic", search_term="expected theorem")

    assert result["status"] == "no_matching_material"
    assert result["evidence_status"] == "incidental_overlap"
    assert result["slides"] == []


def test_exact_highlight_phrase_is_direct_body_evidence() -> None:
    result = SlideRetrievalService().retrieve("cdf", search_term="cumulative distribution function")

    assert result["status"] == "grounded"
    assert result["evidence_status"] == "direct_support"
    assert result["slides"]


def test_custom_term_matches_close_meaningful_terms_within_a_sentence() -> None:
    result = SlideRetrievalService().retrieve("expected_value", search_term="Bernoulli variable")

    assert result["status"] == "grounded"
    assert [slide["slide_id"] for slide in result["direct_support_slides"]] == [8]
    assert "Bernoulli random variable" in result["direct_support_slides"][0]["excerpt"]


def test_natural_question_extracts_close_terms_without_using_prerequisite_as_direct_evidence() -> None:
    result = SlideRetrievalService().retrieve(
        "expected_value",
        search_term="What does a Bernoulli variable mean?",
        focus_concept_id="pdf",
    )

    assert result["status"] == "grounded"
    assert [slide["slide_id"] for slide in result["direct_support_slides"]] == [8]
    assert all(slide["concept_id"] == "expected_value" for slide in result["direct_support_slides"])
    assert all(slide["concept_id"] != "pdf" for slide in result["direct_support_slides"])


def test_unknown_custom_term_does_not_borrow_prerequisite_context_as_evidence() -> None:
    result = SlideRetrievalService().retrieve(
        "expected_value",
        search_term="quantum entanglement",
        focus_concept_id="pdf",
    )

    assert result["status"] == "no_matching_material"
    assert result["slides"] == []
    assert result["direct_support_slides"] == []
    assert result["context_slides"] == []


def test_returns_verbatim_slide_references_and_excerpts(retrieval: SlideRetrievalService) -> None:
    result = retrieval.retrieve("variance", search_term="Bernoulli")
    seed_by_id = {slide["id"]: slide for slide in SLIDES}
    assert result["status"] == "grounded"
    for item in result["slides"]:
        source = seed_by_id[item["slide_id"]]
        assert item["slide_number"] == source["slide_number"]
        assert item["title"] == source["title"]
        assert item["excerpt"] in source["content_md"]


def test_caps_retrieval_to_contract_maximum(retrieval: SlideRetrievalService) -> None:
    assert len(retrieval.retrieve("expected_value")["slides"]) <= 3
    with pytest.raises(ValueError, match="limit"):
        retrieval.retrieve("expected_value", limit=4)


def test_rejects_focus_outside_target_ancestor_scope(retrieval: SlideRetrievalService) -> None:
    with pytest.raises(ValueError, match="prerequisites"):
        retrieval.retrieve("pdf", focus_concept_id="cdf")


def test_rejects_unknown_concept_links_in_slide_store() -> None:
    with pytest.raises(ValueError, match="unknown concept"):
        SlideRetrievalService([{"id": 99, "concept_id": "elsewhere", "content_md": "text"}])


def test_can_use_an_independent_branching_graph() -> None:
    concepts = [{"id": node} for node in ("a", "b", "c", "d")]
    graph = ConceptGraph(concepts, [("a", "b"), ("a", "c"), ("b", "d")])
    slides = [
        {"id": 1, "slide_number": 1, "concept_id": "a", "title": "A", "content_md": "shared prerequisite term", "key_terms": ["shared"]},
        {"id": 2, "slide_number": 2, "concept_id": "b", "title": "B", "content_md": "shared branch term", "key_terms": ["shared"]},
        {"id": 3, "slide_number": 3, "concept_id": "c", "title": "C", "content_md": "other branch term", "key_terms": ["shared"]},
    ]
    service = SlideRetrievalService(slides, graph)
    result = service.retrieve("d", search_term="shared")
    assert {slide["concept_id"] for slide in result["slides"]} == {"a", "b"}
    assert "c" not in result["allowed_concept_ids"]
