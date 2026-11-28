from fastapi import APIRouter, Request

from app.models import StatusResponse
from app.status_service import build_status

router = APIRouter(tags=["status"])


@router.get("/status", response_model=StatusResponse)
def get_status(request: Request) -> StatusResponse:
    state = request.app.state
    return state.status_cache.get(lambda: build_status(state.db, state.repo))
