import threading
import time
from decimal import Decimal
from typing import Any, Callable

from boto3.dynamodb.conditions import Key

from app.db import Dynamo
from app.models import MonitorStatus, StatusResponse
from app.repository import STATE_SK, MonitorRepository

DOWN = "DOWN"
UNKNOWN = "UNKNOWN"
HISTORY_LIMIT = 100   # uptime_pct tính trên tối đa 100 lần check gần nhất
SERIES_POINTS = 30    # số điểm latency trên biểu đồ


def _int(value: Any) -> int | None:
    return int(value) if isinstance(value, (int, Decimal)) else None


def _float(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float, Decimal)) else None


def _get_states(db: Dynamo, monitor_ids: list[str]) -> dict[str, dict[str, Any]]:
    states: dict[str, dict[str, Any]] = {}
    resource = db.resource()
    for start in range(0, len(monitor_ids), 100):
        pending: dict[str, Any] = {
            db.table_name: {
                "Keys": [{"pk": f"MON#{i}", "sk": STATE_SK} for i in monitor_ids[start : start + 100]]
            }
        }
        while pending:
            resp = resource.batch_get_item(RequestItems=pending)
            for item in resp["Responses"].get(db.table_name, []):
                states[item["pk"].split("#", 1)[1]] = item
            pending = resp.get("UnprocessedKeys") or {}
    return states


def build_status(db: Dynamo, repo: MonitorRepository) -> StatusResponse:
    monitors = repo.list()
    states = _get_states(db, [m.id for m in monitors])
    table = db.table()

    items: list[MonitorStatus] = []
    for m in monitors:
        state = states.get(m.id, {})
        hist = table.query(
            KeyConditionExpression=Key("pk").eq(f"MON#{m.id}") & Key("sk").begins_with("HIST#"),
            ScanIndexForward=False,  # mới nhất trước
            Limit=HISTORY_LIMIT,
        )["Items"]
        uptime = round(sum(int(h["ok"]) for h in hist) * 100 / len(hist), 2) if hist else None
        series = [_int(h.get("ms")) for h in reversed(hist[:SERIES_POINTS])]
        items.append(
            MonitorStatus(
                id=m.id,
                url=m.url,
                status=state.get("status") or UNKNOWN,
                since=_float(state.get("since")),
                last_check=_float(state.get("last_check")),
                last_latency_ms=_int(state.get("last_latency_ms")),
                last_status_code=_int(state.get("last_status_code")),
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


class StatusCache:
    """Cache TTL trong bộ nhớ. Lock để tránh nhiều request cùng đọc DynamoDB một lúc."""

    def __init__(self, ttl_seconds: float) -> None:
        self._ttl = ttl_seconds
        self._lock = threading.Lock()
        self._value: StatusResponse | None = None
        self._at = 0.0

    def get(self, builder: Callable[[], StatusResponse]) -> StatusResponse:
        with self._lock:
            now = time.monotonic()
            if self._value is not None and now - self._at < self._ttl:
                return self._value
            self._value = builder()
            self._at = now
            return self._value
