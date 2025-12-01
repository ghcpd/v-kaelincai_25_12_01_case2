import json
import time
import uuid
from fastapi.testclient import TestClient

from v2_slug_service.app import app, store
from v2_slug_service.slugifier import slugify_name


client = TestClient(app)


def test_deterministic_when_not_unique():
    res1 = client.post("/slugify", json={"name": "Hello World", "ensure_unique": False})
    res2 = client.post("/slugify", json={"name": "Hello World", "ensure_unique": False})
    assert res1.status_code == 200
    assert res2.status_code == 200
    assert res1.json()["slug"] == res2.json()["slug"]


def test_batch_consistency():
    with open("data/test_data.json", "r", encoding="utf-8") as f:
        names = json.load(f)

    first_map = {}
    for n in names:
        res = client.post("/slugify", json={"name": n, "ensure_unique": False})
        assert res.status_code == 200
        first_map[n] = res.json()["slug"]

    second_map = {}
    for n in names:
        res = client.post("/slugify", json={"name": n, "ensure_unique": False})
        assert res.status_code == 200
        second_map[n] = res.json()["slug"]

    assert first_map == second_map


def test_idempotency_with_key():
    key = str(uuid.uuid4())
    res1 = client.post("/slugify", json={"name": "Unique Name", "ensure_unique": True, "idempotency_key": key})
    res2 = client.post("/slugify", json={"name": "Unique Name", "ensure_unique": True, "idempotency_key": key})
    assert res1.status_code == 200
    assert res2.status_code == 200
    assert res1.json()["slug"] == res2.json()["slug"]


def test_outbox_push_and_processing():
    # Clear outbox first
    store.pop_outbox()

    res = client.post("/slugify", json={"name": "X Y Z", "ensure_unique": True})
    assert res.status_code == 200

    outbox = client.get("/outbox")
    assert outbox.status_code == 200
    events = outbox.json()["events"]
    assert len(events) >= 1
    assert any(e["slug"].startswith("x-y-z") or "x-y-z" in e["slug"] for e in events)


def test_collision_handling_simulation():
    # Simulate two different names generating same base slug when ensure_unique=False; ensure deterministic base is the same
    res1 = client.post("/slugify", json={"name": "Appointment: 2025-12-01", "ensure_unique": False})
    res2 = client.post("/slugify", json={"name": "appointment: 2025-12-01", "ensure_unique": False})
    assert res1.json()["slug"] == res2.json()["slug"]


def test_client_retry_with_idempotency_key(monkeypatch):
    # This test demonstrates client-side retry on transient failures while idempotency ensures single write
    key = str(uuid.uuid4())
    calls = {"count": 0}

    original_post = client.post

    def flaky_post(url, json=None, **kwargs):
        # Fail first two calls, succeed afterwards
        calls["count"] += 1
        if calls["count"] < 3:
            class FakeResp:
                status_code = 500

                def json(self):
                    return {"detail": "internal"}

            return FakeResp()
        return original_post(url, json=json, **kwargs)

    monkeypatch.setattr(client, "post", flaky_post)

    # Client retry logic (simple): attempt up to 5 times with backoff
    last_resp = None
    for i in range(5):
        resp = client.post("/slugify", json={"name": "Retry Test", "ensure_unique": True, "idempotency_key": key})
        last_resp = resp
        if resp.status_code == 200:
            break
        time.sleep(0.05 * (2 ** i))

    assert last_resp is not None
    assert last_resp.status_code == 200
    # ensure store has only one slug for that key
    assert store.get_slug(key) == last_resp.json()["slug"]


def test_transient_db_failures_retry_and_idempotency():
    key = str(uuid.uuid4())
    # Make store fail twice
    store.inject_failures(2)

    # We do simple client retry loop
    last_resp = None
    for i in range(6):
        try:
            resp = client.post("/slugify", json={"name": "Transient Test", "ensure_unique": True, "idempotency_key": key})
            last_resp = resp
            if resp.status_code == 200:
                break
        except Exception:
            # retry
            pass
        time.sleep(0.05 * (2 ** i))

    assert last_resp is not None
    assert last_resp.status_code == 200
    assert store.get_slug(key) == last_resp.json()["slug"]
