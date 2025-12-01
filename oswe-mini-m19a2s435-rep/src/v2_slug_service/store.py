"""
A small store abstraction to simulate persistent DB and outbox.

- Provides a simple JSON-backed key-value store to simulate a DB and to aid in tests.
- Provides atomic operations for idempotent writes and an Outbox pattern.
"""
from __future__ import annotations

import json
import os
import threading
from typing import Dict, Optional


class JsonKVStore:
    def __init__(self, path: str):
        self._path = path
        self._lock = threading.RLock()
        # Failure injection for tests (transient failures)
        self._fail_next_n = 0
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"slugs": {}, "outbox": []}, f)

    def inject_failures(self, n: int):
        with self._lock:
            self._fail_next_n = n

    def _maybe_fail(self):
        if self._fail_next_n > 0:
            self._fail_next_n -= 1
            raise RuntimeError("Simulated DB failure")

    def _read(self) -> Dict:
        with open(self._path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _write(self, data: Dict) -> None:
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def get_slug(self, idempotency_key: str) -> Optional[str]:
        with self._lock:
            data = self._read()
            return data.get("slugs", {}).get(idempotency_key)

    def set_slug(self, idempotency_key: str, slug: str) -> str:
        """Set slug if not exist. Return slug (existing/new).

        This enforces idempotency at the store level.
        """
        with self._lock:
            self._maybe_fail()
            data = self._read()
            slugs = data.setdefault("slugs", {})
            if idempotency_key in slugs:
                return slugs[idempotency_key]
            slugs[idempotency_key] = slug
            data["slugs"] = slugs
            self._write(data)
            return slug

    def add_to_outbox(self, event: Dict) -> None:
        with self._lock:
            self._maybe_fail()
            data = self._read()
            outbox = data.setdefault("outbox", [])
            outbox.append(event)
            data["outbox"] = outbox
            self._write(data)

    def pop_outbox(self):
        with self._lock:
            data = self._read()
            outbox = data.get("outbox", [])
            data["outbox"] = []
            self._write(data)
            return outbox

    def snapshot(self) -> Dict:
        with self._lock:
            return self._read()
