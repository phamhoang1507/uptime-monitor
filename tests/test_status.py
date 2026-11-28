import time

from app.status_service import StatusCache


def seed_state(table, monitor_id, status, results):
    """results: danh sách (ok, ms) từ cũ đến mới."""
    now = int(time.time())
    table.put_item(Item={
        "pk": f"MON#{monitor_id}", "sk": "STATE", "status": status, "since": now - 600,
        "last_check": now, "consecutive_failures": 0 if status == "UP" else 3,
        **({"last_latency_ms": results[-1][1], "last_status_code": 200} if status == "UP" else {"last_error": "timeout"}),
    })
    for i, (ok, ms) in enumerate(results):
        item = {"pk": f"MON#{monitor_id}", "sk": f"HIST#{i:013d}", "ok": 1 if ok else 0, "expires_at": now + 3600}
        if ms is not None:
            item["ms"] = ms
        table.put_item(Item=item)


def test_status_empty(env):
    client, _, _ = env
    body = client.get("/status").json()
    assert body["overall"] == "unknown" and body["monitors"] == []


def test_status_reports_uptime_series_and_overall(env):
    client, table, _ = env
    up = client.post("/monitors", json={"url": "https://up.example.com"}).json()
    down = client.post("/monitors", json={"url": "https://down.example.com"}).json()
    client.post("/monitors", json={"url": "https://new.example.com"})  # chưa có state

    seed_state(table, up["id"], "UP", [(True, 100), (True, 120), (False, None), (True, 80)])
    seed_state(table, down["id"], "DOWN", [(True, 90), (False, None), (False, None), (False, None)])

    body = client.get("/status").json()
    assert body["overall"] == "incident"
    by_url = {m["url"]: m for m in body["monitors"]}

    u = by_url["https://up.example.com/"]
    assert u["status"] == "UP" and u["uptime_pct"] == 75.0
    assert u["latency_series"] == [100, 120, None, 80]  # cũ -> mới, lỗi là None
    assert u["last_latency_ms"] == 80 and u["last_status_code"] == 200 and u["last_error"] is None

    d = by_url["https://down.example.com/"]
    assert d["status"] == "DOWN" and d["uptime_pct"] == 25.0 and d["last_error"] == "timeout"
    assert d["last_latency_ms"] is None

    n = by_url["https://new.example.com/"]
    assert n["status"] == "UNKNOWN" and n["uptime_pct"] is None and n["latency_series"] == []


def test_status_operational_when_all_up(env):
    client, table, _ = env
    m = client.post("/monitors", json={"url": "https://up.example.com"}).json()
    seed_state(table, m["id"], "UP", [(True, 50)])
    assert client.get("/status").json()["overall"] == "operational"


def test_status_is_cached_within_ttl_and_refreshes_after(env):
    client, table, _ = env
    m = client.post("/monitors", json={"url": "https://up.example.com"}).json()
    seed_state(table, m["id"], "UP", [(True, 50)])
    first = client.get("/status").json()

    seed_state(table, m["id"], "DOWN", [(True, 50), (False, None)])
    cached = client.get("/status").json()
    assert cached["generated_at"] == first["generated_at"] and cached["overall"] == "operational"

    client.app.state.status_cache = StatusCache(0)
    assert client.get("/status").json()["overall"] == "incident"


def test_status_limits_history_to_100_points(env):
    client, table, _ = env
    m = client.post("/monitors", json={"url": "https://up.example.com"}).json()
    seed_state(table, m["id"], "UP", [(True, 10)] * 120)
    body = client.get("/status").json()
    assert body["monitors"][0]["uptime_pct"] == 100.0
    assert len(body["monitors"][0]["latency_series"]) == 30
