"""API và Lambda dùng chung một bảng: monitor tạo qua API phải được checker Lambda xử lý đúng."""

import json
import os
import sys
import time
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lambdas", "src"))

import checker  # noqa: E402
from probe import ProbeResult  # noqa: E402

from app.status_service import StatusCache  # noqa: E402


def probe(ok, error=None):
    return ProbeResult(ok, 200 if ok else None, 42 if ok else None, error, int(time.time()))


def run_checker(results):
    checker._store = None
    checker._sqs = None
    it = iter(results)
    with mock.patch.object(checker, "run_check", side_effect=lambda *a, **k: next(it)):
        return checker.handler({}, None)


def force_due(table, monitor_id):
    table.update_item(
        Key={"pk": f"MON#{monitor_id}", "sk": "STATE"},
        UpdateExpression="SET last_check = :t", ExpressionAttributeValues={":t": 0},
    )


def test_monitor_created_by_api_is_checked_by_lambda_and_visible_in_status(env):
    client, table, queue_url = env
    m = client.post("/monitors", json={"url": "https://example.com", "interval_seconds": 60, "timeout_seconds": 10}).json()

    assert run_checker([probe(True)]) == {"monitors": 1, "due": 1, "alerts": 0, "errors": 0}

    client.app.state.status_cache = StatusCache(0)
    body = client.get("/status").json()
    assert body["overall"] == "operational"
    entry = body["monitors"][0]
    assert entry["id"] == m["id"] and entry["status"] == "UP"
    assert entry["uptime_pct"] == 100.0 and entry["latency_series"] == [42] and entry["last_latency_ms"] == 42


def test_down_flow_end_to_end(env):
    import boto3

    client, table, queue_url = env
    m = client.post("/monitors", json={"url": "https://example.com"}).json()
    run_checker([probe(True)])
    for expected_alerts in (0, 1, 0):  # fail #1 (hysteresis), fail #2 (DOWN), fail #3 (im lặng)
        force_due(table, m["id"])
        assert run_checker([probe(False, "timeout")])["alerts"] == expected_alerts

    client.app.state.status_cache = StatusCache(0)
    entry = client.get("/status").json()["monitors"][0]
    assert entry["status"] == "DOWN" and entry["last_error"] == "timeout"
    assert client.get("/status").json()["overall"] == "incident"

    msgs = boto3.client("sqs").receive_message(QueueUrl=queue_url, MaxNumberOfMessages=10).get("Messages", [])
    assert len(msgs) == 1 and json.loads(msgs[0]["Body"])["status"] == "DOWN"


def test_deleted_monitor_is_no_longer_checked(env):
    client, table, _ = env
    m = client.post("/monitors", json={"url": "https://example.com"}).json()
    run_checker([probe(True)])
    client.delete(f"/monitors/{m['id']}")
    assert run_checker([])["monitors"] == 0
