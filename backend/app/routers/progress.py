from fastapi import APIRouter, HTTPException, Request

from app.services.assessment_service import ProgressService


router = APIRouter(prefix="/api/students", tags=["progress"])


@router.get("/{student_id}/progress")
def student_progress(student_id: str, request: Request) -> dict:
    service: ProgressService = request.app.state.progress_service
    try:
        return service.get_progress(student_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error).strip("'")) from error
