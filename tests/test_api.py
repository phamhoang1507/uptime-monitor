import pytest

VALID = {"url": "https://example.com", "interval_seconds": 60, "timeout_seconds": 10}


def test_health_and_ready(env):
    client, _, _ = env
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").json() == {"status": "ready"}


def test_ready_returns_503_when_table_missing(env):
    import boto3

    client, _, _ = env
    boto3.client("dynamodb").delete_table(TableName="uptime-test-data")
    assert client.get("/ready").status_code == 503


def test_crud_roundtrip(env):
    client, table, _ = env
    assert client.get("/monitors").json() == []

    created = client.post("/monitors", json=VALID)
    assert created.status_code == 201
    monitor = created.json()
    assert monitor["url"] == "https://example.com/"
    assert len(monitor["id"]) == 32

    # đúng schema mà Lambda đọc
    item = table.get_item(Key={"pk": f"MON#{monitor['id']}", "sk": "META"})["Item"]
    assert item["gsi1pk"] == "MONITOR" and item["gsi1sk"] == item["created_at"]
    assert int(item["interval_seconds"]) == 60 and int(item["timeout_seconds"]) == 10

    assert [m["id"] for m in client.get("/monitors").json()] == [monitor["id"]]
    assert client.get(f"/monitors/{monitor['id']}").json()["id"] == monitor["id"]

    assert client.delete(f"/monitors/{monitor['id']}").status_code == 204
    assert client.delete(f"/monitors/{monitor['id']}").status_code == 404
    assert client.get(f"/monitors/{monitor['id']}").status_code == 404
    assert client.get("/monitors").json() == []


def test_list_is_sorted_by_creation_time(env):
    client, _, _ = env
    ids = [client.post("/monitors", json={**VALID, "url": f"https://site{i}.example.com"}).json()["id"] for i in range(3)]
    assert [m["id"] for m in client.get("/monitors").json()] == ids


@pytest.mark.parametrize(
    "payload",
    [
        {"url": "ftp://example.com"},
        {"url": "not a url"},
        {"url": "https://a.com", "interval_seconds": 10},
        {"url": "https://a.com", "interval_seconds": 30, "timeout_seconds": 30},
        {"url": "https://a.com", "timeout_seconds": 31},
        {"url": "https://a.com", "unknown_field": 1},
        {},
    ],
)
def test_validation_errors(env, payload):
    client, _, _ = env
    assert client.post("/monitors", json=payload).status_code == 422


def test_invalid_and_unknown_ids(env):
    client, _, _ = env
    assert client.get("/monitors/not-a-valid-id").status_code == 422
    assert client.get("/monitors/" + "0" * 32).status_code == 404
    assert client.delete("/monitors/" + "0" * 32).status_code == 404


def test_monitor_limit_returns_409(env):
    client, _, _ = env
    client.app.state.repo._max = 2
    assert client.post("/monitors", json=VALID).status_code == 201
    assert client.post("/monitors", json=VALID).status_code == 201
    over = client.post("/monitors", json=VALID)
    assert over.status_code == 409 and "max 2" in over.json()["detail"]
    first = client.get("/monitors").json()[0]["id"]
    client.delete(f"/monitors/{first}")
    assert client.post("/monitors", json=VALID).status_code == 201


def test_delete_also_removes_state(env):
    client, table, _ = env
    monitor = client.post("/monitors", json=VALID).json()
    table.put_item(Item={"pk": f"MON#{monitor['id']}", "sk": "STATE", "status": "UP"})
    client.delete(f"/monitors/{monitor['id']}")
    assert "Item" not in table.get_item(Key={"pk": f"MON#{monitor['id']}", "sk": "STATE"})
    assert "Item" not in table.get_item(Key={"pk": f"MON#{monitor['id']}", "sk": "META"})


def test_cors_header_for_status_page(env):
    client, _, _ = env
    resp = client.get("/status", headers={"Origin": "https://status.example.com"})
    assert resp.headers["access-control-allow-origin"] == "*"
