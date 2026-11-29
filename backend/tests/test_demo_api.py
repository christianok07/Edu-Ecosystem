from fastapi.testclient import TestClient

from app.db import connect
from app.main import create_app
from app.seed_data import DEMO_CLASSROOM_STUDENTS


def test_simulate_confusion_uses_twenty_distinct_hidden_students_and_replaces_prior_run(tmp_path) -> None:
    app = create_app(tmp_path / "demo.sqlite3")
    with TestClient(app) as client:
        first = client.post("/api/demo/simulate-confusion")
        with connect(app.state.confusion_service.database_path) as connection:
            first_run_users = connection.execute(
                "SELECT DISTINCT user_id FROM confusion_events WHERE event_key LIKE 'demo-sim-%'"
            ).fetchall()
        repeated = client.post("/api/demo/simulate-confusion")
        second = client.post("/api/demo/simulate-confusion", json={"count": 2})
        with connect(app.state.confusion_service.database_path) as connection:
            added = connection.execute(
                "SELECT event_key, user_id, slide_id, is_simulated FROM confusion_events "
                "WHERE event_key LIKE 'demo-sim-%' ORDER BY event_key"
            ).fetchall()
        users = client.get("/api/users").json()

    assert first.status_code == 200
    assert first.json()["added_events"] == 20
    assert first.json()["simulated_students"] == 20
    assert len(first_run_users) == 20
    assert first.json()["pulse"]["total_events"] == 25
    assert repeated.json()["pulse"]["total_events"] == 25
    assert second.status_code == 200
    assert second.json()["added_events"] == 2
    assert second.json()["pulse"]["total_events"] == 7
    assert len(added) == 2
    assert [row["event_key"] for row in added] == [f"demo-sim-{i:02d}" for i in range(1, 3)]
    assert all(row["is_simulated"] == 1 for row in added)
    assert len({row["user_id"] for row in added}) == 2
    assert all(user["id"] not in {item["id"] for item in DEMO_CLASSROOM_STUDENTS} for user in users)


def test_simulate_confusion_accepts_zero_and_rejects_negative_count(tmp_path) -> None:
    with TestClient(create_app(tmp_path / "demo.sqlite3")) as client:
        zero = client.post("/api/demo/simulate-confusion", json={"count": 0})
        negative = client.post("/api/demo/simulate-confusion", json={"count": -1})
        over_capacity = client.post("/api/demo/simulate-confusion", json={"count": 21})
    assert zero.status_code == 200
    assert zero.json()["added_events"] == 0
    assert zero.json()["pulse"]["total_events"] == 5
    assert negative.status_code == 422
    assert over_capacity.status_code == 422


def test_dashboard_aggregates_demo_class_diagnoses_and_source_counts_without_identities(tmp_path) -> None:
    with TestClient(create_app(tmp_path / "classroom.sqlite3")) as client:
        before = client.get("/api/dashboard/summary").json()
        response = client.post("/api/demo/simulate-confusion")
        summary = client.get("/api/dashboard/summary").json()

    assert response.status_code == 200
    assert summary["simulated_event_count"] == 25  # Five seeded demo reports plus this run.
    assert summary["genuine_event_count"] == 0
    assert summary["cohort_mastery"] == before["cohort_mastery"]
    assert all(row["simulated_count"] == row["total_count"] for row in summary["by_concept"])
    assert any(row["prerequisite_gap_count"] > 0 for row in summary["by_concept"])
    assert any(row["current_topic_count"] > 0 for row in summary["by_concept"])
    assert any(row["prerequisite_gap_student_count"] > 0 for row in summary["by_concept"])
    assert any(row["direct_confusion_student_count"] > 0 for row in summary["by_concept"])
    assert not any(str(student_id) in str(summary) for student_id in [item["id"] for item in DEMO_CLASSROOM_STUDENTS])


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


def test_clear_classroom_simulation_preserves_real_reports_progress_and_uploaded_slides(tmp_path) -> None:
    app = create_app(tmp_path / "clear-classroom.sqlite3")
    with TestClient(app) as client:
        report = client.post("/api/confusion", json={
            "user_id": "alex", "slide_id": 8, "concept_id": "expected_value",
            "highlighted_term": "Expected Value",
        })
        assert report.status_code == 200
        client.post("/api/demo/simulate-confusion")
        answers = client.get("/api/assessments", params={"concept_id": "prob_basics"}).json()
        submission = client.post("/api/assessments/submit", json={
            "user_id": "alex", "concept_id": "prob_basics",
            "answers": [{"assessment_id": row["id"], "selected_index": 0} for row in answers],
        })
        assert submission.status_code == 200
        progress_before = client.get("/api/students/alex/progress").json()

        with connect(app.state.confusion_service.database_path) as connection:
            pdf_bytes = b"%PDF-1.4 classroom preservation fixture"
            connection.execute(
                """INSERT INTO documents
                   (id, module_id, concept_id, original_filename, uploader_id, file_size,
                    page_count, sha256, uploaded_at, pdf_bytes)
                   VALUES ('classroom-doc', 'probability_statistics', 'pdf', 'Week.pdf', 'lecturer',
                    ?, 1, ?, '2026-01-01T00:00:00+00:00', ?)""",
                (len(pdf_bytes), "a" * 64, pdf_bytes),
            )
            connection.execute(
                """INSERT INTO slides
                   (module_id, slide_number, slide_order, concept_id, title, content_md,
                    key_terms_json, source_type, document_id, page_number)
                   VALUES ('probability_statistics', 11, 11, 'pdf', 'Week.pdf page 1', 'Uploaded page',
                    '[]', 'uploaded', 'classroom-doc', 1)"""
            )
            uploaded_slide_id = connection.execute(
                "SELECT id FROM slides WHERE document_id = 'classroom-doc'"
            ).fetchone()[0]

        cleared = client.post("/api/demo/reset-simulated-confusion")
        summary = client.get("/api/dashboard/summary").json()
        progress_after = client.get("/api/students/alex/progress").json()

    assert cleared.status_code == 200
    assert cleared.json()["removed_events"] == 20
    assert cleared.json()["pulse"]["total_events"] == 6  # Seed reports plus genuine report.
    assert summary["simulated_event_count"] == 5
    assert summary["genuine_event_count"] == 1
    assert progress_after["total_xp"] == progress_before["total_xp"]
    assert progress_after["mastered_concepts"] == progress_before["mastered_concepts"]
    assert app.state.confusion_service.slide_repository.get_slide(uploaded_slide_id) is not None


def test_uploaded_pdf_classroom_simulation_uses_real_pages_replays_and_resets_safely(tmp_path) -> None:
    from app.seed_data import DEMO_MODULE
    from test_document_upload_api import _pdf, _upload

    app = create_app(tmp_path / "uploaded-classroom-sim.sqlite3")
    with TestClient(app) as client:
        upload = _upload(client, _pdf([
            "This uploaded lecture page explains probability models and events from a finite sample space."
        ]), "classroom-statistics.pdf")
        assert upload.status_code == 201, upload.text
        document = upload.json()["document"]
        document_id = document["id"]
        node_id = document["learning_concept_id"]
        page_ids = {slide["id"] for slide in upload.json()["slides"]}
        before_pulse = client.get("/api/confusion/pulse").json()
        before_progress = client.get("/api/students/alex/progress").json()

        first = client.post("/api/demo/simulate-confusion", json={"count": 20, "document_id": document_id})
        assert first.status_code == 200, first.text
        assert first.json()["added_events"] == 20
        assert first.json()["simulated_students"] == 20
        with connect(app.state.confusion_service.database_path) as connection:
            events = connection.execute(
                """SELECT event_key, user_id, slide_id, concept_id, diagnosis_type
                   FROM confusion_events WHERE event_key LIKE 'demo-sim-pdf-%' ORDER BY event_key"""
            ).fetchall()
        assert len(events) == 20
        assert len({row["user_id"] for row in events}) == 20
        assert {row["slide_id"] for row in events} <= page_ids
        assert {row["concept_id"] for row in events} == {node_id}
        assert {row["diagnosis_type"] for row in events} == {"current_topic_support"}

        filtered = client.get(f"/api/dashboard/summary?document_id={document_id}").json()
        assert filtered["total_events"] == 20
        assert sum(row["count"] for row in filtered["by_slide"]) == 20
        concept = next(row for row in filtered["by_concept"] if row["concept_id"] == node_id)
        assert concept["direct_confusion_count"] == 20
        assert concept["prerequisite_gap_count"] == 0
        assert all("user_id" not in row for row in filtered["by_slide"] + filtered["by_concept"])

        replay = client.post("/api/demo/simulate-confusion", json={"count": 20, "document_id": document_id})
        assert replay.status_code == 200
        with connect(app.state.confusion_service.database_path) as connection:
            assert connection.execute(
                "SELECT COUNT(*) FROM confusion_events WHERE event_key LIKE 'demo-sim-pdf-%'"
            ).fetchone()[0] == 20
            genuine = connection.execute("SELECT COUNT(*) FROM confusion_events WHERE is_simulated = 0").fetchone()[0]
        cleared = client.post("/api/demo/reset-simulated-confusion")
        assert cleared.status_code == 200
        assert cleared.json()["removed_events"] == 20
        assert client.get(f"/api/dashboard/summary?document_id={document_id}").json()["total_events"] == 0
        assert client.get("/api/confusion/pulse").json()["total_events"] == before_pulse["total_events"]
        assert genuine == before_pulse["genuine_event_count"]
        assert client.get("/api/students/alex/progress").json()["total_xp"] == before_progress["total_xp"]
        assert app.state.confusion_service.slide_repository.get_slide(next(iter(page_ids))) is not None
        assert client.get(f"/api/modules/{DEMO_MODULE['id']}/documents").json()[0]["id"] == document_id
