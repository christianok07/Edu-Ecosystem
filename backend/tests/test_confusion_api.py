from fastapi.testclient import TestClient

from app.main import create_app
from app.services.confusion_service import ConfusionService


def test_confusion_submission_stores_event_and_returns_diagnosis_bridge(tmp_path) -> None:
    app = create_app(tmp_path / "events.sqlite3")
    with TestClient(app) as client:
        response = client.post("/api/confusion", json={
            "user_id": "alex",
            "slide_id": 8,
            "concept_id": "expected_value",
            "highlighted_term": "density",
        })
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["diagnosis"] == {
            "type": "prerequisite_gap",
            "focus_concept_id": "pdf",
            "unmet_prerequisite_ids": ["pdf"],
            "topic_concept_id": "expected_value",
            "recognized_highlighted_concept_id": None,
            "investigated_concept_id": "expected_value",
            "highlight_relationship": "unrecognized",
        }
        assert body["event_id"] > 5
        assert body["intervention"]["grounded_status"] == "grounded"
        assert body["intervention"]["citations"]
        assert all(
            "document_id" not in citation and "document_name" not in citation and "page_number" not in citation
            for citation in body["intervention"]["citations"]
        )
        assert body["intervention"]["explanation_source"] == "lecture_grounded"
        recommendations = body["intervention"]["learning_recommendations"]
        assert [item["concept_id"] for item in recommendations] == ["pdf"]
        assert recommendations[0]["slide_ids"] == [3, 4]
        assert set(body["intervention"]) == {
            "grounded_status", "explanation_md", "citations",
            "explanation_source", "learning_recommendations",
        }

        pulse = client.get("/api/confusion/pulse").json()
        assert pulse["total_events"] == 6
        assert {row["slide_id"] for row in pulse["by_slide"]} >= {8}
        assert "user_id" not in pulse


def test_confusion_accepts_only_concept_or_only_slide(tmp_path) -> None:
    app = create_app(tmp_path / "events.sqlite3")
    with TestClient(app) as client:
        by_concept = client.post("/api/confusion", json={
            "user_id": "maya", "concept_id": "cdf", "highlighted_term": "CDF"
        })
        by_slide = client.post("/api/confusion", json={"user_id": "maya", "slide_id": 5})
        assert by_concept.status_code == 200
        assert by_slide.status_code == 200
        assert by_slide.json()["diagnosis"]["type"] == "current_topic_support"
        assert by_concept.json()["diagnosis"]["type"] == "highlighted_concept_support"


def test_no_material_response_has_additive_unavailable_metadata(tmp_path) -> None:
    app = create_app(tmp_path / "events.sqlite3")
    with TestClient(app) as client:
        response = client.post("/api/confusion", json={
            "user_id": "alex",
            "concept_id": "pdf",
            "highlighted_term": "unprovided theorem",
        })

    assert response.status_code == 200, response.text
    body = response.json()
    intervention = body["intervention"]
    assert intervention["grounded_status"] == "no_matching_material"
    assert intervention["explanation_source"] == "unavailable"
    assert [item["concept_id"] for item in intervention["learning_recommendations"]] == ["pdf"]
    assert intervention["citations"] == []
    assert "do not contain enough material" in intervention["explanation_md"]
    assert body["diagnosis"]["topic_concept_id"] == "pdf"
    assert body["diagnosis"]["focus_concept_id"] == "pdf"


def test_bad_confusion_references_return_standard_errors(tmp_path) -> None:
    app = create_app(tmp_path / "events.sqlite3")
    with TestClient(app) as client:
        no_reference = client.post("/api/confusion", json={"user_id": "alex"})
        bad_pair = client.post("/api/confusion", json={
            "user_id": "alex", "slide_id": 1, "concept_id": "pdf"
        })
        assert no_reference.status_code == 422
        assert bad_pair.status_code == 422


def test_dashboard_aggregates_categories_and_never_exposes_student_identity(tmp_path) -> None:
    app = create_app(tmp_path / "events.sqlite3")
    with TestClient(app) as client:
        response = client.get("/api/dashboard/summary")
        assert response.status_code == 200
        body = response.json()
        assert body["total_events"] == 5
        assert any(row["prerequisite_gap_count"] for row in body["by_concept"])
        assert any(row["current_topic_count"] for row in body["by_concept"])
        assert body["top_terms"]
        assert body["cohort_mastery"]
        assert "user_id" not in body
        assert "events" not in body

        def string_values(value):
            if isinstance(value, dict):
                return [item for child in value.values() for item in string_values(child)]
            if isinstance(value, list):
                return [item for child in value for item in string_values(child)]
            return [value] if isinstance(value, str) else []

        assert not set(string_values(body)) & {"alex", "maya", "sam", "jordan"}


def test_mock_events_seed_once_and_dashboard_contract_keys_are_stable(tmp_path) -> None:
    database_path = tmp_path / "events.sqlite3"
    app = create_app(database_path)
    with TestClient(app) as client:
        before = client.get("/api/confusion/pulse").json()["total_events"]
        ConfusionService(database_path).initialize()
        after = client.get("/api/confusion/pulse").json()["total_events"]
        summary = client.get("/api/dashboard/summary").json()
    assert before == after == 5
    assert set(summary) == {
        "total_events", "simulated_event_count", "genuine_event_count",
        "by_slide", "by_concept", "top_terms", "cohort_mastery",
    }


def test_diagnosis_categorizes_prerequisite_current_topic_and_no_gap(tmp_path) -> None:
    service = create_app(tmp_path / "events.sqlite3").state.confusion_service
    service.initialize()
    assert service.diagnose("alex", "expected_value")["type"] == "prerequisite_gap"
    assert service.diagnose("maya", "cdf")["type"] == "current_topic_support"
    assert service.diagnose("maya", "variance")["type"] == "no_prerequisite_gap"
