"""
Slugifier v2: deterministic slug generation with optional uniqueness and idempotency.
"""
from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass
from enum import Enum
from typing import Dict, Optional

_slug_re = re.compile(r"[^a-z0-9]+")


def basic_slug(name: str) -> str:
    slug = name.strip().lower()
    slug = _slug_re.sub("-", slug)
    slug = slug.strip("-")
    return slug


class SlugStatus(str, Enum):
    ASSIGNED = "ASSIGNED"
    RELEASED = "RELEASED"


@dataclass
class SlugRecord:
    slug: str
    base_slug: str
    ensure_unique: bool
    idempotency_key: Optional[str]
    status: SlugStatus = SlugStatus.ASSIGNED


@dataclass
class SlugResult:
    slug: str
    collision: bool
    request_id: str
    version: int = 1


class Slugifier:
    def __init__(self) -> None:
        # idempotency_key -> slug
        self._idempotency_store: Dict[str, SlugRecord] = {}
        # slug -> SlugRecord
        self._slug_store: Dict[str, SlugRecord] = {}

    def generate_slug(
        self,
        name: str,
        ensure_unique: bool = False,
        idempotency_key: Optional[str] = None,
    ) -> SlugResult:
        # Idempotency: return prior result if same key
        if idempotency_key and idempotency_key in self._idempotency_store:
            rec = self._idempotency_store[idempotency_key]
            return SlugResult(slug=rec.slug, collision=False, request_id=self._request_id())

        base = basic_slug(name)
        if not base:
            base = self._random_suffix()

        if ensure_unique:
            suffix = self._deterministic_suffix(base, idempotency_key)
            slug = f"{base}-{suffix}"
        else:
            slug = base

        collision = slug in self._slug_store and self._slug_store[slug].status == SlugStatus.ASSIGNED
        rec = SlugRecord(slug=slug, base_slug=base, ensure_unique=ensure_unique, idempotency_key=idempotency_key)
        self._slug_store[slug] = rec
        if idempotency_key:
            self._idempotency_store[idempotency_key] = rec

        return SlugResult(slug=slug, collision=collision, request_id=self._request_id())

    def release_slug(self, slug: str) -> None:
        rec = self._slug_store.get(slug)
        if rec:
            rec.status = SlugStatus.RELEASED
            # Also update idempotency store if present
            if rec.idempotency_key and rec.idempotency_key in self._idempotency_store:
                self._idempotency_store[rec.idempotency_key] = rec

    def get_slug_status(self, slug: str) -> Optional[SlugStatus]:
        rec = self._slug_store.get(slug)
        return rec.status if rec else None

    @staticmethod
    def _deterministic_suffix(base: str, idempotency_key: Optional[str]) -> str:
        # Derive an 8-char hex suffix deterministically
        seed = f"{base}:{idempotency_key or ''}"
        return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:8]

    @staticmethod
    def _random_suffix() -> str:
        return uuid.uuid4().hex[:8]

    @staticmethod
    def _request_id() -> str:
        return f"slug-{uuid.uuid4().hex[:12]}"
