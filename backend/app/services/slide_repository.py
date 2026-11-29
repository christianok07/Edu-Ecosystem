"""SQLite-backed access to seeded and uploaded lecture slides."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from hashlib import sha256
from typing import Any
from uuid import uuid4

from app.db import connect
from app.seed_data import DEMO_MODULE, SLIDES
from app.services.pdf_extraction_service import ExtractedPdfDocument, normalize_pdf_text


class DuplicateDocumentError(ValueError):
    """Raised when a module already contains the same uploaded PDF."""


class SlideRepository:
    """Read the persisted slide collection and seed the authored demo content."""

    def __init__(self, database_path: str) -> None:
        self.database_path = database_path

    def seed_demo_content(self) -> None:
        """Insert the canonical module and slides without replacing existing rows."""
        with connect(self.database_path) as connection:
            connection.execute(
                "INSERT OR IGNORE INTO modules (id, title) VALUES (?, ?)",
                (DEMO_MODULE["id"], DEMO_MODULE["title"]),
            )
            connection.executemany(
                """INSERT OR IGNORE INTO slides
                   (id, module_id, slide_number, slide_order, concept_id, title,
                    content_md, key_terms_json, source_type, document_id, page_number)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'seed', NULL, NULL)""",
                [
                    (
                        int(slide["id"]),
                        DEMO_MODULE["id"],
                        int(slide["slide_number"]),
                        int(slide["slide_number"]),
                        str(slide["concept_id"]),
                        str(slide["title"]),
                        str(slide["content_md"]),
                        json.dumps(slide["key_terms"], ensure_ascii=False),
                    )
                    for slide in SLIDES
                ],
            )

    def normalize_uploaded_slide_text(self) -> int:
        """Apply the conservative text normalizer to existing uploaded pages.

        This preserves slide/document IDs and page metadata while bringing older
        rows onto the same text representation used for new PDF uploads.
        """
        updated = 0
        with connect(self.database_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            rows = connection.execute(
                "SELECT id, content_md FROM slides WHERE source_type = 'uploaded'"
            ).fetchall()
            for row in rows:
                original = str(row["content_md"])
                normalized = normalize_pdf_text(original)
                if normalized != original:
                    connection.execute(
                        "UPDATE slides SET content_md = ? WHERE id = ?",
                        (normalized, row["id"]),
                    )
                    updated += 1
        return updated

    def list_modules(self) -> list[dict[str, str]]:
        with connect(self.database_path) as connection:
            rows = connection.execute(
                "SELECT id, title FROM modules ORDER BY id"
            ).fetchall()
        return [{"id": row["id"], "title": row["title"]} for row in rows]

    def module_exists(self, module_id: str) -> bool:
        with connect(self.database_path) as connection:
            row = connection.execute("SELECT 1 FROM modules WHERE id = ?", (module_id,)).fetchone()
        return row is not None

    def document_hash_exists(self, module_id: str, digest: str) -> bool:
        with connect(self.database_path) as connection:
            row = connection.execute(
                "SELECT 1 FROM documents WHERE module_id = ? AND sha256 = ?",
                (module_id, digest),
            ).fetchone()
        return row is not None

    def list_documents(self, module_id: str) -> list[dict[str, Any]]:
        """List document metadata without returning stored PDF bytes."""
        with connect(self.database_path) as connection:
            rows = connection.execute(
                """SELECT id, module_id, concept_id, original_filename, uploader_id,
                          file_size, page_count, sha256, uploaded_at, learning_concept_id,
                          topic_title, summary, analysis_source, analysis_diagnostics,
                          (SELECT COUNT(*) FROM assessments a WHERE a.concept_id = documents.learning_concept_id AND a.is_active = 1) AS assessment_count,
                          (SELECT MIN(generation_source) FROM assessments a WHERE a.concept_id = documents.learning_concept_id AND a.is_active = 1) AS assessment_source
                   FROM documents WHERE module_id = ? ORDER BY uploaded_at, id""",
                (module_id,),
            ).fetchall()
            relationships = self._document_relationships(connection, module_id)
        by_document: dict[str, list[dict[str, Any]]] = {str(row["id"]): [] for row in rows}
        for edge in relationships:
            if edge["prerequisite_document_id"] in by_document:
                by_document[edge["prerequisite_document_id"]].append(edge)
            if edge["dependent_document_id"] in by_document and edge["dependent_document_id"] != edge["prerequisite_document_id"]:
                by_document[edge["dependent_document_id"]].append(edge)
        return [{**dict(row), "prerequisite_relationships": by_document[str(row["id"])]} for row in rows]

    def create_uploaded_document(
        self,
        module_id: str,
        concept_id: str,
        uploader_id: str,
        pdf_bytes: bytes,
        extracted: ExtractedPdfDocument,
        page_concept_ids: list[str] | None = None,
        topic_title: str = "",
        summary: str = "",
        analysis_source: str = "unavailable",
        analysis_diagnostics: str = "",
        learning_concept_id: str | None = None,
        prerequisite_suggestions: list[dict[str, Any]] | None = None,
        assessment_questions: list[dict[str, Any]] | None = None,
        document_id: str | None = None,
    ) -> dict[str, Any]:
        """Persist a document and all extracted pages in one transaction.

        Repeated content is rejected per module by SHA-256. BEGIN IMMEDIATE makes
        the duplicate check and insertion safe against concurrent API uploads.
        """
        metadata = extracted.metadata
        if len(pdf_bytes) != metadata.file_size or sha256(pdf_bytes).hexdigest() != metadata.sha256:
            raise ValueError("Extracted document metadata does not match the uploaded bytes")
        if len(extracted.pages) != extracted.total_page_count or [
            page.page_number for page in extracted.pages
        ] != list(range(1, extracted.total_page_count + 1)):
            raise ValueError("Extracted PDF pages do not preserve the source page sequence")
        concepts = page_concept_ids or [concept_id] * len(extracted.pages)
        if len(concepts) != len(extracted.pages):
            raise ValueError("A concept assignment is required for every PDF page")

        document_id = document_id or str(uuid4())
        learning_concept_id = learning_concept_id or f"uploaded_{document_id.replace('-', '')}"
        uploaded_at = datetime.now(timezone.utc).isoformat()
        with connect(self.database_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute("SELECT 1 FROM modules WHERE id = ?", (module_id,)).fetchone() is None:
                raise KeyError(f"Unknown module: {module_id}")
            if connection.execute(
                "SELECT 1 FROM documents WHERE module_id = ? AND sha256 = ?",
                (module_id, metadata.sha256),
            ).fetchone() is not None:
                raise DuplicateDocumentError(
                    "This PDF has already been uploaded to the selected module."
                )

            connection.execute(
                """INSERT INTO documents
                   (id, module_id, concept_id, original_filename, uploader_id,
                    file_size, page_count, sha256, uploaded_at, pdf_bytes,
                    learning_concept_id, topic_title, summary, analysis_source, analysis_diagnostics)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    document_id, module_id, concept_id, metadata.original_filename,
                    uploader_id, metadata.file_size, extracted.total_page_count,
                    metadata.sha256, uploaded_at, pdf_bytes, learning_concept_id,
                    topic_title, summary, analysis_source, analysis_diagnostics,
                ),
            )
            slide_order = int(connection.execute(
                "SELECT COALESCE(MAX(slide_order), 0) FROM slides WHERE module_id = ?",
                (module_id,),
            ).fetchone()[0])
            created_slides: list[dict[str, Any]] = []
            for page, page_concept_id in zip(extracted.pages, concepts, strict=True):
                slide_order += 1
                title = f"{metadata.original_filename} — page {page.page_number}"
                cursor = connection.execute(
                    """INSERT INTO slides
                       (module_id, slide_number, slide_order, concept_id, title,
                        content_md, key_terms_json, source_type, document_id, page_number)
                       VALUES (?, ?, ?, ?, ?, ?, '[]', 'uploaded', ?, ?)""",
                    (
                        module_id, slide_order, slide_order, page_concept_id, title,
                        page.text, document_id, page.page_number,
                    ),
                )
                created_slides.append({
                    "id": int(cursor.lastrowid),
                    "slide_number": slide_order,
                    "page_number": page.page_number,
                    "concept_id": page_concept_id,
                    "title": title,
                })

            for edge in prerequisite_suggestions or []:
                prerequisite_document_id = str(edge["prerequisite_document_id"])
                dependent_document_id = str(edge["dependent_document_id"])
                if prerequisite_document_id == dependent_document_id:
                    raise ValueError("A document cannot be its own prerequisite")
                endpoints = connection.execute(
                    """SELECT COUNT(*) FROM documents WHERE module_id = ?
                       AND id IN (?, ?)""",
                    (module_id, prerequisite_document_id, dependent_document_id),
                ).fetchone()[0]
                if endpoints != 2:
                    raise ValueError("Prerequisite suggestions must reference documents in this module")
                connection.execute(
                    """INSERT OR IGNORE INTO document_prerequisites
                       (module_id, prerequisite_document_id, dependent_document_id,
                        status, source, evidence, created_at)
                       VALUES (?, ?, ?, 'suggested', ?, ?, ?)""",
                    (
                        module_id, prerequisite_document_id, dependent_document_id,
                        str(edge["source"]), str(edge.get("evidence", "")), uploaded_at,
                    ),
                )

            students = connection.execute("SELECT id FROM users WHERE role = 'student'").fetchall()
            connection.executemany(
                """INSERT OR IGNORE INTO student_mastery
                   (user_id, concept_id, score, evidence_source) VALUES (?, ?, 0.0, 'unassessed')""",
                [(row["id"], learning_concept_id) for row in students],
            )

            question_rows = assessment_questions or []
            next_question_id = int(connection.execute(
                "SELECT COALESCE(MAX(id), 0) + 1 FROM assessments"
            ).fetchone()[0])
            for offset, question in enumerate(question_rows):
                connection.execute(
                    """INSERT INTO assessments(id, concept_id, question, options_json, correct_index,
                              supporting_evidence, supporting_page_number, generation_source, is_active)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)""",
                    (
                        next_question_id + offset, learning_concept_id,
                        str(question["question"]),
                        json.dumps(question["options"], ensure_ascii=False),
                        int(question["correct_index"]),
                        str(question.get("supporting_evidence", "")),
                        question.get("supporting_page_number"),
                        str(question.get("generation_source", "deterministic")),
                    ),
                )

        document = {
            "id": document_id, "module_id": module_id, "concept_id": concept_id,
            "original_filename": metadata.original_filename, "uploader_id": uploader_id,
            "file_size": metadata.file_size, "page_count": extracted.total_page_count,
            "sha256": metadata.sha256, "uploaded_at": uploaded_at,
            "learning_concept_id": learning_concept_id, "topic_title": topic_title,
            "summary": summary, "analysis_source": analysis_source,
            "analysis_diagnostics": analysis_diagnostics,
            "prerequisite_relationships": [],
        }
        persisted = next((item for item in self.list_documents(module_id) if item["id"] == document_id), None)
        if persisted is not None:
            document["prerequisite_relationships"] = persisted["prerequisite_relationships"]
            document["assessment_count"] = persisted["assessment_count"]
            document["assessment_source"] = persisted["assessment_source"]
            document["analysis_diagnostics"] = persisted["analysis_diagnostics"]
        return {"document": document, "slides": created_slides}

    def regenerate_document_analysis(self, document_id: str, analysis: dict[str, Any]) -> dict[str, Any] | None:
        """Refresh analysis and replace unattempted questions without losing progress."""
        with connect(self.database_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            doc = connection.execute(
                "SELECT learning_concept_id FROM documents WHERE id = ?", (document_id,)
            ).fetchone()
            if doc is None:
                return None
            concept_id = str(doc["learning_concept_id"] or "")
            connection.execute(
                "UPDATE documents SET topic_title = ?, summary = ?, analysis_source = ?, analysis_diagnostics = ? WHERE id = ?",
                (analysis["topic_title"], analysis["summary"], analysis["analysis_source"],
                 analysis.get("analysis_diagnostics", ""), document_id),
            )
            current = connection.execute(
                "SELECT COUNT(*) FROM assessments WHERE concept_id = ? AND is_active = 1", (concept_id,)
            ).fetchone()[0]
            attempted = connection.execute(
                """SELECT COUNT(*) FROM assessment_results r JOIN assessments a ON a.id = r.assessment_id
                   WHERE a.concept_id = ?""", (concept_id,)
            ).fetchone()[0]
            if attempted:
                connection.execute(
                    """UPDATE assessments SET is_active = 0 WHERE concept_id = ? AND is_active = 1
                       AND (trim(supporting_evidence) = '' OR supporting_page_number IS NULL
                            OR lower(question) LIKE '%which statement is supported by this uploaded lecture%'
                            OR lower(options_json) LIKE '%states the opposite of this statement%'
                            OR lower(options_json) LIKE '%topic is unrelated to its subject%')""", (concept_id,),
                )
                active_count = int(connection.execute(
                    "SELECT COUNT(*) FROM assessments WHERE concept_id = ? AND is_active = 1", (concept_id,)
                ).fetchone()[0])
                status = "preserved_history_retired_invalid" if active_count < current else "preserved_existing_progress"
                return {"assessment_status": status, "assessment_count": active_count}
            connection.execute("DELETE FROM assessments WHERE concept_id = ?", (concept_id,))
            questions = analysis.get("assessment_questions", [])
            next_id = int(connection.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM assessments").fetchone()[0])
            for offset, question in enumerate(questions):
                connection.execute(
                    """INSERT INTO assessments(id, concept_id, question, options_json, correct_index,
                              supporting_evidence, supporting_page_number, generation_source, is_active)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)""",
                    (next_id + offset, concept_id, question["question"],
                     json.dumps(question["options"], ensure_ascii=False), question["correct_index"],
                     question.get("supporting_evidence", ""), question.get("supporting_page_number"),
                     question.get("generation_source", "deterministic")),
                )
            source = analysis.get("assessment_source", "unavailable")
            status = f"available_{source}" if questions else "unavailable"
            return {"assessment_status": status, "assessment_count": len(questions)}

    def mark_summary_unavailable(self, document_id: str, diagnostic: str) -> None:
        """Hide a persisted summary that no longer passes quality checks."""
        with connect(self.database_path) as connection:
            connection.execute(
                """UPDATE documents SET summary = 'Summary unavailable', analysis_source = 'unavailable',
                          analysis_diagnostics = ? WHERE id = ?""", (diagnostic[:500], document_id),
            )

    def set_analysis_diagnostics(self, document_id: str, diagnostic: str) -> None:
        with connect(self.database_path) as connection:
            connection.execute("UPDATE documents SET analysis_diagnostics = ? WHERE id = ?", (diagnostic[:500], document_id))

    def document_materials(self, module_id: str) -> list[dict[str, Any]]:
        """Return each uploaded document and all persisted page text for curriculum analysis."""
        with connect(self.database_path) as connection:
            documents = connection.execute(
                """SELECT id, module_id, learning_concept_id, topic_title, summary,
                          analysis_source, analysis_diagnostics, original_filename
                   FROM documents WHERE module_id = ? ORDER BY uploaded_at, id""",
                (module_id,),
            ).fetchall()
            slides = connection.execute(
                """SELECT document_id, page_number, content_md FROM slides
                   WHERE module_id = ? AND source_type = 'uploaded'
                   ORDER BY document_id, page_number""",
                (module_id,),
            ).fetchall()
        pages_by_document: dict[str, list[dict[str, Any]]] = {}
        for slide in slides:
            pages_by_document.setdefault(str(slide["document_id"]), []).append({
                "page_number": int(slide["page_number"]),
                "text": str(slide["content_md"]),
            })
        return [
            {**dict(document), "pages": pages_by_document.get(str(document["id"]), [])}
            for document in documents
        ]

    def curriculum_nodes(self, module_id: str | None = None) -> list[dict[str, Any]]:
        clauses = "WHERE d.learning_concept_id IS NOT NULL"
        parameters: list[str] = []
        if module_id is not None:
            clauses += " AND d.module_id = ?"
            parameters.append(module_id)
        with connect(self.database_path) as connection:
            rows = connection.execute(
                f"""SELECT d.learning_concept_id AS id, d.module_id, d.id AS document_id,
                           d.original_filename, d.topic_title AS title, d.summary, d.analysis_source,
                           (SELECT GROUP_CONCAT(ordered_slides.id, ',') FROM
                               (SELECT id FROM slides WHERE document_id = d.id ORDER BY page_number) ordered_slides
                           ) AS slide_ids
                    FROM documents d
                    {clauses}
                    ORDER BY d.uploaded_at, d.id""",
                parameters,
            ).fetchall()
        return [
            {
                "id": row["id"], "module_id": row["module_id"], "document_id": row["document_id"],
                # The source document name is the stable visible learning-node title;
                # topic_title remains available in document metadata but is analysis.
                "title": (
                    str(row["original_filename"][:-4])
                    if str(row["original_filename"]).lower().endswith(".pdf")
                    else str(row["original_filename"])
                ),
                "summary": row["summary"],
                "analysis_source": row["analysis_source"], "source_type": "uploaded",
                "xp_reward": 60,
                "slide_ids": [int(value) for value in (row["slide_ids"] or "").split(",") if value],
            }
            for row in rows
        ]

    def update_document_curriculum(
        self, document_id: str, topic_title: str, summary: str, analysis_source: str,
        learning_concept_id: str, prerequisite_suggestions: list[dict[str, Any]],
        assessment_questions: list[dict[str, Any]],
    ) -> None:
        """Idempotently backfill analysis for documents uploaded before curriculum nodes."""
        with connect(self.database_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT module_id FROM documents WHERE id = ?", (document_id,)).fetchone()
            if row is None:
                return
            module_id = str(row["module_id"])
            connection.execute(
                """UPDATE documents SET topic_title = ?, summary = ?, analysis_source = ?, learning_concept_id = ?
                   WHERE id = ? AND learning_concept_id IS NULL""",
                (topic_title, summary, analysis_source, learning_concept_id, document_id),
            )
            for edge in prerequisite_suggestions:
                prerequisite_id = str(edge["prerequisite_document_id"])
                dependent_id = str(edge["dependent_document_id"])
                if prerequisite_id == dependent_id:
                    continue
                endpoints = connection.execute(
                    "SELECT COUNT(*) FROM documents WHERE module_id = ? AND id IN (?, ?)",
                    (module_id, prerequisite_id, dependent_id),
                ).fetchone()[0]
                if endpoints != 2:
                    continue
                connection.execute(
                    """INSERT OR IGNORE INTO document_prerequisites
                       (module_id, prerequisite_document_id, dependent_document_id, status, source, evidence, created_at)
                       VALUES (?, ?, ?, 'suggested', ?, ?, datetime('now'))""",
                    (module_id, prerequisite_id, dependent_id, edge["source"], edge.get("evidence", "")),
                )
            concept_id = connection.execute(
                "SELECT learning_concept_id FROM documents WHERE id = ?", (document_id,)
            ).fetchone()[0]
            students = connection.execute("SELECT id FROM users WHERE role = 'student'").fetchall()
            connection.executemany(
                """INSERT OR IGNORE INTO student_mastery(user_id, concept_id, score, evidence_source)
                   VALUES (?, ?, 0.0, 'unassessed')""",
                [(student["id"], concept_id) for student in students],
            )
            count = connection.execute(
                "SELECT COUNT(*) FROM assessments WHERE concept_id = ?", (concept_id,)
            ).fetchone()[0]
            if not count and assessment_questions:
                next_id = int(connection.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM assessments").fetchone()[0])
                for offset, question in enumerate(assessment_questions):
                    connection.execute(
                        """INSERT INTO assessments(id, concept_id, question, options_json, correct_index,
                                  supporting_evidence, supporting_page_number, generation_source, is_active)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)""",
                        (next_id + offset, concept_id, question["question"],
                         json.dumps(question["options"], ensure_ascii=False), question["correct_index"],
                         question.get("supporting_evidence", ""), question.get("supporting_page_number"),
                         question.get("generation_source", "deterministic")),
                    )

    def prerequisite_relationships(
        self,
        module_id: str | None = None,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        with connect(self.database_path) as connection:
            return self._document_relationships(connection, module_id, status)

    def confirm_prerequisite(self, module_id: str, edge_id: int) -> dict[str, Any] | None:
        with connect(self.database_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "UPDATE document_prerequisites SET status = 'confirmed', source = 'lecturer' WHERE id = ? AND module_id = ?",
                (edge_id, module_id),
            )
            row = connection.execute(
                "SELECT id FROM document_prerequisites WHERE id = ? AND module_id = ?",
                (edge_id, module_id),
            ).fetchone()
            if row is None:
                return None
            result = next((item for item in self._document_relationships(connection, module_id)
                           if item["edge_id"] == edge_id), None)
            return result

    @staticmethod
    def _document_relationships(connection: Any, module_id: str | None = None, status: str | None = None) -> list[dict[str, Any]]:
        clauses: list[str] = []
        parameters: list[str] = []
        if module_id is not None:
            clauses.append("edge.module_id = ?")
            parameters.append(module_id)
        if status is not None:
            clauses.append("edge.status = ?")
            parameters.append(status)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = connection.execute(
            f"""SELECT edge.id AS edge_id, edge.module_id,
                       edge.prerequisite_document_id, prerequisite.learning_concept_id AS prerequisite_concept_id,
                       CASE WHEN lower(prerequisite.original_filename) LIKE '%.pdf'
                            THEN substr(prerequisite.original_filename, 1, length(prerequisite.original_filename) - 4)
                            ELSE prerequisite.original_filename END AS prerequisite_title,
                       edge.dependent_document_id, dependent.learning_concept_id AS dependent_concept_id,
                       CASE WHEN lower(dependent.original_filename) LIKE '%.pdf'
                            THEN substr(dependent.original_filename, 1, length(dependent.original_filename) - 4)
                            ELSE dependent.original_filename END AS dependent_title,
                       edge.status, edge.source, edge.evidence, edge.created_at
                FROM document_prerequisites edge
                JOIN documents prerequisite ON prerequisite.id = edge.prerequisite_document_id
                JOIN documents dependent ON dependent.id = edge.dependent_document_id
                {where}
                ORDER BY edge.id""",
            parameters,
        ).fetchall()
        return [dict(row) for row in rows]

    def get_document_for_reclassification(self, module_id: str, document_id: str) -> dict[str, Any] | None:
        """Load stored PDF bytes and its lecturer-selected fallback concept internally."""
        with connect(self.database_path) as connection:
            row = connection.execute(
                """SELECT id, module_id, concept_id, original_filename, page_count, pdf_bytes
                   FROM documents WHERE id = ? AND module_id = ?""",
                (document_id, module_id),
            ).fetchone()
        return dict(row) if row is not None else None

    def reclassify_uploaded_document(
        self,
        module_id: str,
        document_id: str,
        page_concept_ids: list[str],
    ) -> list[dict[str, Any]] | None:
        """Update existing page classifications atomically without creating rows."""
        with connect(self.database_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            document = connection.execute(
                "SELECT page_count FROM documents WHERE id = ? AND module_id = ?",
                (document_id, module_id),
            ).fetchone()
            if document is None:
                return None
            pages = connection.execute(
                """SELECT id, slide_number, page_number, concept_id, title
                   FROM slides WHERE document_id = ? ORDER BY page_number""",
                (document_id,),
            ).fetchall()
            if len(pages) != document["page_count"] or len(page_concept_ids) != len(pages):
                raise ValueError("Stored document pages do not match its page count")
            result: list[dict[str, Any]] = []
            for page, concept_id in zip(pages, page_concept_ids, strict=True):
                connection.execute(
                    "UPDATE slides SET concept_id = ? WHERE id = ?",
                    (concept_id, page["id"]),
                )
                result.append({
                    "id": int(page["id"]),
                    "slide_number": int(page["slide_number"]),
                    "page_number": int(page["page_number"]),
                    "concept_id": concept_id,
                    "title": page["title"],
                })
        return result

    def list_slides(
        self,
        module_id: str | None = None,
        concept_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """List slides in stable module order, optionally filtered by module/concept."""
        clauses: list[str] = []
        parameters: list[str] = []
        if module_id is not None:
            clauses.append("s.module_id = ?")
            parameters.append(module_id)
        if concept_id is not None:
            clauses.append("s.concept_id = ?")
            parameters.append(concept_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with connect(self.database_path) as connection:
            rows = connection.execute(
                f"""SELECT s.*, d.original_filename AS document_name
                    FROM slides s
                    LEFT JOIN documents d ON d.id = s.document_id
                    {where}
                    ORDER BY s.module_id, s.slide_order, s.id""",
                parameters,
            ).fetchall()
        return [self._slide_from_row(row) for row in rows]

    def get_slide(self, slide_id: int) -> dict[str, Any] | None:
        """Retrieve one persisted slide by its stable ID."""
        with connect(self.database_path) as connection:
            row = connection.execute(
                """SELECT s.*, d.original_filename AS document_name
                   FROM slides s LEFT JOIN documents d ON d.id = s.document_id
                   WHERE s.id = ?""",
                (slide_id,),
            ).fetchone()
        return self._slide_from_row(row) if row is not None else None

    def get_all_slides(self) -> list[dict[str, Any]]:
        """Return the complete collection for future retrieval-service integration."""
        return self.list_slides()

    def list_document_slides(self, document_id: str) -> list[dict[str, Any]]:
        """Return persisted PDF pages in their original page order."""
        with connect(self.database_path) as connection:
            rows = connection.execute(
                """SELECT s.*, d.original_filename AS document_name
                   FROM slides s JOIN documents d ON d.id = s.document_id
                   WHERE s.document_id = ? AND s.source_type = 'uploaded'
                   ORDER BY s.page_number, s.id""", (document_id,),
            ).fetchall()
        return [self._slide_from_row(row) for row in rows]

    @staticmethod
    def _slide_from_row(row: Any) -> dict[str, Any]:
        return {
            "id": int(row["id"]),
            "module_id": row["module_id"],
            "slide_number": int(row["slide_number"]),
            "slide_order": int(row["slide_order"]),
            "concept_id": row["concept_id"],
            "title": row["title"],
            "content_md": row["content_md"],
            "key_terms": json.loads(row["key_terms_json"]),
            "source_type": row["source_type"],
            "document_id": row["document_id"],
            "document_name": row["document_name"],
            "page_number": row["page_number"],
        }
