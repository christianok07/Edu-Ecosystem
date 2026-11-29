from fastapi import APIRouter, HTTPException, Request

from app.schemas import ConfusionRequest, ConfusionResponse
from app.services.confusion_service import ConfusionService


router = APIRouter(prefix="/api/confusion", tags=["confusion"])


def _service(request: Request) -> ConfusionService:
    return request.app.state.confusion_service


@router.post("", response_model=ConfusionResponse, response_model_exclude_unset=True)
def submit_confusion(payload: ConfusionRequest, request: Request) -> dict:
    try:
        return _service(request).submit(
            user_id=payload.user_id,
            slide_id=payload.slide_id,
            concept_id=payload.concept_id,
            highlighted_term=payload.highlighted_term,
        )
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error).strip("'")) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get("/pulse")
def confusion_pulse(request: Request) -> dict:
    return _service(request).pulse()
