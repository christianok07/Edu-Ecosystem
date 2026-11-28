"""Shared backend configuration values."""

import os
from pathlib import Path


MASTERY_THRESHOLD = 0.80
MENTORING_CAPACITY = int(os.environ.get("MENTORING_CAPACITY", "2"))
ASSESSMENT_QUESTION_XP = 20
CONCEPT_MASTERY_XP = 60
PEER_HELP_LEARNER_XP = 25
PEER_HELP_MENTOR_XP = 40
DATABASE_PATH = Path(os.environ.get(
    "EDU_ECOSYSTEM_DB_PATH",
    str(Path(__file__).resolve().parents[1] / "data" / "reply_demo.sqlite3"),
))
