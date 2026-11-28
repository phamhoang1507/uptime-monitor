"""Lambda checker: EventBridge gọi mỗi phút -> check các monitor đến hạn -> alert qua SQS."""

import json
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional, Tuple

import boto3

from logic import decide
from probe import ProbeResult, run_check
from store import Store

logger = logging.getLogger()
logger.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

# EventBridge chạy mỗi phút nên có jitter vài giây; không có dung sai này,
# monitor interval=60 sẽ bị bỏ lượt và thực tế chạy mỗi 120s.
DUE_TOLERANCE_SECONDS = 10
MAX_WORKERS = 10

_store: Optional[Store] = None
_sqs = None


def _get_store() -> Store:
    global _store
    if _store is None:
        _store = Store(os.environ["TABLE_NAME"], int(os.environ.get("HISTORY_TTL_DAYS", "7")))
    return _store


def _get_sqs():
    global _sqs
    if _sqs is None:
        _sqs = boto3.client("sqs")
    return _sqs


def _probe(monitor: Dict[str, Any]) -> ProbeResult:
    return run_check(monitor["url"], int(monitor["timeout_seconds"]))


def process_monitor(
    store: Store, sqs, queue_url: str, monitor: Dict[str, Any], prev: Optional[Dict[str, Any]],
    result: ProbeResult, threshold: int,
) -> bool:
    """Trả về True nếu đã đẩy alert vào SQS.

    Thứ tự: dedup -> SQS -> ghi state. Nếu SQS lỗi thì gỡ dedup và để exception nổi lên,
    state chưa đổi nên lần chạy sau tính lại đúng chuyển trạng thái đó (không mất alert).
    """
    decision = decide(prev, result.ok, result.checked_at, threshold)
    alerted = False
    if decision.should_alert:
        dedup_key = store.claim_alert(monitor["id"], decision)
        if dedup_key:
            event = {
                "monitor_id": monitor["id"],
                "url": monitor["url"],
                "status": decision.new_status,
                "previous_status": decision.prev_status,
                "status_code": result.status_code,
                "latency_ms": result.latency_ms,
                "error": result.error,
                "at": result.checked_at,
            }
            try:
                sqs.send_message(QueueUrl=queue_url, MessageBody=json.dumps(event))
            except Exception:
                store.release_alert(dedup_key)
                raise
            alerted = True
    store.save_result(monitor["id"], result, decision)
    return alerted


def handler(event: Any, context: Any) -> Dict[str, int]:
    store = _get_store()
    sqs = _get_sqs()
    queue_url = os.environ["ALERT_QUEUE_URL"]
    threshold = int(os.environ.get("FAILURE_THRESHOLD", "2"))

    monitors = store.list_monitors()
    states = store.get_states(m["id"] for m in monitors)
    now = time.time()
    due = [
        m for m in monitors
        if now - states.get(m["id"], {}).get("last_check", 0)
        >= int(m["interval_seconds"]) - DUE_TOLERANCE_SECONDS
    ]

    # Probe song song bằng thread (stdlib, I/O-bound); ghi DynamoDB tuần tự ở main thread.
    results: List[Tuple[Dict[str, Any], ProbeResult]] = []
    if due:
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            results = list(zip(due, pool.map(_probe, due)))

    alerts = errors = 0
    for monitor, result in results:
        try:
            if process_monitor(store, sqs, queue_url, monitor, states.get(monitor["id"]), result, threshold):
                alerts += 1
            logger.info(
                "check id=%s url=%s ok=%s code=%s ms=%s err=%s",
                monitor["id"], monitor["url"], result.ok, result.status_code,
                result.latency_ms, result.error,
            )
        except Exception:
            errors += 1
            logger.exception("process failed id=%s", monitor["id"])

    summary = {"monitors": len(monitors), "due": len(due), "alerts": alerts, "errors": errors}
    logger.info("summary %s", json.dumps(summary))
    return summary
