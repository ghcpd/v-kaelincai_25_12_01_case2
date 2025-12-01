from __future__ import annotations

import hashlib
import json
import os
import time
import uuid
from dataclasses import dataclass
from typing import Any, Dict, Optional

from .circuit_breaker import CircuitBreaker, CircuitOpenError
from .retry import retry_with_backoff


@dataclass
class AppointmentRecord:
    appointment_id: str
    slug: str
    state: str
    slug_status: Optional[str] = None


class AppointmentService:
    def __init__(
        self,
        slugifier_client: Any,
        *,
        circuit_breaker: Optional[CircuitBreaker] = None,
        retry_retries: int = 3,
        retry_base_delay: float = 0.05,
        retry_factor: float = 2.0,
        timeout_ms: int = 500,
        log_path: Optional[str] = None,
    ) -> None:
        self.slugifier_client = slugifier_client
        self.circuit_breaker = circuit_breaker or CircuitBreaker(failure_threshold=1, reset_timeout=0.1)
        self.retry_retries = retry_retries
        self.retry_base_delay = retry_base_delay
        self.retry_factor = retry_factor
        self.timeout_ms = timeout_ms
        self._idempotency_store: Dict[str, AppointmentRecord] = {}
        self.log_path = log_path or os.path.join(os.path.dirname(__file__), "..", "logs", "log_post.txt")
        os.makedirs(os.path.dirname(self.log_path), exist_ok=True)

    def create_appointment(
        self,
        *,
        name: str,
        ensure_unique: bool,
        idempotency_key: str,
        simulate: Optional[Dict[str, Any]] = None,
    ) -> AppointmentRecord:
        # Idempotency
        if idempotency_key in self._idempotency_store:
            rec = self._idempotency_store[idempotency_key]
            self._log(
                {
                    "event": "idempotency_hit",
                    "idempotency_key": idempotency_key,
                    "slug": rec.slug,
                    "state": rec.state,
                }
            )
            return rec

        # Circuit breaker guard
        self.circuit_breaker.guard()

        def do_call():
            return self.slugifier_client.generate_slug(
                name=name, ensure_unique=ensure_unique, idempotency_key=idempotency_key, simulate=simulate, timeout_ms=self.timeout_ms
            )

        def on_retry(exc: Exception, attempt: int) -> None:
            self._log(
                {
                    "event": "slugify_failed",
                    "idempotency_key": idempotency_key,
                    "error": type(exc).__name__,
                    "message": str(exc),
                    "attempt": attempt,
                }
            )

        try:
            result = retry_with_backoff(
                do_call,
                retries=self.retry_retries,
                base_delay=self.retry_base_delay,
                factor=self.retry_factor,
                jitter=0.01,
                on_retry=on_retry,
            )
            self.circuit_breaker.record_success()
        except Exception as exc:  # noqa: BLE001
            self.circuit_breaker.record_failure()
            self._log(
                {
                    "event": "slugify_failed",
                    "idempotency_key": idempotency_key,
                    "error": type(exc).__name__,
                    "message": str(exc),
                }
            )
            raise

        # Create appointment record
        appointment_id = self._appointment_id(idempotency_key)
        state = "PERSISTED"
        slug_status = None

        # Simulate downstream failure triggering compensation
        if simulate and simulate.get("force_downstream_failure"):
            state = "FAILED"
            # compensate: release slug
            self.slugifier_client.release_slug(result.slug)
            slug_status = "RELEASED"
            self._log(
                {
                    "event": "compensated",
                    "slug": result.slug,
                    "idempotency_key": idempotency_key,
                }
            )

        rec = AppointmentRecord(appointment_id=appointment_id, slug=result.slug, state=state, slug_status=slug_status)
        self._idempotency_store[idempotency_key] = rec
        self._log(
            {
                "event": "appointment_created",
                "idempotency_key": idempotency_key,
                "appointment_id": appointment_id,
                "slug": result.slug,
                "ensure_unique": ensure_unique,
                "state": state,
                "request_id": result.request_id,
                "masked_name": self._mask_name(name),
            }
        )
        return rec

    def _mask_name(self, name: str) -> str:
        return f"hash:{hashlib.sha256(name.encode('utf-8')).hexdigest()[:8]}"

    @staticmethod
    def _appointment_id(idempotency_key: str) -> str:
        # deterministic appointment ID derived from idempotency key
        prefix = hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()[:12]
        return f"appt_{prefix}"

    def _log(self, payload: Dict[str, Any]) -> None:
        payload = {**payload, "timestamp": time.time()}
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(payload) + "\n")
