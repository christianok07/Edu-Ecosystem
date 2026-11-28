from fastapi.testclient import TestClient

from app.db import connect
from app.main import create_app
from app.seed_data import DEMO_CONFUSION_EVENTS


def test_simulate_confusion_uses_default_count_and_adds_repeatable_events(tmp_path) -> None:
    app = create_app(tmp_path / "demo.sqlite3")
    with TestClient(app) as client:
        first = client.post("/api/demo/simulate-confusion")
        second = client.post("/api/demo/simulate-confusion", json={"count": 2})
        with connect(app.state.confusion_service.database_path) as connection:
            added = connection.execute(
                "SELECT event_key, user_id, slide_id, is_simulated FROM confusion_events "
                "WHERE event_key LIKE 'demo-sim-%' ORDER BY event_key"
            ).fetchall()

    assert first.status_code == 200
    assert first.json()["added_events"] == 5
    assert first.json()["pulse"]["total_events"] == 10
    assert second.status_code == 200
    assert second.json()["added_events"] == 2
    assert second.json()["pulse"]["total_events"] == 12
    assert len(added) == 7
    assert [row["event_key"] for row in added] == [f"demo-sim-{i}" for i in range(1, 8)]
    assert all(row["is_simulated"] == 1 for row in added)
    assert all(row["user_id"] in {event["user_id"] for event in DEMO_CONFUSION_EVENTS} for row in added)


def test_simulate_confusion_accepts_zero_and_rejects_negative_count(tmp_path) -> None:
    with TestClient(create_app(tmp_path / "demo.sqlite3")) as client:
        zero = client.post("/api/demo/simulate-confusion", json={"count": 0})
        negative = client.post("/api/demo/simulate-confusion", json={"count": -1})
    assert zero.status_code == 200
    assert zero.json()["added_events"] == 0
    assert zero.json()["pulse"]["total_events"] == 5
    assert negative.status_code == 422


def test_demo_reset_restores_seed_progress_and_events_but_preserves_other_user_data(tmp_path) -> None:
    app = create_app(tmp_path / "demo.sqlite3")
    with TestClient(app) as client:
        questions = client.get("/api/assessments", params={"concept_id": "expected_value"}).json()
        assessment = client.post("/api/assessments/submit", json={
            "user_id": "alex",
            "concept_id": "expected_value",
            "answers": [{"assessment_id": row["id"], "selected_index": 0} for row in questions],
        })
        assert assessment.status_code == 200
        match = client.get("/api/peers/match", params={"user_id": "alex", "concept_id": "expected_value"}).json()
        started = client.post("/api/peer-help", json={
            "user_id": "alex", "mentor_id": match["matches"][0]["user_id"], "concept_id": "expected_value"
        })
        assert started.status_code == 200
        completed = client.post(
            f"/api/peer-help/{started.json()['intervention_id']}/complete",
            json={"successful": True},
        )
        assert completed.status_code == 200
        simulated = client.post("/api/demo/simulate-confusion", json={"count": 3})
        assert simulated.status_code == 200

        with connect(app.state.confusion_service.database_path) as connection:
            connection.execute(
                "INSERT INTO users(id, name, role, xp) VALUES ('external-student', 'External Student', 'student', 77)"
            )
            connection.execute(
                "INSERT INTO student_mastery(user_id, concept_id, score, evidence_source) "
                "VALUES ('external-student', 'prob_basics', 0.91, 'assessment')"
            )

        reset = client.post("/api/demo/reset")
        alex = client.get("/api/students/alex/progress").json()
        maya = client.get("/api/students/maya/progress").json()
        pulse = client.get("/api/confusion/pulse").json()
        with connect(app.state.confusion_service.database_path) as connection:
            external = connection.execute(
                "SELECT xp FROM users WHERE id = 'external-student'"
            ).fetchone()
            external_mastery = connection.execute(
                "SELECT score FROM student_mastery WHERE user_id = 'external-student' AND concept_id = 'prob_basics'"
            ).fetchone()
            intervention_count = connection.execute("SELECT COUNT(*) FROM peer_help_interventions").fetchone()[0]
            result_count = connection.execute(
                "SELECT COUNT(*) FROM assessment_results WHERE user_id IN ('alex', 'maya', 'sam', 'jordan')"
            ).fetchone()[0]

    assert reset.status_code == 200
    assert reset.json() == {"status": "reset"}
    assert alex["total_xp"] == 120
    assert "expected_value" not in alex["mastered_concepts"]
    assert next(item for item in alex["concepts"] if item["concept_id"] == "expected_value")["mastery"] == 0.48
    assert maya["total_xp"] == 300
    assert maya["badges"] == []
    assert pulse["total_events"] == 5
    assert intervention_count == result_count == 0
    assert external["xp"] == 77
    assert external_mastery["score"] == 0.91
