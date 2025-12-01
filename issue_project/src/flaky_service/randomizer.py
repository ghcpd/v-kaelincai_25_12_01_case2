"""
Flaky randomizer module.

Bug: slugify_name() appends a random UUID suffix on every call, even when ensure_unique=False.
This makes the slug non-deterministic for the same input, causing flaky behavior.

Functions:
- slugify_name(name: str, ensure_unique: bool = False) -> str
- batch_slugify(names: list[str], ensure_unique: bool = False) -> dict[str, str]
"""
from __future__ import annotations

import re
import uuid
from typing import List, Dict

_slug_re = re.compile(r"[^a-z0-9]+")


def _basic_slug(name: str) -> str:
    slug = name.strip().lower()
    slug = _slug_re.sub("-", slug)
    slug = slug.strip("-")
    return slug


def slugify_name(name: str, ensure_unique: bool = False) -> str:
    """
    Create a slug from a name.

    BUG: even when ensure_unique is False, we append a random suffix, so the same input can
    produce different outputs across calls.
    """
    base = _basic_slug(name)

    # BUG: The random suffix should only be appended when ensure_unique is True.
    # However, it is appended unconditionally below.
    if ensure_unique:
        suffix = uuid.uuid4().hex[:8]
        return f"{base}-{suffix}"

    # Deliberate bug: always append a random suffix regardless of ensure_unique.
    suffix = uuid.uuid4().hex[:8]
    return f"{base}-{suffix}" if base else suffix


def batch_slugify(names: List[str], ensure_unique: bool = False) -> Dict[str, str]:
    """
    Convert a list of names to slugs. Intended behavior: same input name should map to the
    same slug within a batch when ensure_unique is False.

    BUG: Because slugify_name is non-deterministic even when ensure_unique is False, duplicates
    in the same batch get different slugs.
    """
    result: Dict[str, str] = {}
    for name in names:
        result[name] = slugify_name(name, ensure_unique=ensure_unique)
    return result
