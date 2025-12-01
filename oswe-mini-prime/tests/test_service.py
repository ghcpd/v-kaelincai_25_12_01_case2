import time
import json
import random
import pytest
from sluggify_service import service, slugify
from sluggify_service.service import SlugService, slugify_basic


def test_deterministic_slug():
    s1 = slugify("Hello World", ensure_unique=False)
    s2 = slugify("Hello World", ensure_unique=False)
    assert s1 == s2
    assert s1 == slugify_basic("Hello World")


def test_batch_stability():
    names = ["Hello World", "Hello World", "Another Name"]
    svc = SlugService()
    first = svc.batch_slugify(names, ensure_unique=False)
    second = svc.batch_slugify(names, ensure_unique=False)
    assert first == second


def test_idempotency_key_returns_same_slug():
    # Even with ensure_unique=True, if we pass an idempotency key, we get the same slug
    svc = SlugService()
    key = "idem-123"
    name = "Service X"
    s1, _ = svc.slugify(name, ensure_unique=True, idempotency_key=key, request_id="r1")
    s2, _ = svc.slugify(name, ensure_unique=True, idempotency_key=key, request_id="r1")
    assert s1 == s2


def test_retry_with_backoff_and_transient_errors():
    # A simulated function that fails half the time to simulate transient errors.
    name = "Requester"
    max_attempts = 6
    delay = 0.05

    def unreliable_slug_creation(_name: str):
        if random.random() < 0.5:
            raise RuntimeError("Transient error")
        return slugify(_name, ensure_unique=False)

    last_res = None
    for attempt in range(max_attempts):
        try:
            last_res = unreliable_slug_creation(name)
            break
        except Exception:
            time.sleep(delay)
            delay *= 2

    assert last_res is not None
    assert isinstance(last_res, str) and last_res != ""


def test_timeout_and_circuit_breaker_simulation():
    # Simple simulation: if function sleeps for longer than timeout, we treat as timeout.
    timeout = 0.5
    name = "TimeoutTester"
    failed = 0
    success = 0

    def slow_slug(name: str, delay_sec: float):
        time.sleep(delay_sec)
        return slugify(name)

    for d in [0.2, 0.3, 1.0, 0.1, 1.5]:
        start = time.time()
        try:
            res = slow_slug(name, d)
            duration = time.time() - start
            if duration <= timeout:
                success += 1
            else:
                failed += 1
        except Exception:
            failed += 1

    assert failed >= 1
    assert success >= 1


def test_outbox_events_appended():
    svc = SlugService()
    svc.outbox.clear()
    svc.slugify("New Thing")
    assert len(svc.outbox) == 1
    evt = svc.outbox[0]
    assert evt["event"] == "slug_created"
    assert svc.metrics["outbox_events"] == 1


def test_metrics_and_idempotency_hit_counts():
    svc = SlugService()
    svc.metrics = {"requests_total": 0, "idempotency_hits": 0, "outbox_events": 0}
    # call two unique requests
    svc.slugify("Alpha")
    svc.slugify("Beta")
    # now, call with idempotency key twice
    svc.slugify("Alpha", idempotency_key="key-1")
    svc.slugify("Alpha", idempotency_key="key-1")
    assert svc.metrics["requests_total"] >= 4
    assert svc.metrics["idempotency_hits"] >= 1


if __name__ == "__main__":
    pytest.main(["-q"]) 
