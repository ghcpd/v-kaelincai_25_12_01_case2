"""
Deterministic slug generation service.

- Deterministic behavior when ensure_unique=False
- When ensure_unique=True, attempt to reserve a unique slug in the provided `store`.
- Uses normalized slug base and a suffix counter to ensure uniqueness.
"""
from __future__ import annotations

import re
from typing import Dict, Optional

_slug_re = re.compile(r"[^a-z0-9]+")


def _basic_slug(name: str) -> str:
    slug = name.strip().lower()
    slug = _slug_re.sub("-", slug)
    slug = slug.strip("-")
    return slug


class SlugStore:
    """Simple in-memory slug reservation store for tests.

    In a real deployment this would be a database table with uniqueness constraint.
    """

    def __init__(self):
        self._reserved: Dict[str, str] = {}

    def reserve(self, slug: str, name: str) -> str:
        """Reserve a slug for name, returning the final reserved slug.
        If slug exists, append a counter suffix.
        """
        candidate = slug
        counter = 1
        while candidate in self._reserved and self._reserved[candidate] != name:
            candidate = f"{slug}-{counter}"
            counter += 1
        self._reserved[candidate] = name
        return candidate


def slugify_name(name: str, ensure_unique: bool = False, store: Optional[SlugStore] = None) -> str:
    """Deterministic slugify. If ensure_unique is True, requires a store to reserve slugs.

    Behavior:
    - If ensure_unique=False: return deterministic base slug, empty base -> 'unnamed'
    - If ensure_unique=True and store provided: reserve via store using counter suffix if needed.
    - No random UUIDs are used.
    """
    if name is None:
        raise TypeError("name must be a string")

    base = _basic_slug(name) or "unnamed"

    if not ensure_unique:
        return base

    if store is None:
        raise ValueError("store is required to ensure uniqueness")

    return store.reserve(base, name)


def batch_slugify(names: list[str], ensure_unique: bool = False, store: Optional[SlugStore] = None) -> Dict[str, str]:
    """Batch slugify that is stable when ensure_unique=False; when ensure_unique=True, ensures reservations via store."""
    result: Dict[str, str] = {}
    for name in names:
        result[name] = slugify_name(name, ensure_unique=ensure_unique, store=store)
    return result
