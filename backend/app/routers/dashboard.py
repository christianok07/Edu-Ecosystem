from fastapi import APIRouter, Request

from app.services.confusion_service import ConfusionService


router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/summary")
def dashboard_summary(request: Request) -> dict:
    service: ConfusionService = request.app.state.confusion_service
    return service.dashboard_summary()
