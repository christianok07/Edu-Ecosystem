"""Repeatable demo-data controls."""

from fastapi import APIRouter, Body, Request

from app.schemas import SimulateConfusionRequest
from app.services.confusion_service import ConfusionService


router = APIRouter(prefix="/api/demo", tags=["demo"])


@router.post("/simulate-confusion")
def simulate_confusion(
    request: Request,
    payload: SimulateConfusionRequest = Body(default=SimulateConfusionRequest()),
) -> dict:
    service: ConfusionService = request.app.state.confusion_service
    return service.simulate_confusion(payload.count)


@router.post("/reset")
def reset_demo(request: Request) -> dict[str, str]:
    service: ConfusionService = request.app.state.confusion_service
    service.reset_demo_data()
    return {"status": "reset"}


@router.post("/reset-simulated-confusion")
def reset_simulated_confusion(request: Request) -> dict:
    service: ConfusionService = request.app.state.confusion_service
    return service.reset_simulated_confusion()
