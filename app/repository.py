"""Monitor CRUD trên DynamoDB. Schema dùng chung với Lambda (xem lambdas/src/store.py):

  pk=MON#<id>  sk=META   id, url, interval_seconds, timeout_seconds, created_at,
                         gsi1pk=MONITOR, gsi1sk=<created_at>
"""

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from boto3.dynamodb.conditions import Key

from app.db import Dynamo
from app.models import Monitor, MonitorCreate

META_SK = "META"
STATE_SK = "STATE"


class MonitorLimitReached(Exception):
    def __init__(self, limit: int) -> None:
        super().__init__(f"monitor limit reached (max {limit})")
        self.limit = limit


def _to_monitor(item: dict[str, Any]) -> Monitor:
    return Monitor(
        id=item["id"],
        url=item["url"],
        interval_seconds=int(item["interval_seconds"]),
        timeout_seconds=int(item["timeout_seconds"]),
        created_at=item["created_at"],
    )


class MonitorRepository:
    def __init__(self, db: Dynamo, max_monitors: int) -> None:
        self._db = db
        self._max = max_monitors

    def _query_index(self, **extra: Any) -> list[dict[str, Any]]:
        table = self._db.table()
        kwargs: dict[str, Any] = {
            "IndexName": "gsi1",
            "KeyConditionExpression": Key("gsi1pk").eq("MONITOR"),
            **extra,
        }
        pages: list[dict[str, Any]] = []
        while True:
            resp = table.query(**kwargs)
            pages.append(resp)
            if "LastEvaluatedKey" not in resp:
                return pages
            kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]

    def count(self) -> int:
        return sum(p["Count"] for p in self._query_index(Select="COUNT"))

    def list(self) -> list[Monitor]:
        monitors = [_to_monitor(i) for p in self._query_index() for i in p["Items"]]
        return sorted(monitors, key=lambda m: m.created_at)

    def get(self, monitor_id: str) -> Monitor | None:
        resp = self._db.table().get_item(Key={"pk": f"MON#{monitor_id}", "sk": META_SK})
        item = resp.get("Item")
        return _to_monitor(item) if item else None

    def create(self, payload: MonitorCreate) -> Monitor:
        if self.count() >= self._max:
            raise MonitorLimitReached(self._max)
        created_at = datetime.now(timezone.utc)
        monitor = Monitor(
            id=uuid4().hex,
            url=str(payload.url),
            interval_seconds=payload.interval_seconds,
            timeout_seconds=payload.timeout_seconds,
            created_at=created_at,
        )
        iso = created_at.isoformat()
        self._db.table().put_item(
            Item={
                "pk": f"MON#{monitor.id}",
                "sk": META_SK,
                "id": monitor.id,
                "url": monitor.url,
                "interval_seconds": monitor.interval_seconds,
                "timeout_seconds": monitor.timeout_seconds,
                "created_at": iso,
                "gsi1pk": "MONITOR",
                "gsi1sk": iso,
            },
            ConditionExpression="attribute_not_exists(pk)",
        )
        return monitor

    def delete(self, monitor_id: str) -> bool:
        """Xoá META và STATE. HIST tự hết hạn nhờ TTL (7 ngày)."""
        table = self._db.table()
        pk = f"MON#{monitor_id}"
        resp = table.delete_item(Key={"pk": pk, "sk": META_SK}, ReturnValues="ALL_OLD")
        if "Attributes" not in resp:
            return False
        table.delete_item(Key={"pk": pk, "sk": STATE_SK})
        return True
