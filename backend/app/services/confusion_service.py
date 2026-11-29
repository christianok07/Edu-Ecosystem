"""Confusion event persistence, graph diagnosis, and privacy-safe aggregates."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from app.config import DATABASE_PATH, MASTERY_THRESHOLD
from app.db import connect, initialize_database
from app.seed_data import (
    ASSESSMENTS,
    DEMO_CLASSROOM_STUDENTS,
    DEMO_CONFUSION_EVENTS,
    DEMO_MASTERY,
    DEMO_USERS,
)
from app.services.concept_recognition import ConceptRecognizer
from app.services.graph_service import ConceptGraph, build_concept_graph
from app.services.llm_service import BridgeExplanationService, StudentKnowledgeContext
from app.services.slide_repository import SlideRepository


class ConfusionService:
    def __init__(
        self,
        database_path: str | Path = DATABASE_PATH,
        graph: ConceptGraph | None = None,
        bridge: BridgeExplanationService | None = None,
    ) -> None:
        self.database_path = database_path
        self.graph = graph or build_concept_graph()
        self.slide_repository = SlideRepository(str(database_path))
        self.bridge = bridge or BridgeExplanationService(graph=self.graph)
        self.concept_recognizer = ConceptRecognizer(self.graph)

    @property
    def _slides_by_id(self) -> dict[int, dict[str, Any]]:
        """Current slide records, including uploads added after app startup."""
        return {
            int(slide["id"]): slide
            for slide in self.slide_repository.get_all_slides()
        }

    def initialize(self) -> None:
        initialize_database(self.database_path)
        with connect(self.database_path) as connection:
            connection.executemany(
                """INSERT OR IGNORE INTO users
                   (id, name, role, xp, mentor_opt_in, is_available) VALUES (?, ?, ?, ?, ?, ?)""",
                [
                    (user["id"], user["name"], user["role"], user["xp"], user["mentor_opt_in"], user["is_available"])
                    for user in DEMO_USERS
                ],
            )
            connection.executemany(
                """INSERT OR IGNORE INTO users
                   (id, name, role, xp, mentor_opt_in, is_available, is_simulation_persona)
                   VALUES (?, ?, ?, ?, ?, ?, 1)""",
                [
                    (user["id"], user["name"], user["role"], user["xp"], user["mentor_opt_in"], user["is_available"])
                    for user in DEMO_CLASSROOM_STUDENTS
                ],
            )
            preferences_seeded = connection.execute(
                "SELECT 1 FROM app_metadata WHERE key = 'mentor_preferences_seeded'"
            ).fetchone()
            if preferences_seeded is None:
                connection.executemany(
                    "UPDATE users SET mentor_opt_in = ?, is_available = ? WHERE id = ?",
                    [(user["mentor_opt_in"], user["is_available"], user["id"]) for user in DEMO_USERS],
                )
                connection.execute(
                    "INSERT INTO app_metadata(key, value) VALUES ('mentor_preferences_seeded', 'true')"
                )
            connection.executemany(
                """INSERT OR IGNORE INTO student_mastery
                   (user_id, concept_id, score, evidence_source) VALUES (?, ?, ?, 'assessment')""",
                [
                    (user_id, concept_id, score)
                    for user_id, mastery in DEMO_MASTERY.items()
                    for concept_id, score in mastery.items()
                ],
            )
            connection.executemany(
                """UPDATE student_mastery SET evidence_source = 'assessment'
                   WHERE user_id = ? AND concept_id = ? AND evidence_source = 'unverified'""",
                [(user_id, concept_id) for user_id, mastery in DEMO_MASTERY.items() for concept_id in mastery],
            )
            connection.executemany(
                """INSERT OR IGNORE INTO student_mastery
                   (user_id, concept_id, score, evidence_source) VALUES (?, ?, ?, 'assessment')""",
                [
                    (str(user["id"]), concept_id, score)
                    for user in DEMO_CLASSROOM_STUDENTS
                    for concept_id, score in dict(user["mastery"]).items()
                ],
            )
            connection.executemany(
                """INSERT OR IGNORE INTO assessments
                   (id, concept_id, question, options_json, correct_index) VALUES (?, ?, ?, ?, ?)""",
                [
                    (q["id"], q["concept_id"], q["question"], json.dumps(q["options"]), q["correct_index"])
                    for q in ASSESSMENTS
                ],
            )
            for event in DEMO_CONFUSION_EVENTS:
                diagnosis = self._diagnose_from_connection(
                    connection, str(event["user_id"]), str(event["concept_id"])
                )
                connection.execute(
                    """INSERT OR IGNORE INTO confusion_events
                       (event_key, user_id, slide_id, concept_id, highlighted_term,
                        diagnosis_type, is_simulated, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, 1, ?)""",
                    (
                        event["event_key"], event["user_id"], event["slide_id"],
                        event["concept_id"], event["highlighted_term"], diagnosis["type"],
                        "2026-01-01T12:00:00+00:00",
                    ),
                )
        self.slide_repository.seed_demo_content()
        self.slide_repository.normalize_uploaded_slide_text()
        self.bridge.set_source_slides(self.slide_repository.get_all_slides())

    def simulate_confusion(self, count: int = 20, document_id: str | None = None) -> dict[str, Any]:
        """Replace the batch with one deterministic report per attendee, optionally on a PDF."""
        if count < 0 or count > len(DEMO_CLASSROOM_STUDENTS):
            raise ValueError(f"count must be between 0 and {len(DEMO_CLASSROOM_STUDENTS)}")

        document = None
        document_slides: list[dict[str, Any]] = []
        if document_id is not None:
            document = next((item for module in self.slide_repository.list_modules()
                             for item in self.slide_repository.list_documents(module["id"])
                             if str(item["id"]) == document_id), None)
            if document is None:
                raise KeyError(f"Unknown uploaded document: {document_id}")
            document_slides = self.slide_repository.list_document_slides(document_id)
            target_concept = str(document.get("learning_concept_id") or "")
            if not document_slides or target_concept not in self.graph.graph:
                raise ValueError("The uploaded PDF has no persisted pages or learning node to simulate.")
        else:
            reports = (
                (1, "prob_basics", "sample space"), (2, "prob_basics", "complement rule"),
                (3, "pdf", "probability density"), (4, "pdf", "uniform distribution"),
                (5, "cdf", "cumulative probability"), (6, "cdf", "F(x)"),
                (7, "expected_value", "weighted average"), (8, "expected_value", "expected value"),
                (9, "variance", "spread"), (10, "variance", "squared deviation"),
            )
        with connect(self.database_path) as connection:
            connection.execute(
                "DELETE FROM confusion_events WHERE is_simulated = 1 AND event_key LIKE 'demo-sim-%'"
            )
            for index, student in enumerate(DEMO_CLASSROOM_STUDENTS[:count]):
                if document is not None:
                    slide = document_slides[index % len(document_slides)]
                    slide_id = int(slide["id"])
                    concept_id = str(document["learning_concept_id"])
                    highlighted_term = None
                    event_key = f"demo-sim-pdf-{document_id}-{index + 1:02d}"
                else:
                    slide_id, concept_id, highlighted_term = reports[index % len(reports)]
                    event_key = f"demo-sim-{index + 1:02d}"
                user_id = str(student["id"])
                diagnosis = self._diagnose_from_connection(connection, user_id, concept_id)
                connection.execute(
                    """INSERT INTO confusion_events
                       (event_key, user_id, slide_id, concept_id, highlighted_term,
                        diagnosis_type, is_simulated, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, 1, ?)""",
                    (
                        event_key, user_id, slide_id,
                        concept_id, highlighted_term, diagnosis["type"],
                        "2026-01-01T12:00:00+00:00",
                    ),
                )

        return {"added_events": count, "simulated_students": count,
                "document_id": document_id, "pulse": self.pulse()}

    def reset_simulated_confusion(self) -> dict[str, Any]:
        """Clear generated classroom events, preserving seed reports and student data."""
        with connect(self.database_path) as connection:
            cursor = connection.execute(
                "DELETE FROM confusion_events WHERE is_simulated = 1 AND event_key LIKE 'demo-sim-%'"
            )
            removed_events = cursor.rowcount
        return {"removed_events": removed_events, "pulse": self.pulse()}

    def reset_demo_data(self) -> None:
        """Restore seeded demo users and data while retaining unrelated users' records."""
        self.initialize()
        demo_user_ids = [str(user["id"]) for user in DEMO_USERS]
        placeholders = ", ".join("?" for _ in demo_user_ids)

        with connect(self.database_path) as connection:
            connection.execute(
                "DELETE FROM confusion_events WHERE is_simulated = 1 AND event_key LIKE 'demo-sim-%'"
            )
            connection.execute(
                f"""DELETE FROM peer_help_interventions
                    WHERE learner_id IN ({placeholders}) OR mentor_id IN ({placeholders})""",
                (*demo_user_ids, *demo_user_ids),
            )
            for table in ("assessment_results", "xp_events", "student_badges", "student_mastery", "confusion_events"):
                connection.execute(
                    f"DELETE FROM {table} WHERE user_id IN ({placeholders})",
                    demo_user_ids,
                )
            connection.executemany(
                """UPDATE users SET name = ?, role = ?, xp = ?, mentor_opt_in = ?, is_available = ?
                   WHERE id = ?""",
                [
                    (
                        user["name"], user["role"], user["xp"], user["mentor_opt_in"],
                        user["is_available"], user["id"],
                    )
                    for user in DEMO_USERS
                ],
            )

        # Reuse the canonical seed path for mastery, assessments, and simulated events.
        self.initialize()

    def diagnose(self, user_id: str, concept_id: str) -> dict[str, Any]:
        if concept_id not in self.graph.graph:
            raise KeyError(f"Unknown concept: {concept_id}")
        with connect(self.database_path) as connection:
            return self._diagnose_from_connection(connection, user_id, concept_id)

    def diagnose_context(
        self,
        user_id: str,
        topic_concept_id: str,
        highlighted_term: str | None = None,
        slide_id: int | None = None,
    ) -> dict[str, Any]:
        """Diagnose the slide topic or a relevant, recognized highlighted concept."""
        if topic_concept_id not in self.graph.graph:
            raise KeyError(f"Unknown concept: {topic_concept_id}")
        slide = None
        if slide_id is not None:
            slide = self.slide_repository.get_slide(slide_id)
            if slide is None:
                raise KeyError(f"Unknown slide: {slide_id}")
            if slide["concept_id"] != topic_concept_id:
                raise ValueError("slide_id and concept_id refer to different concepts")

        with connect(self.database_path) as connection:
            return self._diagnose_context_from_connection(
                connection, user_id, topic_concept_id, highlighted_term, slide_id
            )

    def _diagnose_context_from_connection(
        self,
        connection: Any,
        user_id: str,
        topic_concept_id: str,
        highlighted_term: str | None,
        slide_id: int | None,
    ) -> dict[str, Any]:
        if topic_concept_id not in self.graph.graph:
            raise KeyError(f"Unknown concept: {topic_concept_id}")
        slide = None
        if slide_id is not None:
            slide = self.slide_repository.get_slide(slide_id)
            if slide is None:
                raise KeyError(f"Unknown slide: {slide_id}")
            if slide["concept_id"] != topic_concept_id:
                raise ValueError("slide_id and concept_id refer to different concepts")
        recognized_id, recognition_status = self.concept_recognizer.resolve(highlighted_term)
        if highlighted_term is None:
            relationship = "not_provided"
        elif recognition_status == "ambiguous":
            relationship = "ambiguous"
        elif recognized_id is None:
            relationship = "unrecognized"
        elif recognized_id == topic_concept_id:
            relationship = "same_topic"
        elif recognized_id in self.graph.prerequisite_ancestors(topic_concept_id):
            relationship = "prerequisite"
        elif slide is not None and self.concept_recognizer.is_mentioned(recognized_id, slide):
            relationship = "mentioned_non_prerequisite"
        else:
            relationship = "unrelated"

        investigated_id = topic_concept_id
        base_diagnosis: dict[str, Any]
        if recognized_id is not None and relationship in {
            "same_topic", "prerequisite", "mentioned_non_prerequisite"
        }:
            highlighted_diagnosis = self._diagnose_from_connection(connection, user_id, recognized_id)
            if highlighted_diagnosis["type"] == "prerequisite_gap":
                investigated_id = recognized_id
                base_diagnosis = highlighted_diagnosis
            elif highlighted_diagnosis["type"] == "current_topic_support":
                investigated_id = recognized_id
                base_diagnosis = {
                    **highlighted_diagnosis,
                    "type": "highlighted_concept_support",
                    "focus_concept_id": recognized_id,
                }
            else:
                # A mastered highlighted concept does not erase confusion about the slide topic.
                base_diagnosis = self._diagnose_from_connection(connection, user_id, topic_concept_id)
        else:
            base_diagnosis = self._diagnose_from_connection(connection, user_id, topic_concept_id)

        return {
            **base_diagnosis,
            "topic_concept_id": topic_concept_id,
            "recognized_highlighted_concept_id": recognized_id,
            "investigated_concept_id": investigated_id,
            "highlight_relationship": relationship,
        }

    def _diagnose_from_connection(self, connection: Any, user_id: str, concept_id: str) -> dict[str, Any]:
        user = connection.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
        if user is None or user["role"] != "student":
            raise KeyError(f"Unknown student: {user_id}")
        rows = connection.execute(
            """SELECT concept_id, score FROM student_mastery
               WHERE user_id = ? AND evidence_source = 'assessment'""",
            (user_id,),
        ).fetchall()
        mastery = {row["concept_id"]: row["score"] for row in rows}
        ancestors = self.graph.prerequisite_ancestors(concept_id)
        unmet = [
            ancestor for ancestor in ancestors
            if mastery.get(ancestor) is None or mastery[ancestor] < MASTERY_THRESHOLD
        ]
        if unmet:
            return {
                "type": "prerequisite_gap",
                "focus_concept_id": unmet[0],
                "unmet_prerequisite_ids": unmet,
            }
        if mastery.get(concept_id) is None or mastery[concept_id] < MASTERY_THRESHOLD:
            return {
                "type": "current_topic_support",
                "focus_concept_id": concept_id,
                "unmet_prerequisite_ids": [],
            }
        return {
            "type": "no_prerequisite_gap",
            "focus_concept_id": concept_id,
            "unmet_prerequisite_ids": [],
        }

    def _knowledge_context_from_connection(
        self,
        connection: Any,
        user_id: str,
        diagnosis: dict[str, Any],
        highlighted_term: str | None,
        slide_concept_id: str,
    ) -> StudentKnowledgeContext:
        rows = connection.execute(
            """SELECT concept_id, score FROM student_mastery
               WHERE user_id = ? AND evidence_source = 'assessment'""",
            (user_id,),
        ).fetchall()
        assessed = {str(row["concept_id"]): float(row["score"]) for row in rows}
        mastered = tuple(
            (concept_id, str(self.graph.graph.nodes[concept_id].get("title", concept_id)))
            for concept_id in self.graph.graph.nodes
            if assessed.get(concept_id, 0.0) >= MASTERY_THRESHOLD
        )
        unmet = tuple(
            (concept_id, str(self.graph.graph.nodes[concept_id].get("title", concept_id)))
            for concept_id in diagnosis["unmet_prerequisite_ids"]
            if concept_id in self.graph.graph
        )
        return StudentKnowledgeContext(
            mastered_concepts=mastered,
            unmet_prerequisites=unmet,
            highlighted_term=highlighted_term,
            slide_concept_id=slide_concept_id,
        )

    def _learning_recommendations(self, diagnosis: dict[str, Any]) -> list[dict[str, Any]]:
        target_id = str(diagnosis["investigated_concept_id"])
        target_title = str(self.graph.graph.nodes[target_id].get("title", target_id))
        unmet_ids = set(diagnosis["unmet_prerequisite_ids"])
        recommendation_ids = [
            concept_id
            for concept_id in self.graph.prerequisite_ancestors(target_id)
            if concept_id in unmet_ids
        ]

        if (
            not recommendation_ids
            and diagnosis["type"] in {"current_topic_support", "highlighted_concept_support"}
            and diagnosis["focus_concept_id"] == target_id
        ):
            recommendation_ids.append(target_id)

        recommendations: list[dict[str, Any]] = []
        for concept_id in recommendation_ids:
            concept_title = str(self.graph.graph.nodes[concept_id].get("title", concept_id))
            slide_ids = sorted(
                slide_id
                for slide_id, slide in self._slides_by_id.items()
                if slide["concept_id"] == concept_id
            )
            if concept_id in unmet_ids:
                reason = (
                    f"{concept_title} is an unmet prerequisite of {target_title}; "
                    "review it before continuing with that concept."
                )
            else:
                reason = "This is the concept identified for support by the current diagnosis."
            recommendations.append({
                "concept_id": concept_id,
                "concept_name": concept_title,
                "reason": reason,
                "in_course_graph": True,
                "has_lecture_material": bool(slide_ids),
                "slide_ids": slide_ids,
                "is_additional_material": False,
            })
        return recommendations

    def submit(
        self,
        user_id: str,
        slide_id: int | None = None,
        concept_id: str | None = None,
        highlighted_term: str | None = None,
    ) -> dict[str, Any]:
        if slide_id is None and concept_id is None:
            raise ValueError("Provide a slide_id or concept_id")
        if slide_id is not None:
            slide = self.slide_repository.get_slide(slide_id)
            if slide is None:
                raise KeyError(f"Unknown slide: {slide_id}")
            slide_concept = str(slide["concept_id"])
            if concept_id is not None and concept_id != slide_concept:
                raise ValueError("slide_id and concept_id refer to different concepts")
            concept_id = concept_id or slide_concept
        assert concept_id is not None
        if concept_id not in self.graph.graph:
            raise KeyError(f"Unknown concept: {concept_id}")

        with connect(self.database_path) as connection:
            diagnosis = self._diagnose_context_from_connection(
                connection, user_id, concept_id, highlighted_term, slide_id
            )
            knowledge_context = self._knowledge_context_from_connection(
                connection,
                user_id,
                diagnosis,
                highlighted_term,
                concept_id,
            )
            cursor = connection.execute(
                """INSERT INTO confusion_events
                   (user_id, slide_id, concept_id, highlighted_term, diagnosis_type,
                    is_simulated, created_at)
                   VALUES (?, ?, ?, ?, ?, 0, ?)""",
                (
                    user_id, slide_id, concept_id, highlighted_term, diagnosis["type"],
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
            event_id = int(cursor.lastrowid)

        investigated_concept = diagnosis["investigated_concept_id"]
        recommendations = self._learning_recommendations(diagnosis)
        self.bridge.set_source_slides(self.slide_repository.get_all_slides())
        intervention = self.bridge.explain(
            student_id=user_id,
            target_concept_id=investigated_concept,
            highlighted_term=highlighted_term,
            focus_concept_id=diagnosis["focus_concept_id"],
            original_topic_concept_id=concept_id,
            highlight_relationship=diagnosis["highlight_relationship"],
            knowledge_context=knowledge_context,
            learning_recommendations=recommendations,
        )
        return {"event_id": event_id, "diagnosis": diagnosis, "intervention": intervention}

    def pulse(self) -> dict[str, Any]:
        with connect(self.database_path) as connection:
            totals = connection.execute(
                """SELECT COUNT(*) AS total,
                   SUM(CASE WHEN is_simulated = 1 THEN 1 ELSE 0 END) AS simulated,
                   SUM(CASE WHEN is_simulated = 0 THEN 1 ELSE 0 END) AS genuine
                   FROM confusion_events"""
            ).fetchone()
            by_slide = connection.execute(
                """SELECT slide_id, COUNT(*) AS count,
                   SUM(CASE WHEN is_simulated = 1 THEN 1 ELSE 0 END) AS simulated_count,
                   SUM(CASE WHEN is_simulated = 0 THEN 1 ELSE 0 END) AS genuine_count
                   FROM confusion_events
                   WHERE slide_id IS NOT NULL GROUP BY slide_id ORDER BY count DESC, slide_id ASC"""
            ).fetchall()
            by_concept = connection.execute(
                """SELECT concept_id, COUNT(*) AS count,
                   SUM(CASE WHEN is_simulated = 1 THEN 1 ELSE 0 END) AS simulated_count,
                   SUM(CASE WHEN is_simulated = 0 THEN 1 ELSE 0 END) AS genuine_count
                   FROM confusion_events
                   GROUP BY concept_id ORDER BY count DESC, concept_id ASC"""
            ).fetchall()
        return {
            "total_events": totals["total"],
            "simulated_event_count": totals["simulated"] or 0,
            "genuine_event_count": totals["genuine"] or 0,
            "by_slide": [
                {"slide_id": row["slide_id"], "count": row["count"],
                 "simulated_count": row["simulated_count"], "genuine_count": row["genuine_count"]}
                for row in by_slide
            ],
            "by_concept": [
                {"concept_id": row["concept_id"], "count": row["count"],
                 "simulated_count": row["simulated_count"], "genuine_count": row["genuine_count"]}
                for row in by_concept
            ],
        }

    def dashboard_summary(self, document_id: str | None = None) -> dict[str, Any]:
        document_slide_ids: set[int] | None = None
        if document_id is not None:
            docs = [item for module in self.slide_repository.list_modules()
                    for item in self.slide_repository.list_documents(module["id"])]
            if not any(str(item["id"]) == document_id for item in docs):
                raise KeyError(f"Unknown uploaded document: {document_id}")
            document_slide_ids = {int(slide["id"]) for slide in self.slide_repository.list_document_slides(document_id)}
        with connect(self.database_path) as connection:
            event_rows = connection.execute(
                """SELECT slide_id, concept_id, highlighted_term, diagnosis_type, user_id, is_simulated
                   FROM confusion_events ORDER BY id"""
            ).fetchall()
            mastery_rows = connection.execute(
                """SELECT sm.concept_id, sm.score FROM student_mastery sm
                   JOIN users u ON u.id = sm.user_id
                   WHERE u.role = 'student' AND u.is_simulation_persona = 0
                     AND sm.evidence_source = 'assessment'"""
            ).fetchall()

        if document_slide_ids is not None:
            event_rows = [row for row in event_rows if row["slide_id"] in document_slide_ids]
        slide_counts = Counter(row["slide_id"] for row in event_rows if row["slide_id"] is not None)
        concept_counts = Counter(row["concept_id"] for row in event_rows)
        simulated_slide_counts = Counter(row["slide_id"] for row in event_rows if row["slide_id"] is not None and row["is_simulated"])
        genuine_slide_counts = Counter(row["slide_id"] for row in event_rows if row["slide_id"] is not None and not row["is_simulated"])
        simulated_concept_counts = Counter(row["concept_id"] for row in event_rows if row["is_simulated"])
        genuine_concept_counts = Counter(row["concept_id"] for row in event_rows if not row["is_simulated"])
        gap_counts = Counter(row["concept_id"] for row in event_rows if row["diagnosis_type"] == "prerequisite_gap")
        topic_counts = Counter(row["concept_id"] for row in event_rows if row["diagnosis_type"] == "current_topic_support")
        direct_counts = Counter(
            row["concept_id"] for row in event_rows
            if row["diagnosis_type"] in {
                "current_topic_support", "highlighted_concept_support", "no_prerequisite_gap"
            }
        )
        highlighted_counts = Counter(
            row["concept_id"] for row in event_rows
            if row["diagnosis_type"] == "highlighted_concept_support"
        )
        gap_students: dict[str, set[str]] = defaultdict(set)
        direct_students: dict[str, set[str]] = defaultdict(set)
        slide_gap_counts = Counter()
        slide_direct_counts = Counter()
        for row in event_rows:
            concept_id = str(row["concept_id"])
            if row["diagnosis_type"] == "prerequisite_gap":
                gap_students[concept_id].add(str(row["user_id"]))
                if row["slide_id"] is not None:
                    slide_gap_counts[row["slide_id"]] += 1
            elif row["diagnosis_type"] in {
                "current_topic_support", "highlighted_concept_support", "no_prerequisite_gap"
            }:
                direct_students[concept_id].add(str(row["user_id"]))
                if row["slide_id"] is not None:
                    slide_direct_counts[row["slide_id"]] += 1
        term_counts: Counter[str] = Counter(
            row["highlighted_term"].strip().casefold()
            for row in event_rows if row["highlighted_term"] and row["highlighted_term"].strip()
        )
        titles = {concept_id: attrs.get("title", concept_id) for concept_id, attrs in self.graph.graph.nodes(data=True)}
        slides_by_id = self._slides_by_id

        by_slide = []
        for slide_id, count in sorted(slide_counts.items(), key=lambda item: (-item[1], item[0])):
            slide = slides_by_id[slide_id]
            by_slide.append({
                "slide_id": slide_id,
                "slide_number": slide["slide_number"],
                "title": slide["title"],
                "concept_id": slide["concept_id"],
                "count": count,
                "simulated_count": simulated_slide_counts[slide_id],
                "genuine_count": genuine_slide_counts[slide_id],
                "prerequisite_gap_count": slide_gap_counts[slide_id],
                "direct_confusion_count": slide_direct_counts[slide_id],
            })
        by_concept = [
            {
                "concept_id": concept_id,
                "title": titles[concept_id],
                "total_count": concept_counts[concept_id],
                "prerequisite_gap_count": gap_counts[concept_id],
                "current_topic_count": topic_counts[concept_id],
                "direct_confusion_count": direct_counts[concept_id],
                "highlighted_concept_support_count": highlighted_counts[concept_id],
                "simulated_count": simulated_concept_counts[concept_id],
                "genuine_count": genuine_concept_counts[concept_id],
                "prerequisite_gap_student_count": len(gap_students[concept_id]),
                "direct_confusion_student_count": len(direct_students[concept_id]),
            }
            for concept_id in self.graph.graph.nodes
        ]
        mastery_by_concept: dict[str, list[float]] = {concept_id: [] for concept_id in self.graph.graph.nodes}
        for row in mastery_rows:
            mastery_by_concept[row["concept_id"]].append(row["score"])
        cohort_mastery = []
        for concept_id, scores in mastery_by_concept.items():
            cohort_mastery.append({
                "concept_id": concept_id,
                "title": titles[concept_id],
                "avg_mastery": round(sum(scores) / len(scores), 4) if scores else 0.0,
                "mastered_count": sum(score >= MASTERY_THRESHOLD for score in scores),
            })
        return {
            "total_events": len(event_rows),
            "simulated_event_count": sum(1 for row in event_rows if row["is_simulated"]),
            "genuine_event_count": sum(1 for row in event_rows if not row["is_simulated"]),
            "by_slide": by_slide,
            "by_concept": by_concept,
            "top_terms": [
                {"term": term, "count": count}
                for term, count in sorted(term_counts.items(), key=lambda item: (-item[1], item[0]))[:10]
            ],
            "cohort_mastery": cohort_mastery,
        }
