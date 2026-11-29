from fastapi.testclient import TestClient

from app.main import create_app
from app.seed_data import ASSESSMENTS


def _answers(concept_id: str, correct_count: int = 4) -> list[dict[str, int]]:
    questions = [question for question in ASSESSMENTS if question["concept_id"] == concept_id]
    result = []
    for offset, question in enumerate(questions):
        correct_index = int(question["correct_index"])
        selected = correct_index if offset < correct_count else (correct_index + 1) % len(question["options"])
        result.append({"assessment_id": int(question["id"]), "selected_index": selected})
    return result


def test_assessment_listing_hides_answers_and_seeds_five_per_concept(tmp_path) -> None:
    with TestClient(create_app(tmp_path / "progress.sqlite3")) as client:
        response = client.get("/api/assessments?concept_id=pdf")
        all_questions = client.get("/api/assessments")
    assert response.status_code == 200
    assert len(response.json()) == 5
    assert len(all_questions.json()) == 25
    assert all("correct_index" not in item for item in all_questions.json())


def test_assessment_awards_question_xp_and_first_mastery_bonus_once(tmp_path) -> None:
    with TestClient(create_app(tmp_path / "progress.sqlite3")) as client:
        first = client.post("/api/assessments/submit", json={
            "user_id": "alex", "concept_id": "pdf", "answers": _answers("pdf", 4)
        })
        second = client.post("/api/assessments/submit", json={
            "user_id": "alex", "concept_id": "pdf", "answers": _answers("pdf", 4)
        })
        progress = client.get("/api/students/alex/progress").json()
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["score"] == body["new_mastery"] == 0.8
    assert body["previous_mastery"] == 0.55
    assert body["xp_earned"] == 4 * 20 + 60
    assert body["newly_unlocked_concepts"] == ["cdf", "expected_value"]
    assert all(set(item) == {"assessment_id", "correct"} for item in body["results"])
    assert second.status_code == 200
    assert second.json()["xp_earned"] == 0
    assert progress["is_demo_profile"] is True
    assert progress["has_assessment_activity"] is True
    assert {"cdf", "expected_value"} <= set(progress["in_progress_concepts"])


def test_progress_returns_xp_mastery_unlocks_and_badges_without_self_reported_mastery(tmp_path) -> None:
    app = create_app(tmp_path / "progress.sqlite3")
    with TestClient(app) as client:
        service = app.state.assessment_service
        from app.db import connect
        with connect(service.database_path) as connection:
            connection.execute(
                """UPDATE student_mastery SET score = 0.99, evidence_source = 'self_reported'
                   WHERE user_id = 'maya' AND concept_id = 'variance'"""
            )
        response = client.get("/api/students/maya/progress")
    assert response.status_code == 200
    progress = response.json()
    variance = next(item for item in progress["concepts"] if item["concept_id"] == "variance")
    assert variance["mastery"] is None
    assert variance["state"] == "unlocked"
    assert progress["total_xp"] == 300
    assert "variance" not in progress["mastered_concepts"]
    assert progress["badges"] == []


def test_student_progress_reflects_assessment_xp_and_mastery(tmp_path) -> None:
    with TestClient(create_app(tmp_path / "progress.sqlite3")) as client:
        client.post("/api/assessments/submit", json={
            "user_id": "alex", "concept_id": "pdf", "answers": _answers("pdf", 4)
        })
        progress = client.get("/api/students/alex/progress").json()
    pdf = next(item for item in progress["concepts"] if item["concept_id"] == "pdf")
    assert progress["total_xp"] == 260
    assert pdf == {"concept_id": "pdf", "mastery": 0.8, "state": "mastered"}
    assert "pdf" in progress["mastered_concepts"]


def test_partial_or_duplicate_assessment_answers_are_rejected(tmp_path) -> None:
    with TestClient(create_app(tmp_path / "progress.sqlite3")) as client:
        partial = client.post("/api/assessments/submit", json={
            "user_id": "alex", "concept_id": "pdf", "answers": _answers("pdf")[:1]
        })
        duplicate = client.post("/api/assessments/submit", json={
            "user_id": "alex", "concept_id": "pdf", "answers": [
                _answers("pdf")[0], _answers("pdf")[0], *_answers("pdf")[2:]
            ]
        })
    assert partial.status_code == 422
    assert duplicate.status_code == 422


def test_peer_help_routes_reward_only_success_and_show_mentor_badge_in_progress(tmp_path) -> None:
    with TestClient(create_app(tmp_path / "progress.sqlite3")) as client:
        match = client.get("/api/peers/match?user_id=alex&concept_id=expected_value").json()
        assert match["required_concepts"] == ["prob_basics", "pdf"]
        assert match["matches"][0]["user_id"] == "maya"
        started = client.post("/api/peer-help", json={
            "user_id": "alex", "mentor_id": "maya", "concept_id": "expected_value"
        })
        assert started.status_code == 200
        assert started.json()["status"] == "active"
        progress_during = client.get("/api/students/maya/progress").json()
        assert progress_during["total_xp"] == 300  # Assignment alone earns nothing.
        assert progress_during["has_peer_help_activity"] is False
        completed = client.post(
            f"/api/peer-help/{started.json()['intervention_id']}/complete",
            json={"successful": True},
        )
        progress_after = client.get("/api/students/maya/progress").json()
    assert completed.status_code == 200
    assert completed.json()["learner_xp_earned"] == 25
    assert completed.json()["mentor_xp_earned"] == 40
    assert completed.json()["mentor_badge_awarded"] is True
    assert progress_after["total_xp"] == 340
    assert len(progress_after["badges"]) == 1
    assert progress_after["badges"][0]["badge_id"] == "peer_mentor"
    assert progress_after["has_peer_help_activity"] is True


def test_mentor_preferences_endpoint_is_additive_and_changes_eligibility(tmp_path) -> None:
    with TestClient(create_app(tmp_path / "progress.sqlite3")) as client:
        before = client.get("/api/peers/match?user_id=alex&concept_id=expected_value").json()
        updated = client.patch("/api/users/maya/mentor-preferences", json={
            "mentor_opt_in": False, "is_available": True
        })
        after = client.get("/api/peers/match?user_id=alex&concept_id=expected_value").json()
    assert updated.status_code == 200
    assert before["matches"][0]["user_id"] == "maya"
    assert "maya" not in {item["user_id"] for item in after["matches"]}
