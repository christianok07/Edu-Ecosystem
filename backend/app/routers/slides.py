"""Lecture slide listing endpoint."""

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from app.seed_data import SLIDES


router = APIRouter(prefix="/api/slides", tags=["slides"])


@router.get("")
def list_slides(request: Request, concept_id: str | None = None) -> list[dict[str, Any]]:
    graph = request.app.state.confusion_service.graph
    if concept_id is not None and concept_id not in graph.graph:
        raise HTTPException(status_code=404, detail=f"Unknown concept: {concept_id}")

    return [
        {
            "id": slide["id"],
            "slide_number": slide["slide_number"],
            "concept_id": slide["concept_id"],
            "title": slide["title"],
            "content_md": slide["content_md"],
            "key_terms": slide["key_terms"],
        }
        for slide in SLIDES
        if concept_id is None or slide["concept_id"] == concept_id
    ]
