"""
Deterministic slug generation service.

- Deterministic by default (ensure_unique=False): same input -> same slug
- Optionally ensure uniqueness: append a suffix derived from timestamp + random
- Supports idempotency via idempotency_key mapping
- Includes a basic outbox (in-memory) for downstream event publishing
- Simulates request/response metadata for observability

"""
from __future__ import annotations

import hashlib
import time
import re
import uuid
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

_slug_re = re.compile(r"[^a-z0-9]+")


def slugify_basic(name: str) -> str:
    """Deterministic basic slug derivation similar to legacy code.
    - lower-case
    - non-alphanum replaced with '-'
    - trimmed
    """
    slug = name.strip().lower()
    slug = _slug_re.sub("-", slug)
    slug = slug.strip("-")
    return slug


def _derive_unique_suffix(name: str) -> str:
    # Use a deterministic hash to derive suffix length=8. Not random, but extremely
    # low chance of collision across names. If true uniqueness required (even same name),
    # caller may supply a request-specific value or we can append with timestamp.
    return hashlib.sha1(name.encode("utf-8")).hexdigest()[:8]


@dataclass
class SlugInfo:
    name: str
    slug: str
    request_id: Optional[str] = None
    timestamp: float = 0.0


class SlugService:
    """Simple in-memory slug service for demonstration.

    - deterministic slugs by default
    - optional uniqueness
    - idempotency via idempotency_key
    - outbox : in-memory event list
    """

    def __init__(self):
        # idempotency-key -> SlugInfo
        self._idempotency_store: Dict[str, SlugInfo] = {}
        # name -> slug canonical mapping (deterministic mapping)
        self._name_store: Dict[str, str] = {}
        # outbox events
        self.outbox: list[Dict] = []
        # simple metrics
        self.metrics: Dict[str, int] = {
            "requests_total": 0,
            "idempotency_hits": 0,
            "outbox_events": 0,
        }

    def slugify(self, name: str, ensure_unique: bool = False, idempotency_key: Optional[str] = None, request_id: Optional[str] = None) -> Tuple[str, SlugInfo]:
        """Create a slug from a name.

        If idempotency_key is provided, repeated calls will return the same SlugInfo.
        If ensure_unique is True, we append a deterministic suffix based on name and optionally timestamp.
        """
        now = time.time()
        self.metrics["requests_total"] += 1

        if idempotency_key:
            existing = self._idempotency_store.get(idempotency_key)
            if existing:
                self.metrics["idempotency_hits"] += 1
                return existing.slug, existing

        base = slugify_basic(name)
        if ensure_unique:
            # Append a deterministic suffix that combines hash and current time to ensure uniqueness across requests
            # but still reproducible for testing when given a timestamp or request id.
            suffix = _derive_unique_suffix(name)
            # Add a timestamp-based additive for uniqueness, truncated.
            ts = int(now) & 0xFFFFF
            slug = f"{base}-{suffix}{ts:05x}" if base else f"{suffix}{ts:05x}"
        else:
            # deterministic slug
            slug = base if base else ""  # empty -> empty; if empty we allow empty (or generate uuid if needed)

        info = SlugInfo(name=name, slug=slug, request_id=request_id, timestamp=now)

        # persist canonical mapping if not unique
        if not ensure_unique:
            self._name_store[name] = slug

        if idempotency_key:
            self._idempotency_store[idempotency_key] = info

        # append an outbox event for new slugs
        self.outbox.append({
            "event": "slug_created",
            "name": name,
            "slug": slug,
            "timestamp": now,
            "request_id": request_id,
        })

        self.metrics["outbox_events"] = len(self.outbox)
        return slug, info

    def batch_slugify(self, names: list[str], ensure_unique: bool = False) -> Dict[str, str]:
        result: Dict[str, str] = {}
        for name in names:
            # deterministic per-name mapping for ensure_unique=False
            if not ensure_unique and name in self._name_store:
                result[name] = self._name_store[name]
            else:
                slug, _ = self.slugify(name, ensure_unique=ensure_unique)
                result[name] = slug
        return result


# simple function aliases for convenience
service = SlugService()


def slugify(name: str, ensure_unique: bool = False, idempotency_key: Optional[str] = None) -> str:
    slug, _ = service.slugify(name, ensure_unique=ensure_unique, idempotency_key=idempotency_key)
    return slug


# the minimal library exposes deterministic slug functions as the canonical behavior


if __name__ == "__main__":
    print(service.slugify("Hello World", ensure_unique=False))
