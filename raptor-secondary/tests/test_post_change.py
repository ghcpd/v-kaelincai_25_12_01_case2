import json
import os
import re
from typing import Dict

import pytest

from mocks.slugifier_mock import MockSlugifierClient
from src.appointment_service import AppointmentService
from src.circuit_breaker import CircuitOpenError
from src.slugifier_v2 import SlugStatus

DATA_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "test_data.json")
LOG_PATH = os.path.join(os.path.dirname(__file__), "..", "logs", "log_post.txt")


@pytest.fixture(scope="session")
def test_cases() -> Dict[str, dict]:
    with open(DATA_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    return {case["scenario"]: case for case in data}


@pytest.fixture(scope="session", autouse=True)
def clear_log_file():
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    if os.path.exists(LOG_PATH):
        os.remove(LOG_PATH)
    yield


@pytest.fixture
def service():
    client = MockSlugifierClient()
    return AppointmentService(
        client,
        circuit_breaker=None,
        retry_retries=2,
        retry_base_delay=0.01,
        timeout_ms=200,
        log_path=LOG_PATH,
    )


def _load_logs():
    if not os.path.exists(LOG_PATH):
        return []
    with open(LOG_PATH, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def test_idempotent_base_slug(service, test_cases):
    case = test_cases["idempotent_base_slug"]
    rec1 = service.create_appointment(**{k: case[k] for k in ("name", "ensure_unique", "idempotency_key")})
    rec2 = service.create_appointment(**{k: case[k] for k in ("name", "ensure_unique", "idempotency_key")})
    assert rec1.slug == case["expected_slug"]
    assert rec2.slug == rec1.slug
    logs = _load_logs()
    assert any(log.get("event") == "idempotency_hit" for log in logs)


def test_unique_suffix_pattern(service, test_cases):
    case = test_cases["unique_suffix"]
    rec = service.create_appointment(**{k: case[k] for k in ("name", "ensure_unique", "idempotency_key")})
    assert re.match(case["expected_slug_pattern"], rec.slug)


def test_retry_backoff(service, test_cases):
    case = test_cases["retry_backoff"]
    rec = service.create_appointment(**{k: case[k] for k in ("name", "ensure_unique", "idempotency_key")}, simulate=case.get("simulate"))
    assert rec.slug == case["expected_slug"]
    logs = _load_logs()
    retry_events = [log for log in logs if log.get("event") == "slugify_failed"]
    assert retry_events, "Expected at least one retry event"


def test_timeout_circuit_breaker(service, test_cases):
    case = test_cases["timeout_circuit_breaker"]
    with pytest.raises(TimeoutError):
        service.create_appointment(**{k: case[k] for k in ("name", "ensure_unique", "idempotency_key")}, simulate=case.get("simulate"))
    # Next call should trip circuit
    with pytest.raises(CircuitOpenError):
        service.create_appointment(**{k: case[k] for k in ("name", "ensure_unique", "idempotency_key")}, simulate=case.get("simulate"))


def test_compensation_saga(service, test_cases):
    case = test_cases["compensation_saga"]
    rec = service.create_appointment(**{k: case[k] for k in ("name", "ensure_unique", "idempotency_key")}, simulate=case.get("simulate"))
    assert rec.slug == case["expected_slug"]
    assert rec.state == "FAILED"
    assert rec.slug_status == "RELEASED"
    status = service.slugifier_client.get_slug_status(rec.slug)
    assert status == SlugStatus.RELEASED
