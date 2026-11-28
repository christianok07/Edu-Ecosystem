from fastapi import APIRouter, HTTPException, Request

from app.schemas import PeerHelpCompletion, PeerHelpRequest
from app.services.peer_matching import PeerMatchError, PeerMatchingService


router = APIRouter(tags=["peers"])


@router.get("/api/peers/match")
def match_peers(
    user_id: str,
    concept_id: str,
    request: Request,
    highlighted_term: str | None = None,
    slide_id: int | None = None,
) -> dict:
    service: PeerMatchingService = request.app.state.peer_matching_service
    try:
        return service.match(user_id, concept_id, highlighted_term, slide_id)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error).strip("'")) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/api/peer-help")
def start_peer_help(payload: PeerHelpRequest, request: Request) -> dict:
    service: PeerMatchingService = request.app.state.peer_matching_service
    try:
        return service.start_intervention(
            payload.user_id,
            payload.mentor_id,
            payload.concept_id,
            payload.highlighted_term,
            payload.slide_id,
        )
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error).strip("'")) from error
    except PeerMatchError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/api/peer-help/{intervention_id}/complete")
def complete_peer_help(intervention_id: int, payload: PeerHelpCompletion, request: Request) -> dict:
    service: PeerMatchingService = request.app.state.peer_matching_service
    try:
        return service.complete_intervention(intervention_id, payload.successful)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=str(error).strip("'")) from error
