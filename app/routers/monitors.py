from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response, status

from app.models import Monitor, MonitorCreate
from app.repository import MonitorLimitReached, MonitorRepository

router = APIRouter(prefix="/monitors", tags=["monitors"])

MonitorId = Annotated[str, Path(pattern=r"^[0-9a-f]{32}$")]


def get_repository(request: Request) -> MonitorRepository:
    return request.app.state.repo


Repo = Annotated[MonitorRepository, Depends(get_repository)]


@router.post("", response_model=Monitor, status_code=status.HTTP_201_CREATED)
def create_monitor(payload: MonitorCreate, repo: Repo) -> Monitor:
    try:
        return repo.create(payload)
    except MonitorLimitReached as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get("", response_model=list[Monitor])
def list_monitors(repo: Repo) -> list[Monitor]:
    return repo.list()


@router.get("/{monitor_id}", response_model=Monitor)
def get_monitor(monitor_id: MonitorId, repo: Repo) -> Monitor:
    monitor = repo.get(monitor_id)
    if monitor is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="monitor not found")
    return monitor


@router.delete("/{monitor_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_monitor(monitor_id: MonitorId, repo: Repo) -> Response:
    if not repo.delete(monitor_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="monitor not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
