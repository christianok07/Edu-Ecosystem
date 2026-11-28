from fastapi import APIRouter, HTTPException, Request

from app.schemas import AssessmentSubmission
from app.services.assessment_service import AssessmentService


router = APIRouter(prefix="/api/assessments", tags=["assessments"])


@router.get("")
def list_assessments(request: Request, concept_id: str | None = None) -> list[dict]:
    service: AssessmentService = request.app.state.assessment_service
    if concept_id is not None and concept_id not in service.graph.graph:
        raise HTTPException(status_code=404, detail=f"Unknown concept: {concept_id}")
    return service.list_assessments(concept_id)


@router.post("/submit")
def submit_assessment(payload: AssessmentSubmission, request: Request) -> dict:
    service: AssessmentService = request.app.state.assessment_service
    try:
        return service.submit(
            payload.user_id,
            payload.concept_id,
            [answer.model_dump() for answer in payload.answers],
        )
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error).strip("'")) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
