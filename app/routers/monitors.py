from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response, status

from app.models import Monitor, MonitorCreate
from app.repository import MonitorRepository

router = APIRouter(prefix="/monitors", tags=["monitors"])

MonitorId = Annotated[str, Path(pattern=r"^[0-9a-f]{32}$")]


def get_repository(request: Request) -> MonitorRepository:
    return MonitorRepository(request.app.state.redis)


Repo = Annotated[MonitorRepository, Depends(get_repository)]


@router.post("", response_model=Monitor, status_code=status.HTTP_201_CREATED)
async def create_monitor(payload: MonitorCreate, repo: Repo) -> Monitor:
    return await repo.create(payload)


@router.get("", response_model=list[Monitor])
async def list_monitors(repo: Repo) -> list[Monitor]:
    return await repo.list()


@router.get("/{monitor_id}", response_model=Monitor)
async def get_monitor(monitor_id: MonitorId, repo: Repo) -> Monitor:
    monitor = await repo.get(monitor_id)
    if monitor is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="monitor not found")
    return monitor


@router.delete("/{monitor_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_monitor(monitor_id: MonitorId, repo: Repo) -> Response:
    if not await repo.delete(monitor_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="monitor not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
