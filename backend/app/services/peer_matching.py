"""Assessment-backed peer eligibility, ranking, and lightweight support tracking."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import (
    DATABASE_PATH,
    MASTERY_THRESHOLD,
    MENTORING_CAPACITY,
    PEER_HELP_LEARNER_XP,
    PEER_HELP_MENTOR_XP,
)
from app.db import connect
from app.services.confusion_service import ConfusionService
from app.services.graph_service import ConceptGraph, build_concept_graph
from app.services.xp_service import award_xp


class PeerMatchError(Exception):
    """A requested demo peer-help assignment cannot be created."""


class PeerMatchingService:
    def __init__(
        self,
        database_path: str | Path = DATABASE_PATH,
        graph: ConceptGraph | None = None,
        mentoring_capacity: int = MENTORING_CAPACITY,
    ) -> None:
        if mentoring_capacity < 1:
            raise ValueError("mentoring_capacity must be at least 1")
        self.database_path = database_path
        self.graph = graph or build_concept_graph()
        self.mentoring_capacity = mentoring_capacity
        self.confusion = ConfusionService(database_path, self.graph)

    def match(
        self,
        user_id: str,
        concept_id: str,
        highlighted_term: str | None = None,
        slide_id: int | None = None,
    ) -> dict[str, Any]:
        diagnosis = self.confusion.diagnose_context(
            user_id, concept_id, highlighted_term, slide_id
        )
        focus = diagnosis["focus_concept_id"]
        required = [*self.graph.prerequisite_ancestors(focus), focus]
        with connect(self.database_path) as connection:
            matches = self._eligible_mentors(connection, user_id, focus, required)
        return {
            "diagnosis": {
                "type": diagnosis["type"],
                "focus_concept_id": focus,
            },
            "required_concepts": required,
            "matches": matches,
        }

    def _eligible_mentors(
        self,
        connection: Any,
        requester_id: str,
        focus_concept_id: str,
        required_concepts: list[str],
    ) -> list[dict[str, Any]]:
        users = connection.execute(
            """SELECT id, name, xp, mentor_opt_in, is_available
               FROM users WHERE role = 'student' AND is_simulation_persona = 0 AND id != ?""",
            (requester_id,),
        ).fetchall()
        eligible: list[tuple[tuple[float, float, int, int, str], dict[str, Any]]] = []
        for user in users:
            if not user["mentor_opt_in"] or not user["is_available"]:
                continue
            load = connection.execute(
                """SELECT COUNT(*) FROM peer_help_interventions
                   WHERE mentor_id = ? AND status = 'active'""",
                (user["id"],),
            ).fetchone()[0]
            if load >= self.mentoring_capacity:
                continue
            marks = connection.execute(
                f"""SELECT concept_id, score FROM student_mastery
                    WHERE user_id = ? AND evidence_source = 'assessment'
                      AND concept_id IN ({','.join('?' for _ in required_concepts)})""",
                (user["id"], *required_concepts),
            ).fetchall()
            mastery = {row["concept_id"]: float(row["score"]) for row in marks}
            if any(mastery.get(concept_id, 0.0) < MASTERY_THRESHOLD for concept_id in required_concepts):
                continue

            focus_score = mastery[focus_concept_id]
            mean_score = sum(mastery[concept_id] for concept_id in required_concepts) / len(required_concepts)
            result = {
                "user_id": user["id"],
                "name": user["name"],
                "xp": user["xp"],
                "mastery_by_concept": {concept: mastery[concept] for concept in required_concepts},
                "reason": (
                    "Assessment-backed mastery of the diagnosed support concept and all its required prerequisites; "
                    f"available, opted in, and within mentoring capacity ({load}/{self.mentoring_capacity})."
                ),
                "current_mentoring_load": load,
                "mentoring_capacity": self.mentoring_capacity,
            }
            rank = (-mean_score, -focus_score, load, -int(user["xp"]), str(user["id"]))
            eligible.append((rank, result))
        eligible.sort(key=lambda item: item[0])
        return [result for _, result in eligible]

    def start_intervention(
        self,
        user_id: str,
        mentor_id: str,
        concept_id: str,
        highlighted_term: str | None = None,
        slide_id: int | None = None,
    ) -> dict[str, Any]:
        if concept_id not in self.graph.graph:
            raise KeyError(f"Unknown concept: {concept_id}")
        with connect(self.database_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            diagnosis = self.confusion._diagnose_context_from_connection(
                connection, user_id, concept_id, highlighted_term, slide_id
            )
            focus = diagnosis["focus_concept_id"]
            required = [*self.graph.prerequisite_ancestors(focus), focus]
            eligible = self._eligible_mentors(connection, user_id, focus, required)
            if mentor_id not in {match["user_id"] for match in eligible}:
                raise PeerMatchError("Mentor is not currently eligible or has reached mentoring capacity")
            now = datetime.now(timezone.utc).isoformat()
            cursor = connection.execute(
                """INSERT INTO peer_help_interventions
                   (learner_id, mentor_id, concept_id, focus_concept_id, status, created_at)
                   VALUES (?, ?, ?, ?, 'active', ?)""",
                (user_id, mentor_id, concept_id, focus, now),
            )
            return {
                "intervention_id": int(cursor.lastrowid),
                "status": "active",
                "mentor_id": mentor_id,
                "focus_concept_id": focus,
            }

    def complete_intervention(self, intervention_id: int, successful: bool) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        with connect(self.database_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            intervention = connection.execute(
                "SELECT * FROM peer_help_interventions WHERE id = ?", (intervention_id,)
            ).fetchone()
            if intervention is None:
                raise KeyError(f"Unknown peer-help intervention: {intervention_id}")
            if intervention["status"] != "active":
                return {
                    "intervention_id": intervention_id,
                    "status": intervention["status"],
                    "successful": bool(intervention["successful"]),
                    "learner_xp_earned": 0,
                    "mentor_xp_earned": 0,
                    "mentor_badge_awarded": False,
                }

            status = "completed" if successful else "unsuccessful"
            connection.execute(
                """UPDATE peer_help_interventions
                   SET status = ?, successful = ?, completed_at = ? WHERE id = ?""",
                (status, int(successful), now, intervention_id),
            )
            learner_xp = mentor_xp = 0
            badge_awarded = False
            if successful:
                learner_xp = award_xp(
                    connection,
                    intervention["learner_id"],
                    PEER_HELP_LEARNER_XP,
                    "successful_peer_help",
                    f"peer-help:{intervention_id}:learner",
                    now,
                )
                mentor_xp = award_xp(
                    connection,
                    intervention["mentor_id"],
                    PEER_HELP_MENTOR_XP,
                    "successful_mentoring",
                    f"peer-help:{intervention_id}:mentor",
                    now,
                )
                badge_cursor = connection.execute(
                    """INSERT OR IGNORE INTO student_badges(user_id, badge_id, awarded_at)
                       VALUES (?, 'peer_mentor', ?)""",
                    (intervention["mentor_id"], now),
                )
                badge_awarded = badge_cursor.rowcount == 1

            return {
                "intervention_id": intervention_id,
                "status": status,
                "successful": successful,
                "learner_xp_earned": learner_xp,
                "mentor_xp_earned": mentor_xp,
                "mentor_badge_awarded": badge_awarded,
            }

