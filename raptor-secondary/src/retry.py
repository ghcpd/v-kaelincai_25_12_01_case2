from __future__ import annotations

import random
import time
from typing import Callable, TypeVar

T = TypeVar("T")


def retry_with_backoff(
    func: Callable[[], T],
    retries: int = 5,
    base_delay: float = 0.2,
    factor: float = 2.0,
    jitter: float = 0.1,
    on_retry: Callable[[Exception, int], None] | None = None,
) -> T:
    attempt = 0
    while True:
        try:
            return func()
        except Exception as exc:  # noqa: BLE001
            attempt += 1
            if attempt > retries:
                raise
            if on_retry:
                on_retry(exc, attempt)
            delay = base_delay * (factor ** (attempt - 1))
            delay = delay + random.uniform(-jitter, jitter) if jitter else delay
            time.sleep(max(delay, 0))
