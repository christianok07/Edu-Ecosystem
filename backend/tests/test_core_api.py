from fastapi.testclient import TestClient

from app.main import create_app
from app.seed_data import SLIDES


def test_health_reports_backend_and_active_deterministic_provider(tmp_path) -> None:
    with TestClient(create_app(tmp_path / "api.sqlite3")) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "llm_provider": "deterministic"}


def test_slides_returns_seeded_lecture_content_and_filters_by_concept(tmp_path) -> None:
    with TestClient(create_app(tmp_path / "api.sqlite3")) as client:
        all_slides = client.get("/api/slides")
        filtered = client.get("/api/slides", params={"concept_id": "expected_value"})
    assert all_slides.status_code == 200
    assert len(all_slides.json()) == 10
    assert set(all_slides.json()[0]) == {
        "id", "slide_number", "concept_id", "title", "content_md", "key_terms"
    }
    for api_slide, seed_slide in zip(all_slides.json(), SLIDES, strict=True):
        assert api_slide == {
            "id": seed_slide["id"],
            "slide_number": seed_slide["slide_number"],
            "concept_id": seed_slide["concept_id"],
            "title": seed_slide["title"],
            "content_md": seed_slide["content_md"],
            "key_terms": seed_slide["key_terms"],
        }
    assert filtered.status_code == 200
    assert len(filtered.json()) == 2
    assert all(slide["concept_id"] == "expected_value" for slide in filtered.json())


def test_slides_rejects_unknown_concept_filter(tmp_path) -> None:
    with TestClient(create_app(tmp_path / "api.sqlite3")) as client:
        response = client.get("/api/slides", params={"concept_id": "not-a-concept"})
    assert response.status_code == 404


def test_slides_reject_unknown_module_filter(tmp_path) -> None:
    with TestClient(create_app(tmp_path / "api.sqlite3")) as client:
        response = client.get("/api/slides", params={"module_id": "not-a-module"})
    assert response.status_code == 404


def test_concept_graph_uses_assessment_backed_progress_and_contract_fields(tmp_path) -> None:
    with TestClient(create_app(tmp_path / "api.sqlite3")) as client:
        response = client.get("/api/concepts/graph", params={"user_id": "alex"})
    assert response.status_code == 200
    body = response.json()
    assert body["threshold"] == 0.8
    nodes = {node["id"]: node for node in body["nodes"]}
    assert nodes["prob_basics"]["mastery"] == 0.92
    assert nodes["prob_basics"]["state"] == "mastered"
    assert nodes["expected_value"]["state"] == "locked"
    assert all({"tree_x", "tree_y", "mastery", "state"} <= node.keys() for node in nodes.values())
    assert {"source": "pdf", "target": "expected_value"} in body["edges"]


def test_concept_graph_rejects_unknown_or_missing_student_id(tmp_path) -> None:
    with TestClient(create_app(tmp_path / "api.sqlite3")) as client:
        unknown = client.get("/api/concepts/graph", params={"user_id": "nobody"})
        missing = client.get("/api/concepts/graph")
    assert unknown.status_code == 404
    assert missing.status_code == 422
