import hashlib
import json
import sqlite3

import pytest

from app.config import MAX_PDF_UPLOAD_BYTES
from app.db import connect
from app.seed_data import DEMO_MODULE, SLIDES
from app.services.confusion_service import ConfusionService
from app.services.slide_repository import SlideRepository


def _initialized_service(database_path) -> ConfusionService:
    service = ConfusionService(database_path)
    service.initialize()
    return service


def test_existing_database_migration_preserves_progress_and_confusion_data(tmp_path) -> None:
    database_path = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(database_path) as connection:
        connection.executescript(
            """
            CREATE TABLE users (id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL,
                                xp INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE student_mastery (
                user_id TEXT NOT NULL, concept_id TEXT NOT NULL, score REAL NOT NULL,
                PRIMARY KEY (user_id, concept_id)
            );
            CREATE TABLE confusion_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT, event_key TEXT UNIQUE,
                user_id TEXT NOT NULL, slide_id INTEGER, concept_id TEXT NOT NULL,
                highlighted_term TEXT, diagnosis_type TEXT NOT NULL,
                is_simulated INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL
            );
            CREATE TABLE assessments (
                id INTEGER PRIMARY KEY, concept_id TEXT NOT NULL, question TEXT NOT NULL,
                options_json TEXT NOT NULL, correct_index INTEGER NOT NULL
            );
            INSERT INTO users VALUES ('alex', 'Alex Chen', 'student', 120);
            INSERT INTO student_mastery VALUES ('alex', 'prob_basics', 0.91);
            INSERT INTO assessments VALUES (999, 'pdf', 'Legacy question', '["a", "b"]', 1);
            INSERT INTO confusion_events(event_key, user_id, slide_id, concept_id,
                                         highlighted_term, diagnosis_type, created_at)
            VALUES ('legacy-event', 'alex', 1, 'prob_basics', 'sample space',
                    'current_topic_support', '2026-01-01T12:00:00+00:00');
            """
        )

    service = _initialized_service(database_path)
    repository = service.slide_repository
    with connect(database_path) as connection:
        module_count = connection.execute("SELECT COUNT(*) FROM modules").fetchone()[0]
        slide_count = connection.execute("SELECT COUNT(*) FROM slides").fetchone()[0]
        mastery = connection.execute(
            "SELECT score FROM student_mastery WHERE user_id = 'alex' AND concept_id = 'prob_basics'"
        ).fetchone()[0]
        event_count = connection.execute(
            "SELECT COUNT(*) FROM confusion_events WHERE event_key = 'legacy-event'"
        ).fetchone()[0]
        legacy_assessment = connection.execute(
            "SELECT question, options_json, correct_index FROM assessments WHERE id = 999"
        ).fetchone()
        document_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(documents)")
        }

    assert module_count == 1
    assert slide_count == 10
    assert mastery == 0.91
    assert event_count == 1
    assert tuple(legacy_assessment) == ("Legacy question", '["a", "b"]', 1)
    assert {
        "id", "module_id", "concept_id", "original_filename", "uploader_id",
        "file_size", "page_count", "sha256", "uploaded_at", "pdf_bytes",
    } <= document_columns
    assert repository.get_slide(1) is not None


def test_seeded_slide_ids_and_original_content_remain_unchanged(tmp_path) -> None:
    service = _initialized_service(tmp_path / "seed.sqlite3")
    stored = service.slide_repository.list_slides()

    assert [slide["id"] for slide in stored] == list(range(1, 11))
    assert [slide["id"] for slide in stored] == [int(slide["id"]) for slide in SLIDES]
    for saved, original in zip(stored, SLIDES, strict=True):
        assert saved["module_id"] == DEMO_MODULE["id"]
        assert saved["slide_number"] == original["slide_number"]
        assert saved["slide_order"] == original["slide_number"]
        assert saved["concept_id"] == original["concept_id"]
        assert saved["title"] == original["title"]
        assert saved["content_md"] == original["content_md"]
        assert saved["key_terms"] == original["key_terms"]
        assert saved["source_type"] == "seed"
        assert saved["document_id"] is None
        assert saved["page_number"] is None


def test_repeated_initialization_does_not_duplicate_module_or_slides(tmp_path) -> None:
    database_path = tmp_path / "repeat.sqlite3"
    service = _initialized_service(database_path)
    service.initialize()

    with connect(database_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM modules").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM slides").fetchone()[0] == 10
        assert connection.execute(
            "SELECT COUNT(*) FROM slides WHERE source_type = 'seed'"
        ).fetchone()[0] == 10


def test_startup_normalizes_existing_uploaded_text_without_changing_ids_or_page_metadata(tmp_path) -> None:
    database_path = tmp_path / "normalize-existing-upload.sqlite3"
    service = _initialized_service(database_path)
    document_id = "format-doc"
    pdf_bytes = b"%PDF-1.4 synthetic stored bytes"
    raw_text = "With\u03b5=1/4, estimatorfails to be consistent. E[X]=p."
    with connect(database_path) as connection:
        connection.execute(
            """INSERT INTO documents(id, module_id, concept_id, original_filename, uploader_id,
               file_size, page_count, sha256, uploaded_at, pdf_bytes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                document_id, DEMO_MODULE["id"], "variance", "convergence.pdf", "lecturer",
                len(pdf_bytes), 1, hashlib.sha256(pdf_bytes).hexdigest(),
                "2026-11-29T12:00:00+00:00", pdf_bytes,
            ),
        )
        connection.execute(
            """INSERT INTO slides(module_id, slide_number, slide_order, concept_id, title,
               content_md, key_terms_json, source_type, document_id, page_number)
               VALUES (?, 11, 11, 'variance', ?, ?, '[]', 'uploaded', ?, 7)""",
            (DEMO_MODULE["id"], "convergence.pdf — page 7", raw_text, document_id),
        )
        original_id = connection.execute(
            "SELECT id FROM slides WHERE document_id = ?", (document_id,)
        ).fetchone()["id"]

    service.initialize()
    slide = service.slide_repository.get_slide(original_id)
    expected = "With \u03b5=1/4, estimator fails to be consistent. E[X]=p."
    assert slide["content_md"] == expected
    assert slide["id"] == original_id
    assert slide["document_id"] == document_id
    assert slide["page_number"] == 7
    with connect(database_path) as connection:
        assert connection.execute(
            "SELECT content_md FROM slides WHERE id = ?", (original_id,)
        ).fetchone()["content_md"] == expected

    service.initialize()
    assert service.slide_repository.get_slide(original_id)["content_md"] == expected


def test_repository_filters_by_module_and_concept_and_looks_up_id(tmp_path) -> None:
    service = _initialized_service(tmp_path / "repository.sqlite3")
    repository = service.slide_repository

    assert len(repository.list_slides(module_id=DEMO_MODULE["id"])) == 10
    pdf_slides = repository.list_slides(concept_id="pdf")
    assert [slide["id"] for slide in pdf_slides] == [3, 4]
    assert all(slide["module_id"] == DEMO_MODULE["id"] for slide in pdf_slides)
    assert repository.get_slide(8)["title"] == SLIDES[7]["title"]
    assert repository.get_slide(999) is None
    assert repository.get_all_slides() == repository.list_slides()
    assert repository.list_slides(module_id="missing-module") == []


def test_demo_reset_preserves_uploaded_document_and_slide(tmp_path) -> None:
    database_path = tmp_path / "reset-preserves-upload.sqlite3"
    service = _initialized_service(database_path)
    pdf_bytes = b"%PDF-1.4 minimal test payload"
    document_id = "test-doc-stable-id"
    with connect(database_path) as connection:
        connection.execute(
            """INSERT INTO documents
               (id, module_id, concept_id, original_filename, uploader_id,
                file_size, page_count, sha256, uploaded_at, pdf_bytes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                document_id, DEMO_MODULE["id"], "pdf", "Density Notes.pdf", "lecturer",
                len(pdf_bytes), 1, hashlib.sha256(pdf_bytes).hexdigest(),
                "2026-11-29T12:00:00+00:00", pdf_bytes,
            ),
        )
        connection.execute(
            """INSERT INTO slides
               (module_id, slide_number, slide_order, concept_id, title, content_md,
                key_terms_json, source_type, document_id, page_number)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'uploaded', ?, ?)""",
            (
                DEMO_MODULE["id"], 11, 11, "pdf", "Density Notes.pdf — page 1",
                "A persisted PDF page about density.", json.dumps(["density"]),
                document_id, 1,
            ),
        )
        uploaded_slide_id = connection.execute(
            "SELECT id FROM slides WHERE document_id = ? AND page_number = 1", (document_id,)
        ).fetchone()[0]

    service.reset_demo_data()
    slide = service.slide_repository.get_slide(uploaded_slide_id)
    with connect(database_path) as connection:
        document = connection.execute(
            "SELECT original_filename, pdf_bytes FROM documents WHERE id = ?", (document_id,)
        ).fetchone()

    assert slide is not None
    assert slide["source_type"] == "uploaded"
    assert slide["document_id"] == document_id
    assert slide["page_number"] == 1
    assert document["original_filename"] == "Density Notes.pdf"
    assert bytes(document["pdf_bytes"]) == pdf_bytes


def test_document_pdf_blob_size_is_bounded_by_database_constraint(tmp_path) -> None:
    assert MAX_PDF_UPLOAD_BYTES == 10 * 1024 * 1024
    database_path = tmp_path / "bounded-pdf.sqlite3"
    _initialized_service(database_path)
    with pytest.raises(sqlite3.IntegrityError):
        with connect(database_path) as connection:
            connection.execute(
                """INSERT INTO documents
                   (id, module_id, concept_id, original_filename, uploader_id,
                    file_size, page_count, sha256, uploaded_at, pdf_bytes)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    "too-large", DEMO_MODULE["id"], "pdf", "too-large.pdf", "lecturer",
                    MAX_PDF_UPLOAD_BYTES + 1, 1, "0" * 64,
                    "2026-11-29T12:00:00+00:00", b"x",
                ),
            )
