import json
import time

from fastapi import APIRouter, Request

from app.engine import DOWN, UNKNOWN, history_key, state_key
from app.models import MonitorStatus, StatusResponse
from app.repository import MonitorRepository

router = APIRouter(tags=["status"])

SERIES_POINTS = 30


def _opt_int(value: str | None) -> int | None:
    return int(value) if value else None


def _opt_float(value: str | None) -> float | None:
    return float(value) if value else None


@router.get("/status", response_model=StatusResponse)
async def get_status(request: Request) -> StatusResponse:
    redis = request.app.state.redis
    monitors = await MonitorRepository(redis).list()

    raw: list = []
    if monitors:
        async with redis.pipeline(transaction=False) as pipe:
            for m in monitors:
                pipe.hgetall(state_key(m.id))
                pipe.lrange(history_key(m.id), 0, -1)
            raw = await pipe.execute()

    items: list[MonitorStatus] = []
    for idx, m in enumerate(monitors):
        state: dict[str, str] = raw[idx * 2]
        history = [json.loads(h) for h in raw[idx * 2 + 1]]  # mới nhất trước
        uptime = round(sum(p["ok"] for p in history) * 100 / len(history), 2) if history else None
        series = [p["ms"] for p in reversed(history[:SERIES_POINTS])]
        items.append(
            MonitorStatus(
                id=m.id,
                url=m.url,
                status=state.get("status") or UNKNOWN,
                since=_opt_float(state.get("since")),
                last_check=_opt_float(state.get("last_check")),
                last_latency_ms=_opt_int(state.get("last_latency_ms")),
                last_status_code=_opt_int(state.get("last_status_code")),
                last_error=state.get("last_error") or None,
                uptime_pct=uptime,
                latency_series=series,
            )
        )

    if not items:
        overall = "unknown"
    elif any(i.status == DOWN for i in items):
        overall = "incident"
    else:
        overall = "operational"
    return StatusResponse(generated_at=time.time(), overall=overall, monitors=items)
