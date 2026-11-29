"""Mock assessment delivery, assessment-backed mastery, XP, and student progress."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import (
    ASSESSMENT_QUESTION_XP,
    CONCEPT_MASTERY_XP,
    DATABASE_PATH,
    MASTERY_THRESHOLD,
)
from app.db import connect
from app.services.graph_service import ConceptGraph, build_concept_graph
from app.services.xp_service import award_xp
from app.seed_data import DEMO_USERS


_DEMO_STUDENT_IDS = {
    str(user["id"]) for user in DEMO_USERS if user["role"] == "student"
}


class AssessmentService:
    def __init__(self, database_path: str | Path = DATABASE_PATH, graph: ConceptGraph | None = None) -> None:
        self.database_path = database_path
        self.graph = graph or build_concept_graph()

    def list_assessments(self, concept_id: str | None = None) -> list[dict[str, Any]]:
        with connect(self.database_path) as connection:
            if concept_id is None:
                rows = connection.execute(
                    "SELECT id, concept_id, question, options_json FROM assessments WHERE is_active = 1 ORDER BY id"
                ).fetchall()
            else:
                rows = connection.execute(
                    """SELECT id, concept_id, question, options_json FROM assessments
                       WHERE concept_id = ? AND is_active = 1 ORDER BY id""",
                    (concept_id,),
                ).fetchall()
        return [
            {
                "id": row["id"],
                "concept_id": row["concept_id"],
                "question": row["question"],
                "options": json.loads(row["options_json"]),
            }
            for row in rows
        ]

    def submit(self, user_id: str, concept_id: str, answers: list[dict[str, int]]) -> dict[str, Any]:
        if concept_id not in self.graph.graph:
            raise KeyError(f"Unknown concept: {concept_id}")
        if len(answers) != len({answer["assessment_id"] for answer in answers}):
            raise ValueError("Each assessment question may be answered once per submission")
        now = datetime.now(timezone.utc).isoformat()

        with connect(self.database_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            user = connection.execute(
                "SELECT id FROM users WHERE id = ? AND role = 'student'", (user_id,)
            ).fetchone()
            if user is None:
                raise KeyError(f"Unknown student: {user_id}")
            questions = connection.execute(
                "SELECT * FROM assessments WHERE concept_id = ? AND is_active = 1 ORDER BY id", (concept_id,)
            ).fetchall()
            if not questions:
                raise KeyError(f"No assessment questions for concept: {concept_id}")
            question_by_id = {row["id"]: row for row in questions}
            if len(answers) != len(questions) or {item["assessment_id"] for item in answers} != set(question_by_id):
                raise ValueError("Submit one answer for every question in the concept assessment")

            mastery_rows = connection.execute(
                """SELECT concept_id, score, evidence_source FROM student_mastery
                   WHERE user_id = ?""",
                (user_id,),
            ).fetchall()
            existing = {row["concept_id"]: row for row in mastery_rows}
            previous_row = existing.get(concept_id)
            previous_mastery = (
                float(previous_row["score"])
                if previous_row is not None and previous_row["evidence_source"] == "assessment"
                else 0.0
            )
            mastery_map = {
                row["concept_id"]: float(row["score"])
                for row in mastery_rows
                if row["evidence_source"] == "assessment"
            }
            before_states = {
                node["id"]: node["state"]
                for node in self.graph.skill_tree(mastery_map)["nodes"]
            }

            result_items: list[dict[str, Any]] = []
            correct_count = 0
            question_xp = 0
            for answer in answers:
                assessment_id = answer["assessment_id"]
                question = question_by_id.get(assessment_id)
                if question is None:
                    raise ValueError("Assessment IDs must belong to the requested concept")
                selected_index = answer["selected_index"]
                options = json.loads(question["options_json"])
                if not 0 <= selected_index < len(options):
                    raise ValueError(f"selected_index is out of range for assessment {assessment_id}")
                is_correct = selected_index == question["correct_index"]
                correct_count += int(is_correct)
                previous_result = connection.execute(
                    "SELECT is_correct FROM assessment_results WHERE user_id = ? AND assessment_id = ?",
                    (user_id, assessment_id),
                ).fetchone()
                if is_correct:
                    reward_key = f"assessment:{user_id}:question:{assessment_id}"
                    question_xp += award_xp(
                        connection, user_id, ASSESSMENT_QUESTION_XP,
                        "correct_assessment_answer", reward_key, now,
                    )
                    connection.execute(
                        """INSERT INTO assessment_results
                           (user_id, assessment_id, is_correct, xp_awarded, updated_at)
                           VALUES (?, ?, 1, ?, ?)
                           ON CONFLICT(user_id, assessment_id) DO UPDATE SET
                               is_correct = 1,
                               xp_awarded = MAX(assessment_results.xp_awarded, excluded.xp_awarded),
                               updated_at = excluded.updated_at""",
                        (user_id, assessment_id, ASSESSMENT_QUESTION_XP, now),
                    )
                elif previous_result is None:
                    connection.execute(
                        """INSERT INTO assessment_results
                           (user_id, assessment_id, is_correct, xp_awarded, updated_at)
                           VALUES (?, ?, 0, 0, ?)""",
                        (user_id, assessment_id, now),
                    )
                result_items.append({"assessment_id": assessment_id, "correct": is_correct})

            score = correct_count / len(questions)
            new_mastery = max(previous_mastery, score)
            mastery_bonus = 0
            if previous_mastery < MASTERY_THRESHOLD <= new_mastery:
                mastery_bonus = award_xp(
                    connection,
                    user_id,
                    CONCEPT_MASTERY_XP,
                    "concept_mastery",
                    f"mastery:{user_id}:{concept_id}",
                    now,
                )
            connection.execute(
                """INSERT INTO student_mastery(user_id, concept_id, score, evidence_source)
                   VALUES (?, ?, ?, 'assessment')
                   ON CONFLICT(user_id, concept_id) DO UPDATE SET
                       score = MAX(CASE WHEN student_mastery.evidence_source = 'assessment'
                                        THEN student_mastery.score ELSE 0.0 END, excluded.score),
                       evidence_source = 'assessment'""",
                (user_id, concept_id, new_mastery),
            )
            mastery_map[concept_id] = new_mastery
            after_nodes = self.graph.skill_tree(mastery_map)["nodes"]
            newly_unlocked = [
                node["id"] for node in after_nodes
                if node["state"] in {"unlocked", "in_progress"}
                and before_states.get(node["id"]) == "locked"
            ]
            total_xp = connection.execute("SELECT xp FROM users WHERE id = ?", (user_id,)).fetchone()[0]

        return {
            "score": score,
            "correct_count": correct_count,
            "question_count": len(questions),
            "previous_mastery": previous_mastery,
            "new_mastery": new_mastery,
            "mastered": new_mastery >= MASTERY_THRESHOLD,
            "xp_earned": question_xp + mastery_bonus,
            "total_xp": total_xp,
            "newly_unlocked_concepts": newly_unlocked,
            "results": result_items,
        }


class ProgressService:
    def __init__(self, database_path: str | Path = DATABASE_PATH, graph: ConceptGraph | None = None) -> None:
        self.database_path = database_path
        self.graph = graph or build_concept_graph()

    def get_progress(self, student_id: str) -> dict[str, Any]:
        with connect(self.database_path) as connection:
            user = connection.execute(
                "SELECT id, xp, role FROM users WHERE id = ?", (student_id,)
            ).fetchone()
            if user is None or user["role"] != "student":
                raise KeyError(f"Unknown student: {student_id}")
            rows = connection.execute(
                """SELECT concept_id, score FROM student_mastery
                   WHERE user_id = ? AND evidence_source = 'assessment'""",
                (student_id,),
            ).fetchall()
            badges = connection.execute(
                "SELECT badge_id, awarded_at FROM student_badges WHERE user_id = ? ORDER BY badge_id",
                (student_id,),
            ).fetchall()
            has_assessment_activity = connection.execute(
                "SELECT EXISTS(SELECT 1 FROM assessment_results WHERE user_id = ?)",
                (student_id,),
            ).fetchone()[0]
            has_peer_help_activity = connection.execute(
                """SELECT EXISTS(SELECT 1 FROM peer_help_interventions
                   WHERE (learner_id = ? OR mentor_id = ?) AND status != 'active')""",
                (student_id, student_id),
            ).fetchone()[0]

        mastery = {row["concept_id"]: float(row["score"]) for row in rows}
        nodes = self.graph.skill_tree(mastery)["nodes"]
        mastered = [node["id"] for node in nodes if node["state"] == "mastered"]
        unlocked = [node["id"] for node in nodes if node["state"] == "unlocked"]
        in_progress = [node["id"] for node in nodes if node["state"] == "in_progress"]
        locked = [node["id"] for node in nodes if node["state"] == "locked"]
        return {
            "user_id": student_id,
            "total_xp": user["xp"],
            "is_demo_profile": student_id in _DEMO_STUDENT_IDS,
            "has_assessment_activity": bool(has_assessment_activity),
            "has_peer_help_activity": bool(has_peer_help_activity),
            "mastered_concepts": mastered,
            "unlocked_concepts": unlocked,
            "in_progress_concepts": in_progress,
            "locked_concepts": locked,
            "concepts": [
                {"concept_id": node["id"], "mastery": node["mastery"], "state": node["state"]}
                for node in nodes
            ],
            "badges": [
                {"badge_id": row["badge_id"], "awarded_at": row["awarded_at"]}
                for row in badges
            ],
        }
