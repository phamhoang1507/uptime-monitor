import asyncio
import logging
from datetime import datetime, timezone

import httpx
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import Settings
from app.engine import ALERT_QUEUE, DOWN
from app.models import AlertEvent

logger = logging.getLogger("notifier")


def format_message(event: AlertEvent) -> str:
    when = datetime.fromtimestamp(event.at, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    if event.status == DOWN:
        reason = event.error or f"http_{event.status_code}"
        return f"🔴 DOWN: {event.url}\nReason: {reason}\nAt: {when}"
    return f"🟢 RECOVERED: {event.url}\nLatency: {event.latency_ms} ms\nAt: {when}"


async def send_telegram(client: httpx.AsyncClient, settings: Settings, text: str) -> None:
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        return
    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
    try:
        resp = await client.post(
            url, json={"chat_id": settings.telegram_chat_id, "text": text}, timeout=10
        )
    except httpx.HTTPError as exc:
        # Không log exc đầy đủ vì message có thể chứa URL chứa bot token.
        logger.error("telegram send failed: %s", type(exc).__name__)
        return
    if resp.status_code != 200:
        logger.error("telegram send failed: http %s", resp.status_code)


async def run_notifier(
    redis: Redis, client: httpx.AsyncClient, settings: Settings, stop: asyncio.Event
) -> None:
    while not stop.is_set():
        try:
            item = await redis.brpop([ALERT_QUEUE], timeout=5)
        except RedisError as exc:
            logger.error("redis error: %s", exc)
            await asyncio.sleep(2)
            continue
        if item is None:
            continue
        try:
            event = AlertEvent.model_validate_json(item[1])
        except ValueError:
            logger.error("dropping malformed alert payload")
            continue
        text = format_message(event)
        logger.warning("ALERT %s", text.replace("\n", " | "))
        await send_telegram(client, settings, text)
