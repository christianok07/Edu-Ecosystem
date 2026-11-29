"""Shared backend configuration values."""

import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # Local environments without optional dependency still use process env.
    load_dotenv = None

if load_dotenv is not None:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)


MASTERY_THRESHOLD = 0.80
MAX_PDF_UPLOAD_BYTES = 10 * 1024 * 1024
MENTORING_CAPACITY = int(os.environ.get("MENTORING_CAPACITY", "2"))
ASSESSMENT_QUESTION_XP = 20
CONCEPT_MASTERY_XP = 60
PEER_HELP_LEARNER_XP = 25
PEER_HELP_MENTOR_XP = 40
DATABASE_PATH = Path(os.environ.get(
    "EDU_ECOSYSTEM_DB_PATH",
    str(Path(__file__).resolve().parents[1] / "data" / "reply_demo.sqlite3"),
))

# Optional provider configuration. Deterministic mode remains the default.
LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "deterministic").strip().lower()
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b").strip()
GROQ_TIMEOUT_SECONDS = float(os.environ.get("GROQ_TIMEOUT_SECONDS", "20"))
