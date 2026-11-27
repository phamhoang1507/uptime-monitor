from datetime import datetime, timezone
from uuid import uuid4

from redis.asyncio import Redis

from app.models import Monitor, MonitorCreate

INDEX_KEY = "monitors"


def monitor_key(monitor_id: str) -> str:
    return f"monitor:{monitor_id}"


class MonitorRepository:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def create(self, payload: MonitorCreate) -> Monitor:
        monitor = Monitor(
            id=uuid4().hex,
            url=str(payload.url),
            interval_seconds=payload.interval_seconds,
            timeout_seconds=payload.timeout_seconds,
            created_at=datetime.now(timezone.utc),
        )
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.set(monitor_key(monitor.id), monitor.model_dump_json())
            pipe.sadd(INDEX_KEY, monitor.id)
            await pipe.execute()
        return monitor

    async def get(self, monitor_id: str) -> Monitor | None:
        raw = await self._redis.get(monitor_key(monitor_id))
        return Monitor.model_validate_json(raw) if raw else None

    async def list(self) -> list[Monitor]:
        ids = await self._redis.smembers(INDEX_KEY)
        if not ids:
            return []
        raws = await self._redis.mget([monitor_key(i) for i in ids])
        monitors = [Monitor.model_validate_json(r) for r in raws if r]
        return sorted(monitors, key=lambda m: m.created_at)

    async def delete(self, monitor_id: str) -> bool:
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.delete(monitor_key(monitor_id))
            pipe.srem(INDEX_KEY, monitor_id)
            deleted, _ = await pipe.execute()
        return deleted == 1
