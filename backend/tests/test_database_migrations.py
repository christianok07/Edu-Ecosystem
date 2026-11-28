import sqlite3

from app.db import connect
from app.services.confusion_service import ConfusionService


def test_additive_migration_preserves_existing_task_1_to_4_data(tmp_path) -> None:
    path = tmp_path / "legacy.sqlite3"
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE users (id TEXT PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL, xp INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE student_mastery (
            user_id TEXT NOT NULL, concept_id TEXT NOT NULL, score REAL NOT NULL,
            PRIMARY KEY(user_id, concept_id)
        );
        CREATE TABLE confusion_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, event_key TEXT UNIQUE, user_id TEXT NOT NULL,
            slide_id INTEGER, concept_id TEXT NOT NULL, highlighted_term TEXT,
            diagnosis_type TEXT NOT NULL, is_simulated INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL
        );
        INSERT INTO users(id, name, role, xp) VALUES ('alex', 'Alex Chen', 'student', 120);
        INSERT INTO student_mastery(user_id, concept_id, score) VALUES ('alex', 'prob_basics', 0.92);
        INSERT INTO confusion_events(event_key, user_id, slide_id, concept_id, highlighted_term,
                                    diagnosis_type, is_simulated, created_at)
        VALUES ('old-task4-event', 'alex', 1, 'prob_basics', 'sample space',
                'current_topic_support', 0, '2026-01-01T12:00:00+00:00');
        """
    )
    connection.commit()
    connection.close()

    ConfusionService(path).initialize()
    with connect(path) as migrated:
        event_count = migrated.execute("SELECT COUNT(*) FROM confusion_events WHERE event_key = 'old-task4-event'").fetchone()[0]
        migrated.execute(
            """INSERT INTO confusion_events(event_key, user_id, concept_id, diagnosis_type, created_at)
               VALUES ('highlighted-support', 'alex', 'pdf', 'highlighted_concept_support', '2026-01-02T00:00:00+00:00')"""
        )
        new_diagnosis_count = migrated.execute(
            "SELECT COUNT(*) FROM confusion_events WHERE diagnosis_type = 'highlighted_concept_support'"
        ).fetchone()[0]
        old_score = migrated.execute(
            "SELECT score, evidence_source FROM student_mastery WHERE user_id = 'alex' AND concept_id = 'prob_basics'"
        ).fetchone()
        user_columns = {row["name"] for row in migrated.execute("PRAGMA table_info(users)")}
    assert event_count == 1
    assert new_diagnosis_count == 1
    assert old_score["score"] == 0.92
    assert old_score["evidence_source"] == "assessment"
    assert {"mentor_opt_in", "is_available"} <= user_columns
