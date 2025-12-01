import asyncio
import json
import pathlib
from httpx import AsyncClient, ASGITransport
import pytest

from src.appointment_service.app import app, DB, OUTBOX, IDEMPOTENCY
from src.appointment_service.external_service import calendar_client, reset_client
from src.appointment_service.external_service import TransientCalendarError, CalendarTimeout


@pytest.fixture(autouse=True)
def clear_state():
    DB.clear()
    OUTBOX.clear()
    IDEMPOTENCY.clear()
    reset_client()
    yield
    DB.clear()
    OUTBOX.clear()
    IDEMPOTENCY.clear()


@pytest.mark.asyncio
async def test_create_success():
    async with AsyncClient(transport=ASGITransport(app), base_url="http://test") as ac:
        payload = {
            "user_id": "user_1",
            "start": "2025-12-15T09:00:00Z",
            "end": "2025-12-15T10:00:00Z",
            "title": "Dentist",
            "idempotency_key": "case_success",
        }
        r = await ac.post("/appointments", json=payload)
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "calendar_confirmed"
        assert data.get("calendar_id")
        assert len(DB) == 1
        assert len(OUTBOX) == 0


@pytest.mark.asyncio
async def test_idempotent_create_same_key_returns_same_resource():
    async with AsyncClient(transport=ASGITransport(app), base_url="http://test") as ac:
        payload = {
            "user_id": "user_1",
            "start": "2025-12-16T09:00:00Z",
            "end": "2025-12-16T10:00:00Z",
            "title": "Therapy",
            "idempotency_key": "case_idempotent_repeat",
        }
        r1 = await ac.post("/appointments", json=payload)
        r2 = await ac.post("/appointments", json=payload)
        assert r1.status_code == 200
        assert r2.status_code == 200
        assert r1.json()["id"] == r2.json()["id"]
        assert len(DB) == 1


@pytest.mark.asyncio
async def test_retry_backoff_on_transient_calendar_failure():
    # simulate transient failure on first call
    calendar_client.fail_first_n = 1
    async with AsyncClient(transport=ASGITransport(app), base_url="http://test") as ac:
        payload = {
            "user_id": "user_2",
            "start": "2025-12-17T11:00:00Z",
            "end": "2025-12-17T12:00:00Z",
            "title": "Checkup",
            "idempotency_key": "case_calendar_failure_then_recovery",
        }
        r = await ac.post("/appointments", json=payload)
        assert r.status_code == 200
        data = r.json()
        # Should have succeeded eventually
        assert data["status"] == "calendar_confirmed"
        assert len(DB) == 1
        assert len(OUTBOX) == 0


@pytest.mark.asyncio
async def test_timeout_and_circuit_behaviour():
    # Simulate timeouts: first 3 calls will time out
    calendar_client.timeout_first_n = 3
    async with AsyncClient(transport=ASGITransport(app), base_url="http://test") as ac:
        payload = {
            "user_id": "user_3",
            "start": "2025-12-18T13:00:00Z",
            "end": "2025-12-18T14:00:00Z",
            "title": "Interview",
            "idempotency_key": "case_timeout_and_circuit_breaker",
        }
        r = await ac.post("/appointments", json=payload)
        assert r.status_code == 200
        data = r.json()
        # Because of repeated timeout and retry attempts, should be marked for retry/failed
        assert data["status"] == "calendar_failed"
        assert len(OUTBOX) == 1


@pytest.mark.asyncio
async def test_saga_compensation_rolls_back_after_permanent_failure():
    # Simulate permanent failure
    calendar_client.fail_permanent = True
    async with AsyncClient(transport=ASGITransport(app), base_url="http://test") as ac:
        payload = {
            "user_id": "user_4",
            "start": "2025-12-19T15:00:00Z",
            "end": "2025-12-19T16:00:00Z",
            "title": "Meeting",
            "idempotency_key": "case_compensation_on_partial_failure",
        }
        r = await ac.post("/appointments", json=payload)
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "calendar_failed"
        # Run compensation
        comp = await ac.post("/outbox/compensate")
        assert comp.status_code == 200
        comp_json = comp.json()
        assert comp_json["compensated"] >= 1
        assert len(DB) == 0
        assert len(OUTBOX) == 0
