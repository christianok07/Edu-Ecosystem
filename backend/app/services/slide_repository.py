"""SQLite-backed access to seeded and uploaded lecture slides."""

from __future__ import annotations

import json
from typing import Any

from app.db import connect
from app.seed_data import DEMO_MODULE, SLIDES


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
