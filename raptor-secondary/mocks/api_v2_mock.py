from __future__ import annotations

import time
from typing import Dict


def mock_generate_slug(payload: Dict, mode: str = "immediate") -> Dict:
    """Mock /api/v2/slugify endpoint.

    Modes:
    - immediate: returns success immediately
    - pending: returns 202 with retry-after
    - delayed: sleeps then returns success
    """
    name = payload.get("name", "")
    ensure_unique = payload.get("ensure_unique", False)
    idempotency_key = payload.get("idempotency_key")

    if mode == "pending":
        return {
            "status": 202,
            "retry_after_ms": 100,
            "request_id": f"mock-{idempotency_key}",
        }
    if mode == "delayed":
        time.sleep(0.1)
    # immediate
    slug = name.lower().replace(" ", "-")
    if ensure_unique:
        slug += "-mock"
    return {
        "status": 200,
        "slug": slug,
        "ensure_unique": ensure_unique,
        "request_id": f"mock-{idempotency_key}",
    }
