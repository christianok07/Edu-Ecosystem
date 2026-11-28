from app.services.llm_service import BridgeExplanationService


def test_deterministic_bridge_uses_retrieved_material_and_verified_citations() -> None:
    result = BridgeExplanationService().explain(
        student_id="alex",
        target_concept_id="expected_value",
        highlighted_term="expected value",
        focus_concept_id="pdf",
    )
    assert result["grounded_status"] == "grounded"
    assert result["explanation_source"] == "lecture_grounded"
    assert result["learning_recommendations"] == []
    assert result["explanation_md"].startswith("**Direct answer:**")
    assert "Check your understanding" in result["explanation_md"]
    assert result["citations"]
    assert all({"slide_id", "slide_number", "title", "excerpt"} <= citation.keys() for citation in result["citations"])
    assert len(result["citations"]) <= 3


def test_bridge_includes_worked_example_when_retrieved_slide_has_one() -> None:
    result = BridgeExplanationService().explain(
        student_id="alex",
        target_concept_id="expected_value",
        highlighted_term="expected value",
    )
    assert "Worked example from the slides" in result["explanation_md"]
    assert "fair coin toss" in result["explanation_md"]


def test_no_retrieved_evidence_returns_explicit_empty_citations() -> None:
    result = BridgeExplanationService().explain(
        student_id="alex",
        target_concept_id="pdf",
        highlighted_term="unprovided theorem",
    )
    assert result == {
        "grounded_status": "no_matching_material",
        "explanation_md": "The supplied module slides do not contain enough material to support this request.",
        "citations": [],
        "explanation_source": "unavailable",
        "learning_recommendations": [],
    }


def test_provider_failure_uses_deterministic_fallback() -> None:
    class UnavailableProvider:
        name = "mock-llm"

        def generate(self, context):
            raise RuntimeError("provider unavailable")

    result = BridgeExplanationService(provider=UnavailableProvider()).explain(
        student_id="maya",
        target_concept_id="cdf",
        highlighted_term="CDF",
    )
    assert result["grounded_status"] == "grounded"
    assert "supplied lecture material" in result["explanation_md"]
    assert result["citations"]


def test_rejects_forged_or_out_of_scope_retrieved_material() -> None:
    bridge = BridgeExplanationService()
    forged = {
        "allowed_concept_ids": ["pdf", "cdf"],
        "slides": [{
            "slide_id": 5,
            "slide_number": 5,
            "concept_id": "cdf",
            "title": "Invented title",
            "excerpt": "invented excerpt",
        }],
    }
    try:
        bridge.explain("alex", "pdf", retrieved_material=forged)
    except ValueError:
        pass
    else:
        raise AssertionError("forged slide references must be rejected")
