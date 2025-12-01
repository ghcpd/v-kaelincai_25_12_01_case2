"""
FastAPI application exposing a deterministic slugify API.

Endpoints:
- POST /slugify -> body: {name: str, ensure_unique: bool, idempotency_key: Optional[str]}
  -> returns {slug: str, request_id: str}

The service uses JsonKVStore to simulate DB and idempotency; stores outbox events when slugs are created.
"""

from __future__ import annotations

import logging
import uuid
from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from .slugifier import slugify_name
from .store import JsonKVStore

app = FastAPI(title="v2-slug-service")

# Setup simple structured logging
logger = logging.getLogger("v2_slug_service")
logger.setLevel(logging.DEBUG)
handler = logging.StreamHandler()
formatter = logging.Formatter(
    '{"ts":"%(asctime)s","level":"%(levelname)s","msg":"%(message)s","request_id":"%(request_id)s"}'
)
handler.setFormatter(formatter)
logger.addHandler(handler)

# Path to store
STORE_PATH = "./v2_store.json"
store = JsonKVStore(STORE_PATH)


class SlugRequest(BaseModel):
    name: str
    ensure_unique: bool = False
    idempotency_key: Optional[str] = None


class SlugResponse(BaseModel):
    slug: str
    request_id: str


@app.post("/slugify", response_model=SlugResponse)
async def slugify(req: SlugRequest):
    request_id = str(uuid.uuid4())
    log_ctx = {"request_id": request_id}
    base = req.name

    if not base:
        logger.warning("empty_name", extra=log_ctx)
        raise HTTPException(status_code=400, detail="name must be provided")

    # Return deterministic base when ensure_unique=False
    if not req.ensure_unique:
        slug = slugify_name(base, ensure_unique=False)
        logger.info(f"generated_slug_det:{slug}", extra=log_ctx)
        return SlugResponse(slug=slug, request_id=request_id)

    # For uniqueness: attempt idempotent write if idempotency key supplied
    if req.idempotency_key:
        existing = store.get_slug(req.idempotency_key)
        if existing:
            logger.info(f"existing_slug_reuse:{existing}", extra=log_ctx)
            return SlugResponse(slug=existing, request_id=request_id)

    # Generate unique slug
    slug = slugify_name(base, ensure_unique=True)

    # If idempotency key provided, store with idempotent set operation
    if req.idempotency_key:
        final_slug = store.set_slug(req.idempotency_key, slug)
        logger.info(f"store_set_slug:{final_slug}", extra=log_ctx)
    else:
        # No idempotency key: just return slug and add to outbox for asynchronous processing
        store.add_to_outbox({"slug": slug, "name": base})
        logger.info(f"outbox_push:{slug}", extra=log_ctx)
        final_slug = slug

    return SlugResponse(slug=final_slug, request_id=request_id)


@app.get("/outbox")
async def outbox():
    events = store.pop_outbox()
    return {"events": events}
