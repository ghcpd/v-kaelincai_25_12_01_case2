"""
Appointment service prototype - FastAPI application with idempotency, outbox pattern, and compensation Sagas.

Endpoints:
- POST /appointments : create appointment (idempotent with idempotency_key)
- GET /appointments/{id} : get appointment

Note: This is a prototype for integration testing; DB and message broker are in-memory.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from typing import Dict, Optional

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from src.slug_service.slugify import SlugStore, slugify_name


logger = logging.getLogger("appointment_service")
logger.setLevel(logging.INFO)
handler = logging.StreamHandler()
handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(request_id)s] %(message)s"))
logger.addHandler(handler)

app = FastAPI()

# In-memory database and outbox
DB: Dict[str, Dict] = {}
OUTBOX: list[Dict] = []
IDEMPOTENCY: Dict[str, str] = {}  # idempotency_key -> appointment_id
SLUG_STORE = SlugStore()


from pydantic import field_validator, model_validator
from datetime import datetime


class AppointmentCreate(BaseModel):
    user_id: str
    start: datetime
    end: datetime
    title: str
    idempotency_key: Optional[str] = None

    @field_validator('title')
    def title_length(cls, v):
        if not (3 <= len(v) <= 255):
            raise ValueError('title length must be between 3 and 255')
        return v

    @model_validator(mode='after')
    def start_before_end(cls, model):
        if model.start >= model.end:
            raise ValueError('start must be before end')
        return model


class Appointment(BaseModel):
    id: str
    slug: str
    user_id: str
    start: datetime
    end: datetime
    title: str
    status: str = Field(default="created")


async def call_calendar_service_with_retry(payload: Dict, max_retries: int = 3, backoff_base: float = 0.1):
    """Mockable calendar call with retries and backoff.

    In real systems use a robust retry lib with jitter.
    """
    attempt = 0
    while True:
        attempt += 1
        try:
            # Substitute: call out to a calendar API. Use a mock in tests.
            from src.appointment_service import external_service

            result = await external_service.create_calendar_event(payload)
            return result
        except external_service.TransientCalendarError as ex:
            if attempt >= max_retries:
                raise
            await asyncio.sleep(backoff_base * (2 ** (attempt - 1)))
        except external_service.CalendarTimeout as ex:
            # Timeouts considered transient
            if attempt >= max_retries:
                raise
            await asyncio.sleep(backoff_base * (2 ** (attempt - 1)))


@app.middleware("http")
async def add_request_id_header(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    # Make request ID available to logging
    logging.LoggerAdapter(logger, {"request_id": request_id})
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


@app.post("/appointments")
async def create_appointment(payload: AppointmentCreate):
    # Idempotency: if idempotency key is present, return existing resource
    key = payload.idempotency_key
    if key and key in IDEMPOTENCY:
        existing_id = IDEMPOTENCY[key]
        return DB[existing_id]

    # Create appointment and reserve slug
    slug = slugify_name(payload.title, ensure_unique=True, store=SLUG_STORE)
    appointment_id = str(uuid.uuid4())
    appt = Appointment(
        id=appointment_id,
        slug=slug,
        user_id=payload.user_id,
        start=payload.start,
        end=payload.end,
        title=payload.title,
    ).dict()

    # Persist locally (write-side of an outbox pattern)
    DB[appointment_id] = appt

    # Write to outbox for async dispatch. If external calls fail synchronously we will compensate.
    OUTBOX.append({"type": "calendar.create", "appointment_id": appointment_id, "payload": appt})

    # attempt to deliver to calendar synchronously with retry
    try:
        await call_calendar_service_with_retry(appt)
    except Exception as ex:
        # Synchronous failure: mark for compensation, leave outbox for async retry and mark "failed"
        appt["status"] = "calendar_failed"
        DB[appointment_id] = appt
        logger.warning("Calendar delivery failed; appointment marked for retry/compensation", exc_info=ex)
        # If it's critical we may start a Saga compensation.
        return appt

    # If success, mark status and record idempotency
    appt["status"] = "calendar_confirmed"
    DB[appointment_id] = appt

    # Remove successful item from outbox
    for item in list(OUTBOX):
        if item.get("appointment_id") == appointment_id:
            try:
                OUTBOX.remove(item)
            except ValueError:
                pass

    if key:
        IDEMPOTENCY[key] = appointment_id

    return appt


@app.get("/appointments/{appointment_id}")
def get_appointment(appointment_id: str):
    if appointment_id not in DB:
        raise HTTPException(status_code=404, detail="Not found")
    return DB[appointment_id]


@app.get("/outbox")
def get_outbox():
    return OUTBOX


@app.post("/outbox/dispatch")
async def dispatch_outbox_once():
    # Attempt to dispatch items in outbox (idempotent behavior required by external service)
    remaining = []
    for item in list(OUTBOX):
        try:
            await call_calendar_service_with_retry(item.get("payload", {}))
            OUTBOX.remove(item)
        except Exception:
            # leave for later retry
            remaining.append(item)
    return {"dispatched": len(OUTBOX) == 0, "remaining": len(remaining)}


@app.post("/outbox/compensate")
async def compensate_outbox():
    # Simple Saga compensation: for items persisted but not delivered after N attempts,
    # remove local DB entry or mark compensated. This is a minimal example.
    compensated = 0
    for item in list(OUTBOX):
        appointment_id = item.get("appointment_id")
        # If this item has failed many times (simulate via status), compensate.
        appt = DB.get(appointment_id)
        if appt and appt.get("status") == "calendar_failed":
            # Compensate by removing the DB entry and clearing the outbox entry
            DB.pop(appointment_id, None)
            try:
                OUTBOX.remove(item)
            except ValueError:
                pass
            compensated += 1
    return {"compensated": compensated}
