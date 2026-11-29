"""FastAPI application for the backend demo endpoints implemented so far."""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI

from app.config import DATABASE_PATH
from app.routers.confusion import router as confusion_router
from app.routers.dashboard import router as dashboard_router
from app.routers.peers import router as peers_router
from app.routers.assessments import router as assessments_router
from app.routers.progress import router as progress_router
from app.routers.users import router as users_router
from app.routers.slides import router as slides_router
from app.routers.modules import router as modules_router
from app.routers.documents import router as documents_router
from app.routers.demo import router as demo_router
from app.services.assessment_service import AssessmentService, ProgressService
from app.services.confusion_service import ConfusionService
from app.services.llm_service import BridgeExplanationService, BridgeProvider, configured_bridge_provider
from app.services.peer_matching import PeerMatchingService
from app.services.document_curriculum_service import DocumentCurriculumService


def create_app(
    database_path: str | Path = DATABASE_PATH,
    bridge_provider: BridgeProvider | None = None,
) -> FastAPI:
    provider = bridge_provider or configured_bridge_provider()
    bridge = BridgeExplanationService(provider=provider)
    service = ConfusionService(database_path, bridge=bridge)
    assessment_service = AssessmentService(database_path, service.graph)
    peer_matching_service = PeerMatchingService(database_path, service.graph)
    progress_service = ProgressService(database_path, service.graph)
    document_curriculum_service = DocumentCurriculumService(service.slide_repository, service.graph)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        service.initialize()
        document_curriculum_service.initialize()
        yield

    application = FastAPI(title="Edu-Ecosystem API", lifespan=lifespan)
    application.state.confusion_service = service
    application.state.assessment_service = assessment_service
    application.state.peer_matching_service = peer_matching_service
    application.state.progress_service = progress_service
    application.state.document_curriculum_service = document_curriculum_service

    @application.get("/api/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok", "llm_provider": service.bridge.provider.name}

    application.include_router(confusion_router)
    application.include_router(dashboard_router)
    application.include_router(peers_router)
    application.include_router(assessments_router)
    application.include_router(progress_router)
    application.include_router(users_router)
    application.include_router(slides_router)
    application.include_router(modules_router)
    application.include_router(documents_router)
    application.include_router(demo_router)
    return application


app = create_app()
