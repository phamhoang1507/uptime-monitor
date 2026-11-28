"""DynamoDB single-table access.

  pk=MON#<id>  sk=META             cấu hình monitor, gsi1pk=MONITOR, gsi1sk=<created_at>
  pk=MON#<id>  sk=STATE            trạng thái hiện tại
  pk=MON#<id>  sk=HIST#<epoch_ms>  mỗi lần check, expires_at = TTL
  pk=DEDUP#<id>#<status>#<prev_since>  sk=-   khoá idempotency alert, expires_at = TTL
"""

import time
from typing import Any, Dict, Iterable, List, Optional

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from logic import Decision
from probe import ProbeResult

STATE_SK = "STATE"
META_SK = "META"
DEDUP_TTL_SECONDS = 24 * 3600


def _plain(item: Dict[str, Any]) -> Dict[str, Any]:
    """Chuyển Decimal của boto3 về int/float."""
    out: Dict[str, Any] = {}
    for key, value in item.items():
        if hasattr(value, "as_tuple"):
            out[key] = int(value) if value == value.to_integral_value() else float(value)
        else:
            out[key] = value
    return out


class Store:
    def __init__(self, table_name: str, history_ttl_days: int = 7, resource=None) -> None:
        self._resource = resource or boto3.resource("dynamodb")
        self._table = self._resource.Table(table_name)
        self._table_name = table_name
        self._history_ttl_seconds = history_ttl_days * 86400

    def list_monitors(self) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        kwargs: Dict[str, Any] = {
            "IndexName": "gsi1",
            "KeyConditionExpression": Key("gsi1pk").eq("MONITOR"),
        }
        while True:
            resp = self._table.query(**kwargs)
            items.extend(_plain(i) for i in resp["Items"])
            if "LastEvaluatedKey" not in resp:
                break
            kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]
        return items

    def get_states(self, monitor_ids: Iterable[str]) -> Dict[str, Dict[str, Any]]:
        ids = list(monitor_ids)
        states: Dict[str, Dict[str, Any]] = {}
        for start in range(0, len(ids), 100):
            pending = {
                self._table_name: {
                    "Keys": [{"pk": f"MON#{i}", "sk": STATE_SK} for i in ids[start : start + 100]]
                }
            }
            while pending:
                resp = self._resource.batch_get_item(RequestItems=pending)
                for item in resp["Responses"].get(self._table_name, []):
                    states[item["pk"].split("#", 1)[1]] = _plain(item)
                pending = resp.get("UnprocessedKeys") or {}
        return states

    def claim_alert(self, monitor_id: str, decision: Decision) -> Optional[str]:
        """Ghi khoá dedup. Trả về key nếu là lần đầu (được phép gửi), None nếu đã có."""
        key = f"DEDUP#{monitor_id}#{decision.new_status}#{decision.prev_since}"
        try:
            self._table.put_item(
                Item={"pk": key, "sk": "-", "expires_at": int(time.time()) + DEDUP_TTL_SECONDS},
                ConditionExpression="attribute_not_exists(pk)",
            )
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return None
            raise
        return key

    def release_alert(self, dedup_key: str) -> None:
        self._table.delete_item(Key={"pk": dedup_key, "sk": "-"})

    def save_result(self, monitor_id: str, result: ProbeResult, decision: Decision) -> None:
        state: Dict[str, Any] = {
            "pk": f"MON#{monitor_id}",
            "sk": STATE_SK,
            "status": decision.new_status,
            "since": decision.since,
            "last_check": result.checked_at,
            "consecutive_failures": decision.consecutive_failures,
        }
        if result.latency_ms is not None:
            state["last_latency_ms"] = result.latency_ms
        if result.status_code is not None:
            state["last_status_code"] = result.status_code
        if result.error:
            state["last_error"] = result.error
        self._table.put_item(Item=state)

        hist: Dict[str, Any] = {
            "pk": f"MON#{monitor_id}",
            "sk": f"HIST#{int(time.time() * 1000):013d}",
            "ok": 1 if result.ok else 0,
            "expires_at": int(time.time()) + self._history_ttl_seconds,
        }
        if result.latency_ms is not None:
            hist["ms"] = result.latency_ms
        self._table.put_item(Item=hist)
