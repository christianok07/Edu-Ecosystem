"""SQLite-backed access to seeded and uploaded lecture slides."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from hashlib import sha256
from typing import Any
from uuid import uuid4

from app.db import connect
from app.seed_data import DEMO_MODULE, SLIDES
from app.services.pdf_extraction_service import ExtractedPdfDocument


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

    def list_documents(self, module_id: str) -> list[dict[str, Any]]:
        """List document metadata without returning stored PDF bytes."""
        with connect(self.database_path) as connection:
            rows = connection.execute(
                """SELECT id, module_id, concept_id, original_filename, uploader_id,
                          file_size, page_count, sha256, uploaded_at
                   FROM documents WHERE module_id = ? ORDER BY uploaded_at, id""",
                (module_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def create_uploaded_document(
        self,
        module_id: str,
        concept_id: str,
        uploader_id: str,
        pdf_bytes: bytes,
        extracted: ExtractedPdfDocument,
        page_concept_ids: list[str] | None = None,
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

        document_id = str(uuid4())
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
                    file_size, page_count, sha256, uploaded_at, pdf_bytes)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    document_id, module_id, concept_id, metadata.original_filename,
                    uploader_id, metadata.file_size, extracted.total_page_count,
                    metadata.sha256, uploaded_at, pdf_bytes,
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

        document = {
            "id": document_id,
            "module_id": module_id,
            "concept_id": concept_id,
            "original_filename": metadata.original_filename,
            "uploader_id": uploader_id,
            "file_size": metadata.file_size,
            "page_count": extracted.total_page_count,
            "sha256": metadata.sha256,
            "uploaded_at": uploaded_at,
        }
        return {"document": document, "slides": created_slides}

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
