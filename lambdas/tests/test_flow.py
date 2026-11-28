import json
import time
from unittest import mock

import checker
import notifier
from probe import ProbeResult


def add_monitor(aws, mid="a" * 32, url="https://example.com/", interval=60, timeout=10):
    aws["ddb"].Table("uptime-test-data").put_item(Item={
        "pk": f"MON#{mid}", "sk": "META", "id": mid, "url": url,
        "interval_seconds": interval, "timeout_seconds": timeout,
        "created_at": "2026-11-27T00:00:00Z", "gsi1pk": "MONITOR", "gsi1sk": "2026-11-27T00:00:00Z",
    })
    return mid


def result(ok, error=None, code=200, ms=42):
    return ProbeResult(ok, code if ok else None, ms if ok else None, error, int(time.time()))


def run_with(results_iter):
    with mock.patch.object(checker, "run_check", side_effect=lambda *a, **k: next(results_iter)):
        return checker.handler({}, None)


def queue_len(aws):
    attrs = aws["sqs"].get_queue_attributes(QueueUrl=aws["queue_url"], AttributeNames=["ApproximateNumberOfMessages"])
    return int(attrs["Attributes"]["ApproximateNumberOfMessages"])


def force_due(aws, mid):
    """Cho monitor đến hạn ngay: lùi last_check về quá khứ."""
    aws["ddb"].Table("uptime-test-data").update_item(
        Key={"pk": f"MON#{mid}", "sk": "STATE"},
        UpdateExpression="SET last_check = :t", ExpressionAttributeValues={":t": 0},
    )


def test_full_lifecycle_up_down_recovered(aws):
    mid = add_monitor(aws)

    out = run_with(iter([result(True)]))
    assert out == {"monitors": 1, "due": 1, "alerts": 0, "errors": 0}

    # vừa check xong -> chưa đến hạn
    assert run_with(iter([]))["due"] == 0

    force_due(aws, mid)
    assert run_with(iter([result(False, "timeout")]))["alerts"] == 0      # fail #1: hysteresis

    force_due(aws, mid)
    assert run_with(iter([result(False, "timeout")]))["alerts"] == 1      # fail #2: DOWN
    assert queue_len(aws) == 1

    for _ in range(3):                                                    # DOWN liên tục: im lặng
        force_due(aws, mid)
        assert run_with(iter([result(False, "timeout")]))["alerts"] == 0
    assert queue_len(aws) == 1

    force_due(aws, mid)
    assert run_with(iter([result(True)]))["alerts"] == 1                  # RECOVERED
    assert queue_len(aws) == 2

    msgs = aws["sqs"].receive_message(QueueUrl=aws["queue_url"], MaxNumberOfMessages=10)["Messages"]
    bodies = sorted((json.loads(m["Body"]) for m in msgs), key=lambda b: b["at"])
    assert {b["status"] for b in bodies} == {"DOWN", "UP"}
    down = next(b for b in bodies if b["status"] == "DOWN")
    assert down["previous_status"] == "UP" and down["error"] == "timeout" and down["url"] == "https://example.com/"

    item = aws["ddb"].Table("uptime-test-data").get_item(Key={"pk": f"MON#{mid}", "sk": "STATE"})["Item"]
    assert item["status"] == "UP"
    hist = aws["ddb"].Table("uptime-test-data").query(
        KeyConditionExpression="pk = :p AND begins_with(sk, :h)",
        ExpressionAttributeValues={":p": f"MON#{mid}", ":h": "HIST#"},
    )["Items"]
    assert len(hist) == 7 and all("expires_at" in h for h in hist)


def test_dedup_blocks_duplicate_alert_for_same_transition(aws):
    from logic import decide
    from store import Store

    mid = add_monitor(aws)
    store = Store("uptime-test-data")
    decision = decide({"status": "UP", "since": 100, "consecutive_failures": 1}, False, 1000, 2)
    assert store.claim_alert(mid, decision) is not None
    assert store.claim_alert(mid, decision) is None


def test_sqs_failure_rolls_back_dedup_and_state_so_alert_is_not_lost(aws):
    mid = add_monitor(aws)
    run_with(iter([result(True)]))
    force_due(aws, mid)
    run_with(iter([result(False, "timeout")]))
    force_due(aws, mid)

    broken = mock.Mock()
    broken.send_message.side_effect = RuntimeError("sqs down")
    with mock.patch.object(checker, "_get_sqs", return_value=broken):
        out = run_with(iter([result(False, "timeout")]))
    assert out["errors"] == 1 and out["alerts"] == 0

    # lần chạy sau (SQS đã phục hồi) vẫn phát hiện chuyển UP->DOWN và gửi alert
    force_due(aws, mid)
    assert run_with(iter([result(False, "timeout")]))["alerts"] == 1
    assert queue_len(aws) == 1


def test_due_tolerance_keeps_60s_interval_on_every_minute_tick(aws):
    mid = add_monitor(aws, interval=60)
    run_with(iter([result(True)]))
    aws["ddb"].Table("uptime-test-data").update_item(
        Key={"pk": f"MON#{mid}", "sk": "STATE"},
        UpdateExpression="SET last_check = :t", ExpressionAttributeValues={":t": int(time.time()) - 55},
    )
    assert run_with(iter([result(True)]))["due"] == 1


def test_handler_survives_one_bad_monitor(aws):
    add_monitor(aws, mid="a" * 32)
    add_monitor(aws, mid="b" * 32, url="https://b.example.com/")
    out = run_with(iter([result(True), result(True)]))
    assert out["due"] == 2 and out["errors"] == 0


def sqs_event(body, message_id="m1"):
    return {"Records": [{"messageId": message_id, "body": body}]}


def alert(status="DOWN", prev="UP"):
    return json.dumps({
        "monitor_id": "a" * 32, "url": "https://example.com/", "status": status,
        "previous_status": prev, "status_code": None, "latency_ms": 55 if status == "UP" else None,
        "error": "timeout" if status == "DOWN" else None, "at": 1_800_000_000,
    })


def test_notifier_publishes_to_sns(aws):
    out = notifier.handler(sqs_event(alert("DOWN")), None)
    assert out == {"batchItemFailures": []}
    out = notifier.handler(sqs_event(alert("UP", "DOWN"), "m2"), None)
    assert out == {"batchItemFailures": []}

    delivered = aws["sqs"].receive_message(QueueUrl=aws["sink_url"], MaxNumberOfMessages=10)["Messages"]
    envelopes = [json.loads(m["Body"]) for m in delivered]
    subjects = sorted(e["Subject"] for e in envelopes)
    assert subjects == ["[uptime] DOWN example.com", "[uptime] RECOVERED example.com"]
    assert any("🔴 DOWN: https://example.com/" in e["Message"] and "Reason: timeout" in e["Message"] for e in envelopes)


def test_notifier_reports_batch_item_failure_when_sns_fails(aws):
    broken = mock.Mock()
    broken.publish.side_effect = RuntimeError("sns down")
    with mock.patch.object(notifier, "_get_sns", return_value=broken):
        out = notifier.handler(sqs_event(alert(), "m-fail"), None)
    assert out == {"batchItemFailures": [{"itemIdentifier": "m-fail"}]}


def test_notifier_drops_malformed_payload_without_retry(aws):
    assert notifier.handler(sqs_event("not json"), None) == {"batchItemFailures": []}
    assert notifier.handler(sqs_event(json.dumps({"foo": 1}), "m3"), None) == {"batchItemFailures": []}


def test_notifier_telegram_failure_does_not_fail_message(aws, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:SECRET")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    with mock.patch("urllib.request.urlopen", side_effect=OSError("secret-url-123:SECRET")) as urlopen:
        out = notifier.handler(sqs_event(alert()), None)
    assert out == {"batchItemFailures": []}
    assert urlopen.call_count == 2


def test_notifier_skips_telegram_when_not_configured(aws, monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    with mock.patch("urllib.request.urlopen") as urlopen:
        notifier.handler(sqs_event(alert()), None)
    urlopen.assert_not_called()
