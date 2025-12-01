from __future__ import annotations

import time
from typing import Any, Dict, Optional

from src.slugifier_v2 import Slugifier


class MockSlugifierClient:
    def __init__(self) -> None:
        self.slugifier = Slugifier()
        self._failure_budget: Dict[str, int] = {}

    def generate_slug(
        self,
        *,
        name: str,
        ensure_unique: bool = False,
        idempotency_key: Optional[str] = None,
        simulate: Optional[Dict[str, Any]] = None,
        timeout_ms: Optional[int] = None,
    ):
        simulate = simulate or {}
        # Handle artificial delay
        delay_ms = simulate.get("delay_ms")
        if delay_ms:
            if timeout_ms and delay_ms > timeout_ms:
                time.sleep(delay_ms / 1000.0)
                raise TimeoutError("slugifier timeout")
            time.sleep(delay_ms / 1000.0)

        # Handle artificial failures
        fb = simulate.get("failures_before_success")
        key = idempotency_key or name
        if fb is not None:
            remaining = self._failure_budget.get(key, fb)
            if remaining > 0:
                self._failure_budget[key] = remaining - 1
                raise RuntimeError("simulated failure")

        # Delegate to real slugifier
        return self.slugifier.generate_slug(name=name, ensure_unique=ensure_unique, idempotency_key=idempotency_key)

    def release_slug(self, slug: str) -> None:
        self.slugifier.release_slug(slug)

    def get_slug_status(self, slug: str):
        return self.slugifier.get_slug_status(slug)
