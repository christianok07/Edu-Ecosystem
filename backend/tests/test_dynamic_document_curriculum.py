from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

import json
import hashlib
import sqlite3
from datetime import datetime, timezone

from app import config
from app.db import connect
from app.main import create_app
from app.seed_data import DEMO_MODULE
from test_document_upload_api import _pdf, _upload


@pytest.fixture(autouse=True)
def disable_external_provider_calls(monkeypatch):
    monkeypatch.setattr(config, "LLM_PROVIDER", "deterministic")
    monkeypatch.setattr(config, "GROQ_API_KEY", "")


def test_deterministic_analysis_uses_text_across_document_and_labels_fallback() -> None:
    from app.services.document_curriculum_service import DocumentCurriculumService

    pages = [
        {"page_number": 1, "text": "Probability axioms establish finite sample spaces and assign consistent values to events."},
        {"page_number": 2, "text": "An event is a subset of the sample space and probability is additive for disjoint events."},
        {"page_number": 3, "text": "Later lecture section explains conditional probability from observed events and their intersections."},
    ]
    result = DocumentCurriculumService._deterministic_analysis(pages, [])
    assert result["analysis_source"] == "deterministic"
    assert "Probability axioms" in result["topic_title"]
    assert "Later lecture section" in result["summary"]
    assert result["assessment_questions"] == []


def test_low_content_analysis_does_not_fabricate_a_summary() -> None:
    from app.services.document_curriculum_service import DocumentCurriculumService

    result = DocumentCurriculumService._deterministic_analysis([{"page_number": 1, "text": "Short note."}], [])
    assert result["analysis_source"] == "unavailable"
    assert result["assessment_questions"] == []
    assert result["summary"] == "Summary unavailable"


def test_formula_artifacts_do_not_become_student_summary() -> None:
    from app.services.document_curriculum_service import DocumentCurriculumService

    corrupted = "We toss a coinntimes and record the outcomesX1,. +X n)2 =E X 2− 1n2 E(X1 +. Foundations and Applications of AI 28 / 28"
    result = DocumentCurriculumService._deterministic_analysis([{"page_number": 28, "text": corrupted}], [])
    assert result["summary"] == "Summary unavailable"
    assert result["analysis_source"] == "unavailable"
    assert result["assessment_questions"] == []


def test_analysis_cleanup_removes_page_artifacts_and_repairs_word_boundaries() -> None:
    from app.services.document_curriculum_service import _clean_page_text

    pages = [
        {"page_number": 1, "text": "Statistics Lecture\nThe outcomesX1 are independent events.\nFoundations and Applications 1 / 2"},
        {"page_number": 2, "text": "Statistics Lecture\nVariance describes spread around the expected value.\nFoundations and Applications 2 / 2"},
    ]
    cleaned = "\n".join(item["text"] for item in _clean_page_text(pages))
    assert "Statistics Lecture" not in cleaned
    assert "Foundations and Applications" not in cleaned
    assert "outcomes X1" in cleaned


def test_deterministic_mode_does_not_turn_definition_fragments_into_a_quiz() -> None:
    from app.services.document_curriculum_service import DocumentCurriculumService, _sentences

    source = "Probability is a measure assigned to events in a sample space. An event is a subset of the sample space. Variance is the expected squared distance from the mean. A parameter is a numerical value used to describe a statistical model."
    assert DocumentCurriculumService._questions(_sentences(source), [{"page_number": 1, "text": source}]) == []


def test_upload_creates_persistent_dynamic_node_and_assessment_idempotently(tmp_path) -> None:
    database_path = tmp_path / "dynamic-curriculum.sqlite3"
    pages = [
        "Probability is the measure that assigns values to events in a finite sample space.",
        "An event is a subset of the sample space and probability is additive for disjoint events.",
        "Conditional probability is the chance of an event after another event has occurred.",
        "Variance is a measure of the expected squared deviation from the mean value.",
    ]
    app = create_app(database_path)
    with TestClient(app) as client:
        response = _upload(client, _pdf(pages), "week-one.pdf")
        assert response.status_code == 201, response.text
        document = response.json()["document"]
        concept_id = document["learning_concept_id"]
        assert document["topic_title"]
        assert "Conditional probability" in document["summary"]
        assert document["analysis_source"] == "deterministic"
        graph = client.get("/api/concepts/graph?user_id=alex").json()
        node = next(item for item in graph["nodes"] if item["id"] == concept_id)
        assert node["title"] == "week-one"
        assert node["source_type"] == "uploaded"
        assert node["document_id"] == document["id"]
        assert len(node["slide_ids"]) == 4
        assert node["mastery"] == 0.0
        assert node["state"] == "unlocked"
        questions = client.get(f"/api/assessments?concept_id={concept_id}").json()
        assert questions == []
        before_regen = client.get("/api/students/alex/progress").json()
        regenerated = client.post(
            f"/api/modules/{DEMO_MODULE['id']}/documents/{document['id']}/regenerate-analysis",
            data={"lecturer_id": "lecturer"},
        )
        assert regenerated.status_code == 200, regenerated.text
        assert regenerated.json()["assessment_status"] == "unavailable"
        assert regenerated.json()["assessment_count"] == 0
        assert client.get("/api/students/alex/progress").json()["total_xp"] == before_regen["total_xp"]
        graph = client.get("/api/concepts/graph?user_id=alex").json()
        assert next(item for item in graph["nodes"] if item["id"] == concept_id)["state"] == "unlocked"

    restarted = create_app(database_path)
    with TestClient(restarted) as client:
        graph = client.get("/api/concepts/graph?user_id=maya").json()
        nodes = [item for item in graph["nodes"] if item["id"] == concept_id]
        assert len(nodes) == 1
        assert nodes[0]["state"] == "unlocked"
        assessments = client.get(f"/api/assessments?concept_id={concept_id}").json()
        assert assessments == []
        duplicate = _upload(client, _pdf(pages), "renamed.pdf")
        assert duplicate.status_code == 400
        graph = client.get("/api/concepts/graph?user_id=maya").json()
        assert sum(item["id"].startswith("uploaded_") for item in graph["nodes"]) == 1


def test_document_prerequisites_are_suggestions_until_lecturer_confirms(tmp_path) -> None:
    app = create_app(tmp_path / "document-edges.sqlite3")
    with TestClient(app) as client:
        first = _upload(client, _pdf([
            "Probability axioms establish finite sample spaces and assign consistent values to events."
        ]), "axioms.pdf")
        assert first.status_code == 201
        first_document = first.json()["document"]
        first_title = first_document["topic_title"]
        second_text = (
            f"Before studying density functions, the prerequisite {first_title} provides the required base. "
            "Students should understand the axioms first because this topic relies on that foundation."
        )
        second = _upload(client, _pdf([second_text]), "densities.pdf")
        assert second.status_code == 201
        docs = client.get(f"/api/modules/{DEMO_MODULE['id']}/documents").json()
        suggestions = [edge for doc in docs for edge in doc["prerequisite_relationships"] if edge["status"] == "suggested"]
        assert suggestions
        edge = suggestions[0]
        graph = client.get("/api/concepts/graph?user_id=alex").json()
        uploaded_nodes = [item for item in graph["nodes"] if item.get("source_type") == "uploaded"]
        assert len(uploaded_nodes) == 2
        assert {item["title"] for item in uploaded_nodes} == {"axioms", "densities"}
        assert not any(item["source"] == edge["prerequisite_concept_id"] and item["target"] == edge["dependent_concept_id"] for item in graph["edges"])
        response = client.patch(
            f"/api/modules/{DEMO_MODULE['id']}/prerequisites/{edge['edge_id']}/confirm",
            json={"lecturer_id": "lecturer"},
        )
        assert response.status_code == 200, response.text
        graph = client.get("/api/concepts/graph?user_id=alex").json()
        assert any(item["source"] == edge["prerequisite_concept_id"] and item["target"] == edge["dependent_concept_id"] for item in graph["edges"])
        target = next(item for item in graph["nodes"] if item["id"] == edge["dependent_concept_id"])
        assert target["state"] == "locked"
        reverse = [{"prerequisite_document_id": edge["dependent_document_id"],
                    "dependent_document_id": edge["prerequisite_document_id"],
                    "source": "deterministic", "evidence": "explicit dependency"}]
        assert app.state.document_curriculum_service.validate_suggestions(reverse, "unused") == []


def test_analysis_uses_deterministic_fallback_without_groq_by_default(monkeypatch, tmp_path) -> None:
    from app.services.document_curriculum_service import DocumentCurriculumService
    from app.services.graph_service import build_concept_graph
    from app.services.slide_repository import SlideRepository

    monkeypatch.setattr(config, "LLM_PROVIDER", "deterministic")
    monkeypatch.setattr(config, "GROQ_API_KEY", "")
    service = DocumentCurriculumService(SlideRepository(str(tmp_path / "unused.sqlite3")), build_concept_graph())
    result = service.analyze([{"page_number": 1, "text": "A sufficiently detailed sentence explains the probability topic with several useful words. A second complete sentence adds a coherent explanation of the lecture material. A third complete sentence contributes another relevant detail about the topic."}], [])
    assert result["analysis_source"] == "deterministic"


def test_legacy_uploaded_document_is_migrated_and_backfilled_without_replacing_slides(tmp_path) -> None:
    from app.db import connect, initialize_database
    from app.services.confusion_service import ConfusionService
    from app.services.document_curriculum_service import DocumentCurriculumService

    path = tmp_path / "legacy-upload.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.executescript("""
            CREATE TABLE users (id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL, xp INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE modules (id TEXT PRIMARY KEY, title TEXT NOT NULL);
            CREATE TABLE documents (
                id TEXT PRIMARY KEY, module_id TEXT NOT NULL REFERENCES modules(id), concept_id TEXT NOT NULL,
                original_filename TEXT NOT NULL, uploader_id TEXT NOT NULL REFERENCES users(id),
                file_size INTEGER NOT NULL, page_count INTEGER NOT NULL, sha256 TEXT NOT NULL,
                uploaded_at TEXT NOT NULL, pdf_bytes BLOB NOT NULL
            );
            INSERT INTO users VALUES ('lecturer', 'Lecturer', 'lecturer', 0);
            INSERT INTO users VALUES ('alex', 'Alex Chen', 'student', 321);
            INSERT INTO modules VALUES ('probability_statistics', 'Probability and Statistics');
        """)
    initialize_database(path)
    old_pdf = b"%PDF-old"
    with connect(path) as connection:
        connection.execute(
            """INSERT INTO documents(id, module_id, concept_id, original_filename, uploader_id,
               file_size, page_count, sha256, uploaded_at, pdf_bytes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            ("legacy-doc", DEMO_MODULE["id"], "pdf", "legacy.pdf", "lecturer", len(old_pdf), 1,
             hashlib.sha256(old_pdf).hexdigest(), datetime.now(timezone.utc).isoformat(), old_pdf),
        )
        connection.execute("""INSERT INTO slides(id, module_id, slide_number, slide_order, concept_id, title,
            content_md, key_terms_json, source_type, document_id, page_number)
            VALUES (11, ?, 11, 11, 'pdf', 'legacy.pdf page 1', ?, '[]', 'uploaded', 'legacy-doc', 1)""",
            (DEMO_MODULE["id"], "A probability density function describes a continuous random variable and its event probabilities."),
        )
        connection.execute("INSERT INTO student_mastery(user_id, concept_id, score, evidence_source) VALUES ('alex', 'prob_basics', 0.87, 'assessment')")

    service = ConfusionService(path)
    service.initialize()
    curriculum = DocumentCurriculumService(service.slide_repository, service.graph)
    curriculum.initialize()
    with connect(path) as connection:
        document = connection.execute("SELECT * FROM documents WHERE id = 'legacy-doc'").fetchone()
        slide = connection.execute("SELECT id, content_md FROM slides WHERE document_id = 'legacy-doc'").fetchone()
        mastery = connection.execute("SELECT score FROM student_mastery WHERE user_id = 'alex' AND concept_id = 'prob_basics'").fetchone()[0]
        xp = connection.execute("SELECT xp FROM users WHERE id = 'alex'").fetchone()[0]
        assessment_count = connection.execute("SELECT COUNT(*) FROM assessments WHERE concept_id = ?", (document["learning_concept_id"],)).fetchone()[0]
    assert document["learning_concept_id"] == "uploaded_legacydoc"
    assert document["topic_title"]
    assert document["analysis_source"] == "unavailable"
    assert next(node for node in curriculum.graph.skill_tree()["nodes"] if node["id"] == "uploaded_legacydoc")["title"] == "legacy"
    assert slide["id"] == 11
    assert "probability density function" in slide["content_md"]
    assert mastery == 0.87
    assert xp == 321
    assert assessment_count == 0
    curriculum.initialize()
    with connect(path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM assessments WHERE concept_id = ?", (document["learning_concept_id"],)).fetchone()[0] == 0


def test_groq_analysis_receives_full_page_text_and_validates_grounded_summary(monkeypatch, tmp_path) -> None:
    from app.services.document_curriculum_service import DocumentCurriculumService
    from app.services.graph_service import build_concept_graph
    from app.services.slide_repository import SlideRepository

    pages = [
        {"page_number": 1, "text": "Probability axioms define the foundations of events in finite sample spaces."},
        {"page_number": 2, "text": "Conditional probability updates event likelihood after observing new information."},
        {"page_number": 50, "text": "The final lecture section reviews how probability models describe observed statistical outcomes."},
    ]
    observed = {}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps({
                "topic_title": "Probability axioms and events",
                "summary": "Probability axioms define the foundations of events in finite sample spaces. Conditional probability updates event likelihood after observing new information. Statistical models describe the outcomes observed in data.",
                "prerequisites": [], "assessment_questions": [],
            })}}]}

    def fake_post(url, **kwargs):
        observed["url"] = url
        observed["prompt"] = kwargs["json"]["messages"][1]["content"]
        observed["timeout"] = kwargs["timeout"]
        observed["max_tokens"] = kwargs["json"]["max_tokens"]
        return Response()

    monkeypatch.setattr(config, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(config, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr("app.services.document_curriculum_service.httpx.post", fake_post)
    service = DocumentCurriculumService(SlideRepository(str(tmp_path / "groq.sqlite3")), build_concept_graph())
    result = service.analyze(pages, [])
    assert result["analysis_source"] == "groq"
    assert "Conditional probability updates" in observed["prompt"]
    assert "final lecture section" in observed["prompt"]
    assert observed["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert observed["max_tokens"] >= 2000


def test_groq_timeout_uses_reliable_deterministic_fallback(monkeypatch, tmp_path) -> None:
    import httpx
    from app.services.document_curriculum_service import DocumentCurriculumService
    from app.services.graph_service import build_concept_graph
    from app.services.slide_repository import SlideRepository

    monkeypatch.setattr(config, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(config, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr("app.services.document_curriculum_service.httpx.post", lambda *args, **kwargs: (_ for _ in ()).throw(httpx.TimeoutException("timeout")))
    service = DocumentCurriculumService(SlideRepository(str(tmp_path / "timeout.sqlite3")), build_concept_graph())
    pages = [
        {"page_number": 1, "text": "Probability models assign numerical values to events within finite sample spaces."},
        {"page_number": 2, "text": "Conditional probability updates event likelihood after new information is observed."},
        {"page_number": 3, "text": "Statistical models describe patterns in observed sample outcomes."},
    ]
    result = service.analyze(pages, [])
    assert result["analysis_source"] == "deterministic"
    assert "timed out" in result["analysis_diagnostics"]
    import re
    assert 3 <= len(re.findall(r"[.!?](?:\s|$)", result["summary"])) <= 5


@pytest.mark.parametrize(("status", "diagnostic"), [
    (401, "authentication failed"),
    (404, "model or endpoint was not found"),
    (429, "rate limit or quota was reached"),
])
def test_groq_http_failure_categories_are_visible_in_fallback_diagnostics(monkeypatch, tmp_path, status, diagnostic) -> None:
    import httpx
    from app.services.document_curriculum_service import DocumentCurriculumService
    from app.services.graph_service import build_concept_graph
    from app.services.slide_repository import SlideRepository

    pages = [
        {"page_number": 1, "text": "Probability models assign values to events in finite sample spaces."},
        {"page_number": 2, "text": "Conditional probability updates event likelihood after observations."},
        {"page_number": 3, "text": "Statistical models describe patterns in observed sample outcomes."},
    ]
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    response = httpx.Response(status, request=request)

    def fail_request(*args, **kwargs):
        raise httpx.HTTPStatusError("provider error", request=request, response=response)

    monkeypatch.setattr(config, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(config, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr("app.services.document_curriculum_service.httpx.post", fail_request)
    service = DocumentCurriculumService(SlideRepository(str(tmp_path / f"http-{status}.sqlite3")), build_concept_graph())
    result = service.analyze(pages, [])
    assert result["analysis_source"] == "deterministic"
    assert diagnostic in result["analysis_diagnostics"]


def test_groq_assessment_requires_source_backed_options_and_evidence(monkeypatch, tmp_path) -> None:
    from app.services.document_curriculum_service import DocumentCurriculumService
    from app.services.graph_service import build_concept_graph
    from app.services.slide_repository import SlideRepository

    pages = [
        {"page_number": 1, "text": "Probability is a measure assigned to events in a sample space."},
        {"page_number": 2, "text": "An event is a subset of the sample space used for probability calculations."},
        {"page_number": 3, "text": "Variance is the expected squared distance from the mean value."},
        {"page_number": 4, "text": "A parameter is a numerical value that describes a statistical model."},
    ]
    statements = [page["text"] for page in pages]

    class Response:
        def raise_for_status(self): return None
        def json(self):
            return {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps({
                "topic_title": "Probability and sample spaces",
                "summary": "Probability is a measure assigned to events in a sample space. An event is a subset of the sample space used for probability calculations. Variance describes expected squared distance from the mean value.",
                "prerequisites": [], "assessment_questions": [{
                    "question": "How should a student interpret an event in the lecture's probability model?",
                    "options": ["a subset of possible outcomes used to specify an event", "a measure assigned to outcomes in a sample space", "the expected squared distance from a mean value", "a numerical value describing a statistical model"],
                    "correct_index": 0, "supporting_evidence": statements[1],
                }],
            })}}]}

    monkeypatch.setattr(config, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(config, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr("app.services.document_curriculum_service.httpx.post", lambda *args, **kwargs: Response())
    service = DocumentCurriculumService(SlideRepository(str(tmp_path / "grounded-quiz.sqlite3")), build_concept_graph())
    result = service.analyze(pages, [])
    assert result["analysis_source"] == "groq"
    assert result["assessment_source"] == "groq"
    assert len(result["assessment_questions"]) == 1
    question = result["assessment_questions"][0]
    assert question["supporting_evidence"] in " ".join(statements)
    assert question["supporting_page_number"] == 2
    assert len(question["options"]) == 4


def test_uploaded_groq_assessment_persists_page_evidence_and_uses_existing_xp_rules(monkeypatch, tmp_path) -> None:
    app = create_app(tmp_path / "groq-assessment-upload.sqlite3")
    pages = [
        "Probability is a measure assigned to events in a sample space.",
        "An event is a subset of the sample space used for probability calculations.",
        "Variance is the expected squared distance from the mean value.",
        "A parameter is a numerical value that describes a statistical model.",
    ]
    options = [
        "a subset of possible outcomes used to specify an event",
        "a measure assigned to outcomes in a sample space",
        "the expected squared distance from a mean value",
        "a numerical value describing a statistical model",
    ]

    class Response:
        def raise_for_status(self): return None
        def json(self):
            return {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps({
                "topic_title": "Probability and statistical definitions",
                "summary": "Probability is a measure assigned to events in a sample space. An event is a subset of the sample space used for probability calculations. Variance describes expected squared distance from a mean value.",
                "prerequisites": [], "assessment_questions": [{
                    "question": "How should a student interpret an event in the lecture's probability model?",
                    "options": options, "correct_index": 0,
                    "supporting_evidence": pages[1], "supporting_page_number": 2,
                }],
            })}}]}

    monkeypatch.setattr(config, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(config, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr("app.services.document_curriculum_service.httpx.post", lambda *args, **kwargs: Response())
    with TestClient(app) as client:
        uploaded = _upload(client, _pdf(pages), "statistics-notes.pdf")
        assert uploaded.status_code == 201, uploaded.text
        node_id = uploaded.json()["document"]["learning_concept_id"]
        questions = client.get(f"/api/assessments?concept_id={node_id}").json()
        assert len(questions) == 1
        assert len(questions[0]["options"]) == 4
        with connect(app.state.confusion_service.database_path) as connection:
            evidence = connection.execute(
                "SELECT supporting_evidence, supporting_page_number, generation_source, is_active FROM assessments WHERE id = ?",
                (questions[0]["id"],),
            ).fetchone()
        assert evidence["supporting_evidence"] == pages[1]
        assert evidence["supporting_page_number"] == 2
        assert evidence["generation_source"] == "groq"
        assert evidence["is_active"] == 1
        submission = {"user_id": "alex", "concept_id": node_id,
                      "answers": [{"assessment_id": questions[0]["id"], "selected_index": 0}]}
        first = client.post("/api/assessments/submit", json=submission)
        second = client.post("/api/assessments/submit", json=submission)
        assert first.status_code == 200
        assert first.json()["xp_earned"] == 80
        assert second.status_code == 200
        assert second.json()["xp_earned"] == 0
        regenerated = client.post(
            f"/api/modules/{DEMO_MODULE['id']}/documents/{uploaded.json()['document']['id']}/regenerate-analysis",
            data={"lecturer_id": "lecturer"},
        )
        assert regenerated.status_code == 200, regenerated.text
        assert regenerated.json()["assessment_status"] == "preserved_existing_progress"
        assert regenerated.json()["assessment_count"] == 1


def test_startup_hides_corrupt_legacy_summary_and_retires_generic_question_without_losing_history(tmp_path) -> None:
    from app.db import connect

    path = tmp_path / "bad-legacy-content.sqlite3"
    app = create_app(path)
    corrupted = "We toss a coinntimes and record the outcomesX1,. +X n)2 =E X 2- 1n2 E(X1 +. Foundations and Applications of AI 28 / 28"
    with TestClient(app) as client:
        uploaded = _upload(client, _pdf([corrupted]), "statistics.pdf")
        assert uploaded.status_code == 201, uploaded.text
        document = uploaded.json()["document"]
        concept_id = document["learning_concept_id"]
        assert document["summary"] == "Summary unavailable"
        with connect(path) as connection:
            assessment_id = int(connection.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM assessments").fetchone()[0])
            connection.execute(
                """INSERT INTO assessments(id, concept_id, question, options_json, correct_index)
                   VALUES (?, ?, ?, ?, 0)""",
                (assessment_id, concept_id, "Which statement is supported by this uploaded lecture?",
                 json.dumps(["We toss a coinntimes and record the outcomesX1,.",
                             "The lecture states the opposite of this statement.",
                             "The lecture says this topic is unrelated to its subject.", "None of the above"])),
            )
            connection.execute(
                "INSERT INTO assessment_results(user_id, assessment_id, is_correct, xp_awarded, updated_at) VALUES ('alex', ?, 1, 20, 'now')",
                (assessment_id,),
            )
            connection.execute("UPDATE users SET xp = xp + 20 WHERE id = 'alex'")
            xp_before = int(connection.execute("SELECT xp FROM users WHERE id = 'alex'").fetchone()[0])

    restarted = create_app(path)
    with TestClient(restarted) as client:
        documents = client.get(f"/api/modules/{DEMO_MODULE['id']}/documents").json()
        document = next(item for item in documents if item["id"] == document["id"])
        assert document["summary"] == "Summary unavailable"
        assert document["analysis_source"] == "unavailable"
        assert "failed current readability" in document["analysis_diagnostics"]
        assert client.get(f"/api/assessments?concept_id={concept_id}").json() == []
        rejected = client.post("/api/assessments/submit", json={
            "user_id": "alex", "concept_id": concept_id,
            "answers": [{"assessment_id": assessment_id, "selected_index": 0}],
        })
        assert rejected.status_code == 404
        with connect(path) as connection:
            retired = connection.execute("SELECT is_active, generation_source FROM assessments WHERE id = ?", (assessment_id,)).fetchone()
            history = connection.execute("SELECT COUNT(*) FROM assessment_results WHERE assessment_id = ?", (assessment_id,)).fetchone()[0]
            xp_after = connection.execute("SELECT xp FROM users WHERE id = 'alex'").fetchone()[0]
        assert retired["is_active"] == 0
        assert retired["generation_source"] == "legacy"
        assert history == 1
        assert xp_after == xp_before


def test_groq_rejects_assessment_with_ungrounded_answer_choice(monkeypatch, tmp_path) -> None:
    from app.services.document_curriculum_service import DocumentCurriculumService
    from app.services.graph_service import build_concept_graph
    from app.services.slide_repository import SlideRepository

    pages = [
        {"page_number": 1, "text": "Probability is a measure assigned to events in a sample space."},
        {"page_number": 2, "text": "An event is a subset of the sample space used for probability calculations."},
        {"page_number": 3, "text": "Variance is the expected squared distance from the mean value."},
        {"page_number": 4, "text": "A parameter is a numerical value that describes a statistical model."},
    ]

    class Response:
        def raise_for_status(self): return None
        def json(self):
            return {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps({
                "topic_title": "Probability and sample spaces",
                "summary": "Probability is a measure assigned to events in a sample space. An event is a subset of the sample space used for probability calculations. Variance describes expected squared distance from the mean value.",
                "prerequisites": [], "assessment_questions": [{
                    "question": "How does the lecture define probability for an event?", "options": ["a measure assigned to events in a sample space", "A fabricated claim from outside the notes.", "the expected squared distance from a mean value", "a numerical value that describes a statistical model"],
                    "correct_index": 0, "supporting_evidence": pages[0]["text"],
                }],
            })}}]}

    monkeypatch.setattr(config, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(config, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr("app.services.document_curriculum_service.httpx.post", lambda *args, **kwargs: Response())
    result = DocumentCurriculumService(SlideRepository(str(tmp_path / "invalid-quiz.sqlite3")), build_concept_graph()).analyze(pages, [])
    assert result["assessment_source"] == "unavailable"
    assert result["assessment_questions"] == []
