from fastapi import APIRouter, HTTPException, Request

from app.services.confusion_service import ConfusionService


router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/summary")
def dashboard_summary(request: Request, document_id: str | None = None) -> dict:
    service: ConfusionService = request.app.state.confusion_service
    try:
        return service.dashboard_summary(document_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error).strip("'")) from error
