"""Concept graph endpoint, including assessment-backed learner progression."""

from fastapi import APIRouter, HTTPException, Query, Request

from app.services.assessment_service import ProgressService


router = APIRouter(prefix="/api/concepts", tags=["concepts"])


@router.get("/graph")
def concept_graph(
    request: Request,
    user_id: str = Query(..., min_length=1),
) -> dict:
    service: ProgressService = request.app.state.progress_service
    try:
        progress = service.get_progress(user_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error).strip("'")) from error

    mastery = {
        item["concept_id"]: item["mastery"]
        for item in progress["concepts"]
        if item["mastery"] is not None
    }
    return service.graph.skill_tree(mastery)
