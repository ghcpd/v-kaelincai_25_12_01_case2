from fastapi import FastAPI, HTTPException, BackgroundTasks
from pydantic import BaseModel
import asyncio
from typing import Optional
from sluggify_service.service import service

app = FastAPI(title="Mock Slug Service v2")


class SlugRequest(BaseModel):
    name: str
    ensure_unique: Optional[bool] = False
    request_id: Optional[str] = None


@app.post("/v2/slug")
async def create_slug(req: SlugRequest):
    # immediate response
    slug, info = service.slugify(req.name, ensure_unique=req.ensure_unique, idempotency_key=None, request_id=req.request_id)
    return {"slug": slug, "name": req.name, "request_id": req.request_id}


@app.post("/v2/slug_delayed")
async def create_slug_delayed(req: SlugRequest):
    # deliberately wait to simulate delay
    await asyncio.sleep(2)  # 2s delay
    slug, info = service.slugify(req.name, ensure_unique=req.ensure_unique, idempotency_key=None, request_id=req.request_id)
    return {"slug": slug, "name": req.name, "request_id": req.request_id}


@app.post("/v2/slug_error")
async def create_slug_error(req: SlugRequest):
    # simulate intermittent error
    import random
    if random.random() < 0.5:
        raise HTTPException(status_code=500, detail="Transient error")
    slug, info = service.slugify(req.name, ensure_unique=req.ensure_unique, idempotency_key=None, request_id=req.request_id)
    return {"slug": slug, "name": req.name, "request_id": req.request_id}
