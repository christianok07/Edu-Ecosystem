import pytest
from fastapi.testclient import TestClient

from app.db import connect
from app.main import create_app
from app.seed_data import SLIDES
from app.services.concept_recognition import ConceptRecognizer
from app.services.graph_service import build_concept_graph


@pytest.mark.parametrize(
    ("highlight", "expected"),
    [
        ("CDF", "cdf"),
        ("cDf", "cdf"),
        ("PDF", "pdf"),
        ("Probability Density Function (PDF)", "pdf"),
        ("expected_value", "expected_value"),
        ("Expected Value", "expected_value"),
    ],
)
def test_concept_recognition_is_case_insensitive_for_ids_names_and_aliases(highlight, expected) -> None:
    assert ConceptRecognizer(build_concept_graph()).resolve(highlight) == (expected, "recognized")


def test_unknown_ambiguous_and_partial_substring_highlights_fail_closed() -> None:
    graph = build_concept_graph()
    recognizer = ConceptRecognizer(graph, aliases={"pdf": ("shared term",), "cdf": ("shared term",)})
    assert recognizer.resolve("unrelated words") == (None, "unknown")
    assert recognizer.resolve("pdf-like") == (None, "unknown")
    assert recognizer.resolve("shared term") == (None, "ambiguous")


def test_highlighted_prerequisite_gap_investigates_highlight_and_uses_earliest_unmet(tmp_path) -> None:
    app = create_app(tmp_path / "highlight.sqlite3")
    with TestClient(app) as client:
        response = client.post("/api/confusion", json={
            "user_id": "alex", "slide_id": 9, "highlighted_term": "VaRiAnCe"
        })
    assert response.status_code == 200, response.text
    diagnosis = response.json()["diagnosis"]
    assert diagnosis["type"] == "prerequisite_gap"
    assert diagnosis["topic_concept_id"] == "variance"
    assert diagnosis["recognized_highlighted_concept_id"] == "variance"
    assert diagnosis["investigated_concept_id"] == "variance"
    assert diagnosis["highlight_relationship"] == "same_topic"
    assert diagnosis["focus_concept_id"] == "pdf"
    assert diagnosis["unmet_prerequisite_ids"] == ["pdf", "expected_value"]


def test_highlighted_unmastered_concept_with_mastered_prerequisites_gets_new_support_type(tmp_path) -> None:
    app = create_app(tmp_path / "highlight.sqlite3")
    with TestClient(app) as client:
        response = client.post("/api/confusion", json={
            "user_id": "alex", "slide_id": 7, "highlighted_term": "PDF"
        })
    assert response.status_code == 200, response.text
    diagnosis = response.json()["diagnosis"]
    assert diagnosis["type"] == "highlighted_concept_support"
    assert diagnosis["topic_concept_id"] == "expected_value"
    assert diagnosis["recognized_highlighted_concept_id"] == "pdf"
    assert diagnosis["investigated_concept_id"] == "pdf"
    assert diagnosis["focus_concept_id"] == "pdf"
    assert diagnosis["unmet_prerequisite_ids"] == []
    assert response.json()["intervention"]["grounded_status"] == "grounded"
    assert all(citation["slide_id"] in {1, 2, 3, 4} for citation in response.json()["intervention"]["citations"])


def test_highlighted_mastered_prerequisite_falls_back_to_topic_diagnosis(tmp_path) -> None:
    app = create_app(tmp_path / "highlight.sqlite3")
    with TestClient(app) as client:
        with connect(app.state.confusion_service.database_path) as connection:
            connection.execute(
                "UPDATE student_mastery SET score = 0.9 WHERE user_id = 'alex' AND concept_id = 'pdf'"
            )
        response = client.post("/api/confusion", json={
            "user_id": "alex", "slide_id": 7, "highlighted_term": "PDF"
        })
    assert response.status_code == 200
    diagnosis = response.json()["diagnosis"]
    assert diagnosis["type"] == "current_topic_support"
    assert diagnosis["recognized_highlighted_concept_id"] == "pdf"
    assert diagnosis["investigated_concept_id"] == "expected_value"
    assert diagnosis["focus_concept_id"] == "expected_value"


def test_non_ancestor_mentioned_on_slide_is_investigated_without_false_prerequisite_claim(tmp_path) -> None:
    app = create_app(tmp_path / "highlight.sqlite3")
    # Model a curriculum slide that refers to CDF without changing the canonical graph.
    with TestClient(app) as client:
        with connect(app.state.confusion_service.database_path) as connection:
            connection.execute(
                "UPDATE slides SET content_md = content_md || ?, key_terms_json = ? WHERE id = ?",
                ("\nThe CDF is mentioned for comparison.", '["CDF"]', 9),
            )
        response = client.post("/api/confusion", json={
            "user_id": "alex", "slide_id": 9, "highlighted_term": "CDF"
        })
    assert response.status_code == 200, response.text
    body = response.json()
    diagnosis = body["diagnosis"]
    assert diagnosis["topic_concept_id"] == "variance"
    assert diagnosis["recognized_highlighted_concept_id"] == "cdf"
    assert diagnosis["investigated_concept_id"] == "cdf"
    assert diagnosis["highlight_relationship"] == "mentioned_non_prerequisite"
    assert diagnosis["type"] == "prerequisite_gap"
    assert diagnosis["focus_concept_id"] == "pdf"
    citations = body["intervention"]["citations"]
    assert citations
    assert all(citation["slide_id"] not in {9, 10} for citation in citations)
    assert all(citation["slide_id"] in {1, 2, 3, 4, 5, 6} for citation in citations)
    assert "not a prerequisite" in body["intervention"]["explanation_md"]


def test_recognized_but_unrelated_highlight_does_not_change_topic_diagnosis(tmp_path) -> None:
    app = create_app(tmp_path / "highlight.sqlite3")
    with TestClient(app) as client:
        response = client.post("/api/confusion", json={
            "user_id": "alex", "slide_id": 7, "highlighted_term": "CDF"
        })
    diagnosis = response.json()["diagnosis"]
    assert diagnosis["recognized_highlighted_concept_id"] == "cdf"
    assert diagnosis["highlight_relationship"] == "unrelated"
    assert diagnosis["investigated_concept_id"] == "expected_value"
    assert diagnosis["type"] == "prerequisite_gap"
    assert diagnosis["focus_concept_id"] == "pdf"


def test_unrecognized_highlight_preserves_legacy_topic_diagnosis(tmp_path) -> None:
    app = create_app(tmp_path / "highlight.sqlite3")
    with TestClient(app) as client:
        response = client.post("/api/confusion", json={
            "user_id": "alex", "slide_id": 7, "highlighted_term": "density-ish mystery term"
        })
    diagnosis = response.json()["diagnosis"]
    assert diagnosis["type"] == "prerequisite_gap"
    assert diagnosis["focus_concept_id"] == "pdf"
    assert diagnosis["recognized_highlighted_concept_id"] is None
    assert diagnosis["highlight_relationship"] == "unrecognized"


def test_peer_matching_uses_diagnosed_support_concept_and_its_prerequisites(tmp_path) -> None:
    app = create_app(tmp_path / "highlight.sqlite3")
    with TestClient(app) as client:
        response = client.get("/api/peers/match", params={
            "user_id": "alex", "concept_id": "cdf", "slide_id": 5, "highlighted_term": "CDF"
        })
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["diagnosis"]["focus_concept_id"] == "pdf"
        assert result["required_concepts"] == ["prob_basics", "pdf"]
        # Maya lacks demonstrated CDF mastery, but CDF is not part of the diagnosed PDF support scope.
        assert [item["user_id"] for item in result["matches"]] == ["maya"]
        started = client.post("/api/peer-help", json={
            "user_id": "alex",
            "mentor_id": "maya",
            "concept_id": "cdf",
            "slide_id": 5,
            "highlighted_term": "CDF",
        })
        assert started.status_code == 200, started.text
        assert started.json()["focus_concept_id"] == "pdf"

        with connect(app.state.confusion_service.database_path) as connection:
            connection.execute(
                "DELETE FROM student_mastery WHERE user_id = 'maya' AND concept_id = 'prob_basics'"
            )
        after_missing_prerequisite = client.get("/api/peers/match", params={
            "user_id": "alex", "concept_id": "cdf", "slide_id": 5, "highlighted_term": "CDF"
        }).json()
    assert after_missing_prerequisite["matches"] == []


def test_cdf_highlight_on_expected_value_slide_is_investigated_with_only_graph_scope_evidence(tmp_path) -> None:
    app = create_app(tmp_path / "cdf-expected-value.sqlite3")
    with TestClient(app) as client:
        response = client.post("/api/confusion", json={
            "user_id": "alex",
            "slide_id": 8,
            "concept_id": "expected_value",
            "highlighted_term": "CDF",
        })
        slide_response = client.get("/api/slides", params={"concept_id": "expected_value"})

    assert response.status_code == 200, response.text
    body = response.json()
    diagnosis = body["diagnosis"]
    assert diagnosis["type"] == "prerequisite_gap"
    assert diagnosis["focus_concept_id"] == "pdf"
    assert diagnosis["unmet_prerequisite_ids"] == ["pdf"]
    assert diagnosis["topic_concept_id"] == "expected_value"
    assert diagnosis["recognized_highlighted_concept_id"] == "cdf"
    assert diagnosis["investigated_concept_id"] == "cdf"
    assert diagnosis["highlight_relationship"] == "mentioned_non_prerequisite"

    graph = build_concept_graph()
    assert not graph.graph.has_edge("cdf", "expected_value")
    slide8 = next(slide for slide in slide_response.json() if slide["id"] == 8)
    assert "CDF" in slide8["content_md"]
    assert "F(k) = P(X <= k)" in slide8["content_md"]

    seed_by_id = {int(slide["id"]): slide for slide in SLIDES}
    citations = body["intervention"]["citations"]
    assert body["intervention"]["grounded_status"] == "grounded"
    assert body["intervention"]["explanation_source"] == "lecture_grounded"
    assert body["intervention"]["explanation_md"].startswith("**Direct answer:**")
    assert "Prerequisites to learn first" not in body["intervention"]["explanation_md"]
    assert citations
    assert any(seed_by_id[citation["slide_id"]]["concept_id"] == "cdf" for citation in citations)
    assert all(seed_by_id[citation["slide_id"]]["concept_id"] == "cdf" for citation in citations)
    assert all(citation["slide_id"] != 8 for citation in citations)
    assert all(citation["excerpt"] in seed_by_id[citation["slide_id"]]["content_md"] for citation in citations)
    recommendations = body["intervention"]["learning_recommendations"]
    assert [item["concept_id"] for item in recommendations] == ["pdf"]
    assert recommendations[0] == {
        "concept_id": "pdf",
        "concept_name": "Probability Density Function (PDF)",
        "reason": "Probability Density Function (PDF) is an unmet prerequisite of Cumulative Distribution Function (CDF); review it before continuing with that concept.",
        "in_course_graph": True,
        "has_lecture_material": True,
        "slide_ids": [3, 4],
        "is_additional_material": False,
    }


def test_seeded_slide_update_is_used_without_resetting_existing_database_state(tmp_path) -> None:
    app = create_app(tmp_path / "existing-demo.sqlite3")
    with TestClient(app) as client:
        with connect(app.state.confusion_service.database_path) as connection:
            connection.execute("UPDATE users SET xp = 777 WHERE id = 'alex'")
            connection.execute(
                "UPDATE student_mastery SET score = 0.61 WHERE user_id = 'alex' AND concept_id = 'expected_value'"
            )
        response_before = client.post("/api/confusion", json={
            "user_id": "alex", "slide_id": 8, "concept_id": "expected_value", "highlighted_term": "CDF"
        })
        assert response_before.status_code == 200
        pulse_before = client.get("/api/confusion/pulse").json()["total_events"]

        # Normal app initialization is additive for demo state; slides come from the
        # updated Python seed rather than being stored in SQLite.
        app.state.confusion_service.initialize()
        slide = next(item for item in client.get("/api/slides").json() if item["id"] == 8)
        with connect(app.state.confusion_service.database_path) as connection:
            alex = connection.execute("SELECT xp FROM users WHERE id = 'alex'").fetchone()
            mastery = connection.execute(
                "SELECT score FROM student_mastery WHERE user_id = 'alex' AND concept_id = 'expected_value'"
            ).fetchone()
            event_count = connection.execute("SELECT COUNT(*) FROM confusion_events").fetchone()[0]

    assert "CDF also connects to expected value" in slide["content_md"]
    assert alex["xp"] == 777
    assert mastery["score"] == 0.61
    assert event_count == pulse_before == 6
