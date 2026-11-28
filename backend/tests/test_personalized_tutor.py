import pytest
from fastapi.testclient import TestClient

from app.db import connect
from app.main import create_app
from app.seed_data import SLIDES


def _submit_cdf_highlight(client: TestClient) -> dict:
    response = client.post("/api/confusion", json={
        "user_id": "alex",
        "slide_id": 8,
        "concept_id": "expected_value",
        "highlighted_term": "CDF",
    })
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize(
    ("mastery_mode", "pdf_is_known"),
    [
        ("below_threshold", False),
        ("missing", False),
        ("self_reported", False),
        ("assessment_mastered", True),
    ],
)
def test_personalization_uses_only_assessment_mastery(
    tmp_path, mastery_mode: str, pdf_is_known: bool
) -> None:
    app = create_app(tmp_path / f"{mastery_mode}.sqlite3")
    with TestClient(app) as client:
        with connect(app.state.confusion_service.database_path) as connection:
            if mastery_mode == "missing":
                connection.execute(
                    "DELETE FROM student_mastery WHERE user_id = 'alex' AND concept_id = 'pdf'"
                )
            elif mastery_mode == "self_reported":
                connection.execute(
                    """UPDATE student_mastery SET score = 0.99, evidence_source = 'self_reported'
                       WHERE user_id = 'alex' AND concept_id = 'pdf'"""
                )
            elif mastery_mode == "assessment_mastered":
                connection.execute(
                    """UPDATE student_mastery SET score = 0.80, evidence_source = 'assessment'
                       WHERE user_id = 'alex' AND concept_id = 'pdf'"""
                )

        body = _submit_cdf_highlight(client)

    diagnosis = body["diagnosis"]
    explanation = body["intervention"]["explanation_md"]
    if pdf_is_known:
        assert diagnosis["type"] == "highlighted_concept_support"
        assert diagnosis["unmet_prerequisite_ids"] == []
        assert "Starting from what you have demonstrated" in explanation
        assert "Probability Density Function (PDF)" in explanation
        assert "Prerequisites to learn first" not in explanation
    else:
        assert diagnosis["type"] == "prerequisite_gap"
        assert diagnosis["focus_concept_id"] == "pdf"
        assert diagnosis["unmet_prerequisite_ids"] == ["pdf"]
        assert "demonstrated understanding of Probability Basics" in explanation
        assert "demonstrated understanding of Probability Density Function (PDF)" not in explanation
        assert "Prerequisites to learn first" not in explanation


def test_bridge_provider_receives_minimal_knowledge_context_without_student_id(tmp_path) -> None:
    app = create_app(tmp_path / "provider-context.sqlite3")

    class RecordingProvider:
        name = "recording-test-provider"
        context = None

        def generate(self, context):
            self.context = context
            return "A test explanation based on the retrieved lecture material."

    provider = RecordingProvider()
    app.state.confusion_service.bridge.provider = provider
    with TestClient(app) as client:
        response = client.post("/api/confusion", json={
            "user_id": "alex",
            "slide_id": 8,
            "concept_id": "expected_value",
            "highlighted_term": "PDF",
        })

    assert response.status_code == 200, response.text
    assert provider.context is not None
    knowledge = provider.context.knowledge
    assert knowledge.mastered_concepts == (("prob_basics", "Probability Basics"),)
    assert knowledge.unmet_prerequisites == ()
    assert knowledge.highlighted_term == "PDF"
    assert knowledge.slide_concept_id == "expected_value"
    assert not hasattr(provider.context, "student_id")


def test_variance_recommendations_follow_prerequisite_order_and_verified_slides(tmp_path) -> None:
    app = create_app(tmp_path / "recommendations.sqlite3")
    with TestClient(app) as client:
        response = client.post("/api/confusion", json={
            "user_id": "alex",
            "slide_id": 9,
            "concept_id": "variance",
        })

    assert response.status_code == 200, response.text
    body = response.json()
    recommendations = body["intervention"]["learning_recommendations"]
    assert body["diagnosis"]["unmet_prerequisite_ids"] == ["pdf", "expected_value"]
    assert [item["concept_id"] for item in recommendations] == ["pdf", "expected_value"]
    seeds_by_id = {int(slide["id"]): slide for slide in SLIDES}
    for item in recommendations:
        assert item["in_course_graph"] is True
        assert item["is_additional_material"] is False
        assert item["has_lecture_material"] is True
        assert item["slide_ids"]
        assert all(
            seeds_by_id[slide_id]["concept_id"] == item["concept_id"]
            for slide_id in item["slide_ids"]
        )
    assert recommendations[0]["slide_ids"] == [3, 4]
    assert recommendations[1]["slide_ids"] == [7, 8]


def test_out_of_graph_highlight_does_not_create_external_recommendations_or_citations(tmp_path) -> None:
    app = create_app(tmp_path / "external-highlight.sqlite3")
    with TestClient(app) as client:
        response = client.post("/api/confusion", json={
            "user_id": "alex",
            "slide_id": 8,
            "concept_id": "expected_value",
            "highlighted_term": "expected theorem",
        })

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["diagnosis"]["highlight_relationship"] == "unrecognized"
    intervention = body["intervention"]
    assert intervention["grounded_status"] == "no_matching_material"
    assert intervention["explanation_source"] == "unavailable"
    assert intervention["citations"] == []
    recommendations = intervention["learning_recommendations"]
    assert [item["concept_id"] for item in recommendations] == ["pdf"]
    assert all(item["in_course_graph"] for item in recommendations)
    assert all(not item["is_additional_material"] for item in recommendations)


def test_confusion_does_not_modify_mastery_or_xp(tmp_path) -> None:
    app = create_app(tmp_path / "no-progression-side-effects.sqlite3")
    with TestClient(app) as client:
        before = client.get("/api/students/alex/progress").json()
        response = _submit_cdf_highlight(client)
        after = client.get("/api/students/alex/progress").json()

    assert response["event_id"] > 0
    assert before == after
