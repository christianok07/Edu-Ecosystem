"""Small SQLite connection and schema helpers."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from collections.abc import Iterator


@contextmanager
def connect(database_path: str | Path) -> Iterator[sqlite3.Connection]:
    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database(database_path: str | Path) -> None:
    with connect(database_path) as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('student', 'lecturer')),
                xp INTEGER NOT NULL DEFAULT 0 CHECK (xp >= 0),
                mentor_opt_in INTEGER NOT NULL DEFAULT 0,
                is_available INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS app_metadata (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS student_mastery (
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                concept_id TEXT NOT NULL,
                score REAL NOT NULL CHECK (score >= 0.0 AND score <= 1.0),
                evidence_source TEXT NOT NULL DEFAULT 'unverified',
                PRIMARY KEY (user_id, concept_id)
            );

            CREATE TABLE IF NOT EXISTS confusion_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_key TEXT UNIQUE,
                user_id TEXT NOT NULL REFERENCES users(id),
                slide_id INTEGER,
                concept_id TEXT NOT NULL,
                highlighted_term TEXT,
                diagnosis_type TEXT NOT NULL CHECK (
                    diagnosis_type IN (
                        'prerequisite_gap', 'current_topic_support',
                        'highlighted_concept_support', 'no_prerequisite_gap'
                    )
                ),
                is_simulated INTEGER NOT NULL DEFAULT 0 CHECK (is_simulated IN (0, 1)),
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_confusion_slide ON confusion_events(slide_id);
            CREATE INDEX IF NOT EXISTS idx_confusion_concept ON confusion_events(concept_id);

            CREATE TABLE IF NOT EXISTS assessments (
                id INTEGER PRIMARY KEY,
                concept_id TEXT NOT NULL,
                question TEXT NOT NULL,
                options_json TEXT NOT NULL,
                correct_index INTEGER NOT NULL CHECK (correct_index >= 0)
            );

            CREATE TABLE IF NOT EXISTS assessment_results (
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                assessment_id INTEGER NOT NULL REFERENCES assessments(id),
                is_correct INTEGER NOT NULL CHECK (is_correct IN (0, 1)),
                xp_awarded INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (user_id, assessment_id)
            );

            CREATE TABLE IF NOT EXISTS xp_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                amount INTEGER NOT NULL CHECK (amount > 0),
                reason TEXT NOT NULL,
                source_key TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS peer_help_interventions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                learner_id TEXT NOT NULL REFERENCES users(id),
                mentor_id TEXT NOT NULL REFERENCES users(id),
                concept_id TEXT NOT NULL,
                focus_concept_id TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('active', 'completed', 'unsuccessful')),
                successful INTEGER CHECK (successful IN (0, 1)),
                created_at TEXT NOT NULL,
                completed_at TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_peer_help_active_mentor
                ON peer_help_interventions(mentor_id, status);

            CREATE TABLE IF NOT EXISTS student_badges (
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                badge_id TEXT NOT NULL,
                awarded_at TEXT NOT NULL,
                PRIMARY KEY (user_id, badge_id)
            );
            """
        )
        _add_column(connection, "users", "mentor_opt_in", "INTEGER NOT NULL DEFAULT 0")
        _add_column(connection, "users", "is_available", "INTEGER NOT NULL DEFAULT 1")
        _add_column(connection, "student_mastery", "evidence_source", "TEXT NOT NULL DEFAULT 'unverified'")
        _migrate_confusion_diagnosis_types(connection)


def _add_column(connection: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    existing = {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}
    if column not in existing:
        connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def _migrate_confusion_diagnosis_types(connection: sqlite3.Connection) -> None:
    """Allow the new diagnosis value without discarding existing confusion events."""
    row = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'confusion_events'"
    ).fetchone()
    if row is None or "highlighted_concept_support" in (row["sql"] or ""):
        return

    connection.execute(
        """CREATE TABLE confusion_events_new (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_key TEXT UNIQUE,
            user_id TEXT NOT NULL REFERENCES users(id),
            slide_id INTEGER,
            concept_id TEXT NOT NULL,
            highlighted_term TEXT,
            diagnosis_type TEXT NOT NULL CHECK (
                diagnosis_type IN (
                    'prerequisite_gap', 'current_topic_support',
                    'highlighted_concept_support', 'no_prerequisite_gap'
                )
            ),
            is_simulated INTEGER NOT NULL DEFAULT 0 CHECK (is_simulated IN (0, 1)),
            created_at TEXT NOT NULL
        )"""
    )
    connection.execute(
        """INSERT INTO confusion_events_new
           (id, event_key, user_id, slide_id, concept_id, highlighted_term,
            diagnosis_type, is_simulated, created_at)
           SELECT id, event_key, user_id, slide_id, concept_id, highlighted_term,
                  diagnosis_type, is_simulated, created_at
           FROM confusion_events"""
    )
    connection.execute("DROP TABLE confusion_events")
    connection.execute("ALTER TABLE confusion_events_new RENAME TO confusion_events")
    connection.execute("CREATE INDEX idx_confusion_slide ON confusion_events(slide_id)")
    connection.execute("CREATE INDEX idx_confusion_concept ON confusion_events(concept_id)")
