import json

from redis.asyncio import Redis

from app.checker import CheckResult
from app.core.config import Settings
from app.models import AlertEvent, Monitor

UP = "UP"
DOWN = "DOWN"
UNKNOWN = "UNKNOWN"

ALERT_QUEUE = "alert_queue"  # local stand-in cho SQS
DEDUP_TTL_SECONDS = 3600


def state_key(monitor_id: str) -> str:
    return f"state:{monitor_id}"


def history_key(monitor_id: str) -> str:
    return f"history:{monitor_id}"


def _s(value: object) -> str | int | float:
    return "" if value is None else value  # type: ignore[return-value]


async def record_result(
    redis: Redis, monitor: Monitor, result: CheckResult, settings: Settings
) -> AlertEvent | None:
    """Cập nhật state, ghi history, và chỉ trả về AlertEvent khi có chuyển trạng thái thật sự.

    Chống spam:
    1. Hysteresis: cần `failure_threshold` lần fail liên tiếp mới chuyển DOWN.
    2. Chỉ alert khi UP->DOWN hoặc DOWN->UP; DOWN liên tục không alert lại.
    3. Idempotency: key NX + TTL theo (monitor, status, thời điểm chuyển) chặn event trùng.
    """
    prev = await redis.hgetall(state_key(monitor.id))
    prev_status = prev.get("status") or None
    failures = 0 if result.ok else int(prev.get("consecutive_failures") or 0) + 1

    if result.ok:
        new_status = UP
    elif prev_status == DOWN or failures >= settings.failure_threshold:
        new_status = DOWN
    else:
        new_status = prev_status or UNKNOWN

    changed = new_status != prev_status
    since = result.checked_at if changed else float(prev.get("since") or result.checked_at)

    mapping = {
        "status": new_status,
        "since": since,
        "last_check": result.checked_at,
        "last_latency_ms": _s(result.latency_ms),
        "last_status_code": _s(result.status_code),
        "last_error": _s(result.error),
        "consecutive_failures": failures,
    }
    point = json.dumps({"t": result.checked_at, "ok": int(result.ok), "ms": result.latency_ms})

    async with redis.pipeline(transaction=True) as pipe:
        pipe.hset(state_key(monitor.id), mapping=mapping)
        pipe.lpush(history_key(monitor.id), point)
        pipe.ltrim(history_key(monitor.id), 0, settings.history_size - 1)
        await pipe.execute()

    if not (changed and (new_status == DOWN or prev_status == DOWN)):
        return None

    first_time = await redis.set(
        f"dedup:{monitor.id}:{new_status}:{int(since)}", "1", nx=True, ex=DEDUP_TTL_SECONDS
    )
    if not first_time:
        return None

    event = AlertEvent(
        monitor_id=monitor.id,
        url=monitor.url,
        status=new_status,
        previous_status=prev_status,
        status_code=result.status_code,
        latency_ms=result.latency_ms,
        error=result.error,
        at=result.checked_at,
    )
    await redis.lpush(ALERT_QUEUE, event.model_dump_json())
    return event
