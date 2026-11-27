import asyncio
import logging
import signal
import time

import httpx
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.checker import run_check
from app.core.config import Settings, get_settings
from app.engine import record_result, state_key
from app.models import Monitor
from app.notifier import run_notifier
from app.repository import MonitorRepository

logger = logging.getLogger("worker")


async def run_tick(redis: Redis, client: httpx.AsyncClient, settings: Settings) -> int:
    """Chạy check cho các monitor đã tới hạn. Trả về số monitor đã check."""
    monitors = await MonitorRepository(redis).list()
    if not monitors:
        return 0

    now = time.time()
    last_checks = await asyncio.gather(*(redis.hget(state_key(m.id), "last_check") for m in monitors))
    due = [m for m, last in zip(monitors, last_checks) if now - float(last or 0) >= m.interval_seconds]
    if not due:
        return 0

    sem = asyncio.Semaphore(settings.max_concurrent_checks)

    async def check_one(monitor: Monitor) -> None:
        async with sem:
            result = await run_check(
                monitor.url,
                monitor.timeout_seconds,
                client=client,
                allow_private=settings.allow_private_targets,
            )
        event = await record_result(redis, monitor, result, settings)
        logger.info(
            "check id=%s url=%s ok=%s code=%s ms=%s err=%s",
            monitor.id, monitor.url, result.ok, result.status_code, result.latency_ms, result.error,
        )
        if event:
            logger.warning("transition id=%s -> %s (queued alert)", monitor.id, event.status)

    outcomes = await asyncio.gather(*(check_one(m) for m in due), return_exceptions=True)
    for monitor, outcome in zip(due, outcomes):
        if isinstance(outcome, Exception):
            logger.error("check crashed id=%s err=%r", monitor.id, outcome)
    return len(due)


async def scheduler(
    redis: Redis, client: httpx.AsyncClient, settings: Settings, stop: asyncio.Event
) -> None:
    while not stop.is_set():
        try:
            await run_tick(redis, client, settings)
        except RedisError as exc:
            logger.error("redis error: %s", exc)
        try:
            await asyncio.wait_for(stop.wait(), timeout=settings.check_tick_seconds)
        except asyncio.TimeoutError:
            pass


async def main() -> None:
    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    logger.info("worker started tick=%ss threshold=%s", settings.check_tick_seconds, settings.failure_threshold)
    async with httpx.AsyncClient(
        follow_redirects=False, headers={"User-Agent": "uptime-monitor/0.1"}
    ) as client:
        await asyncio.gather(
            scheduler(redis, client, settings, stop),
            run_notifier(redis, client, settings, stop),
        )
    await redis.aclose()
    logger.info("worker stopped")


if __name__ == "__main__":
    asyncio.run(main())
