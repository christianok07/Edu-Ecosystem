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


def test_convergence_explanation_is_teaching_focused_and_cites_verified_page() -> None:
    from app.services.graph_service import build_concept_graph

    slide = {
        "id": 901, "slide_number": 901, "concept_id": "variance",
        "title": "Synthetic convergence lecture", "document_id": "doc-1",
        "document_name": "synthetic.pdf", "page_number": 7,
        "content_md": "With epsilon equal to one quarter, the above convergence fails. This unbiased estimator fails to be consistent as n increases.",
    }
    generated = (
        "**Plain-language meaning**\n\n"
        "Convergence in probability means an estimator gets closer to its target as sample size increases.\n\n"
        "**Connection to this page**\n\n"
        "The lecture says convergence fails for this unbiased estimator as n increases.\n\n"
        "**Example**\n\n"
        "For example, imagine an estimator that moves closer to its target as n increases.\n\n"
        "**Check**\n\n"
        "What does convergence mean for an estimator as n increases?"
    )

    class TutorProvider:
        name = "groq"

        def generate(self, context):
            assert context.slides[0]["page_context"] == slide["content_md"]
            return generated

    result = BridgeExplanationService(
        provider=TutorProvider(), graph=build_concept_graph(), source_slides=[slide]
    ).explain(
        student_id="synthetic", target_concept_id="variance",
        highlighted_term="convergence", original_topic_concept_id="variance",
    )
    assert result["explanation_source"] == "lecture_grounded"
    assert result["grounded_status"] == "grounded"
    assert result["explanation_md"] == generated
    assert "supplied lecture material explains the selected term" not in result["explanation_md"]
    assert result["citations"] == [{
        "slide_id": 901, "slide_number": 901, "title": "Synthetic convergence lecture",
        "excerpt": slide["content_md"], "document_id": "doc-1",
        "document_name": "synthetic.pdf", "page_number": 7,
    }]


def test_unsubstantiated_highlight_uses_labeled_supplemental_without_citations() -> None:
    from app.services.graph_service import build_concept_graph

    slide = {
        "id": 902, "slide_number": 902, "concept_id": "variance",
        "title": "Synthetic example", "content_md": "The above convergence fails for this estimator.",
    }
    state = {}

    class TutorProvider:
        name = "groq"

        def generate(self, context):
            return "A weak response that does not answer the requested subject."

        def generate_supplemental(self, context):
            state["supplemental_slide_count"] = len(context.slides)
            return (
                "Convergence in probability describes estimators getting closer to their target as sample size grows. "
                "Imagine repeated estimates clustering near the target. What should happen to the error probability "
                "as the sample size grows?"
            )

    result = BridgeExplanationService(
        provider=TutorProvider(), graph=build_concept_graph(), source_slides=[slide]
    ).explain("synthetic", "variance", highlighted_term="convergence")
    assert result["explanation_source"] == "additional_ai"
    assert result["grounded_status"] == "no_matching_material"
    assert result["citations"] == []
    assert state["supplemental_slide_count"] == 0
    assert "not provide enough reliable context" in result["explanation_md"]
