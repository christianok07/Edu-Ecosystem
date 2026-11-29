"""Lecture slide listing endpoint."""

from fastapi import APIRouter, HTTPException, Request

from app.schemas import SlideResponse
from app.services.slide_repository import SlideRepository


router = APIRouter(prefix="/api/slides", tags=["slides"])


@router.get("", response_model=list[SlideResponse], response_model_exclude_none=True)
def list_slides(
    request: Request,
    module_id: str | None = None,
    concept_id: str | None = None,
) -> list[dict]:
    repository: SlideRepository = request.app.state.confusion_service.slide_repository
    if module_id is not None and not repository.module_exists(module_id):
        raise HTTPException(status_code=404, detail=f"Unknown module: {module_id}")

    graph = request.app.state.confusion_service.graph
    if concept_id is not None and concept_id not in graph.graph:
        raise HTTPException(status_code=404, detail=f"Unknown concept: {concept_id}")

    response: list[dict] = []
    for slide in repository.list_slides(module_id=module_id, concept_id=concept_id):
        item = {
            "id": slide["id"],
            "slide_number": slide["slide_number"],
            "concept_id": slide["concept_id"],
            "title": slide["title"],
            "content_md": slide["content_md"],
            "key_terms": slide["key_terms"],
        }
        if slide["source_type"] == "uploaded":
            item.update({
                "document_id": slide["document_id"],
                "document_name": slide["document_name"],
                "page_number": slide["page_number"],
            })
        response.append(item)
    return response
