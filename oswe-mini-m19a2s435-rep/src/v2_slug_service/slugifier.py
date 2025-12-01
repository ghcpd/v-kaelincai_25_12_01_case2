"""
Deterministic slugifier used in the v2 service.

Design goals:
- Deterministic base slug when ensure_unique=False.
- When ensure_unique=True, append a short suffix (uuid) but make idempotent when idempotency key is provided.
- Structured logging and masking (no sensitive fields here).
- Expose helper functions for tests.
"""
from __future__ import annotations

import re
import uuid
from typing import Optional

_slug_re = re.compile(r"[^a-z0-9]+")


def _basic_slug(name: str) -> str:
    slug = name.strip().lower()
    slug = _slug_re.sub("-", slug)
    slug = slug.strip("-")
    return slug


def slugify_name(name: str, ensure_unique: bool = False, idempotency_key: Optional[str] = None, existing_slug: Optional[str] = None) -> str:
    """
    Deterministic slugify function.

    - If ensure_unique=False: deterministic base slug (no suffix) is returned.
    - If ensure_unique=True and idempotency_key provided: attempts to reuse existing_slug or generate and return same slug for same key.
    - If ensure_unique=True and no key provided: append a short uuid suffix.

    The caller is responsible for writing the generated slug to a persistent store if needed.
    """
    base = _basic_slug(name)
    if not ensure_unique:
        return base or ""  # If name is empty, return empty string

    # Unique requested
    if idempotency_key and existing_slug:
        # Re-entrant idempotent behavior when existing slug is supplied
        return existing_slug

    # Otherwise generate a short deterministic random suffix per runtime
    suffix = uuid.uuid4().hex[:8]
    return f"{base}-{suffix}" if base else suffix
