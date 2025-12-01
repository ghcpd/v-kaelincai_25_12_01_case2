"""
Resilience Patterns Module

Implements retry, circuit breaker, and timeout patterns
for production-grade reliability.
"""
from __future__ import annotations

import asyncio
import logging
from typing import TypeVar, Callable, Any, Optional
from datetime import datetime, timedelta
from functools import wraps

from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    before_sleep_log,
    after_log,
)
from pybreaker import CircuitBreaker, CircuitBreakerError
import structlog

logger = structlog.get_logger()

T = TypeVar('T')


class TimeoutError(Exception):
    """Raised when an operation exceeds its timeout"""
    pass


class RetryExhaustedError(Exception):
    """Raised when all retry attempts are exhausted"""
    pass


# Circuit breaker for database operations
db_circuit_breaker = CircuitBreaker(
    fail_max=5,              # Open after 5 failures
    reset_timeout=30,        # Half-open after 30 seconds
    name="database_circuit"
)

# Circuit breaker for external API calls
api_circuit_breaker = CircuitBreaker(
    fail_max=3,
    reset_timeout=60,
    name="api_circuit"
)


def with_retry(
    max_attempts: int = 3,
    min_wait: float = 1.0,
    max_wait: float = 10.0,
    exceptions: tuple = (ConnectionError, TimeoutError)
):
    """
    Decorator for retry with exponential backoff.
    
    Args:
        max_attempts: Maximum number of retry attempts
        min_wait: Minimum wait time between retries (seconds)
        max_wait: Maximum wait time between retries (seconds)
        exceptions: Tuple of exception types to retry on
    
    Example:
        @with_retry(max_attempts=3, min_wait=1, max_wait=10)
        def fetch_data():
            ...
    """
    def decorator(func: Callable) -> Callable:
        @retry(
            stop=stop_after_attempt(max_attempts),
            wait=wait_exponential(multiplier=1, min=min_wait, max=max_wait),
            retry=retry_if_exception_type(exceptions),
            before_sleep=before_sleep_log(logger, logging.INFO),
            after=after_log(logger, logging.INFO)
        )
        @wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except exceptions as e:
                logger.warning(
                    "Retry attempt failed",
                    function=func.__name__,
                    error=str(e)
                )
                raise
        return wrapper
    return decorator


async def with_timeout(
    coro: Callable[..., Any],
    timeout_seconds: float = 5.0,
    *args,
    **kwargs
) -> Any:
    """
    Execute a coroutine with a timeout.
    
    Args:
        coro: Async function to execute
        timeout_seconds: Timeout in seconds
        *args: Positional arguments for coro
        **kwargs: Keyword arguments for coro
    
    Returns:
        Result of the coroutine
    
    Raises:
        TimeoutError: If operation exceeds timeout
    
    Example:
        result = await with_timeout(fetch_data, 5.0, url="http://...")
    """
    try:
        return await asyncio.wait_for(
            coro(*args, **kwargs),
            timeout=timeout_seconds
        )
    except asyncio.TimeoutError as e:
        logger.error(
            "Operation timed out",
            function=coro.__name__,
            timeout_seconds=timeout_seconds
        )
        raise TimeoutError(f"Operation exceeded {timeout_seconds}s timeout") from e


def with_circuit_breaker(breaker: CircuitBreaker):
    """
    Decorator for circuit breaker pattern.
    
    Args:
        breaker: CircuitBreaker instance
    
    Example:
        @with_circuit_breaker(db_circuit_breaker)
        def query_database():
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return breaker.call(func, *args, **kwargs)
            except CircuitBreakerError as e:
                logger.error(
                    "Circuit breaker open",
                    circuit=breaker.name,
                    state=breaker.current_state,
                    fail_counter=breaker.fail_counter
                )
                raise
        return wrapper
    return decorator


class IdempotencyStore:
    """
    In-memory idempotency store with TTL.
    
    In production, use Redis with TTL for distributed systems.
    """
    def __init__(self, ttl_seconds: int = 86400):
        self._store: dict[str, tuple[Any, datetime]] = {}
        self._ttl = timedelta(seconds=ttl_seconds)
    
    def get(self, key: str) -> Optional[Any]:
        """Get cached result if exists and not expired"""
        if key in self._store:
            value, timestamp = self._store[key]
            if datetime.utcnow() - timestamp < self._ttl:
                logger.debug("Idempotency cache hit", key=key[:16])
                return value
            else:
                # Expired, remove
                del self._store[key]
                logger.debug("Idempotency cache expired", key=key[:16])
        return None
    
    def set(self, key: str, value: Any) -> None:
        """Cache result with timestamp"""
        self._store[key] = (value, datetime.utcnow())
        logger.debug("Idempotency cache set", key=key[:16])
    
    def clear(self) -> None:
        """Clear all cached results (for testing)"""
        self._store.clear()


# Global idempotency store instance
idempotency_store = IdempotencyStore()


def idempotent(key_func: Callable[..., str]):
    """
    Decorator for idempotent operations.
    
    Args:
        key_func: Function to generate idempotency key from args/kwargs
    
    Example:
        @idempotent(lambda req: req.request_id)
        def process_request(req):
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            # Generate idempotency key
            key = key_func(*args, **kwargs)
            
            # Check cache
            cached = idempotency_store.get(key)
            if cached is not None:
                logger.info(
                    "Idempotency key hit, returning cached result",
                    function=func.__name__,
                    key=key[:16]
                )
                return cached
            
            # Execute function
            result = func(*args, **kwargs)
            
            # Cache result
            idempotency_store.set(key, result)
            
            return result
        return wrapper
    return decorator


class CompensationContext:
    """
    Context manager for Saga pattern compensation.
    
    Usage:
        with CompensationContext() as saga:
            saga.add_compensation(lambda: delete_user(user_id))
            create_user(user_id)
            
            saga.add_compensation(lambda: delete_account(account_id))
            create_account(account_id)
            
            # If exception raised, compensations execute in reverse order
    """
    def __init__(self):
        self._compensations: list[Callable] = []
        self._executed = False
    
    def add_compensation(self, compensation: Callable) -> None:
        """Add a compensation action (rollback)"""
        self._compensations.append(compensation)
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            # Exception occurred, execute compensations
            logger.warning(
                "Saga compensation triggered",
                exception=str(exc_val),
                compensations=len(self._compensations)
            )
            
            for idx, compensate in enumerate(reversed(self._compensations)):
                try:
                    compensate()
                    logger.info(f"Compensation {idx+1}/{len(self._compensations)} executed")
                except Exception as e:
                    logger.error(
                        "Compensation failed",
                        index=idx,
                        error=str(e)
                    )
            
            self._executed = True
        
        return False  # Re-raise exception


# Metrics tracking (simplified, use Prometheus in production)
class Metrics:
    """Simple metrics collector"""
    def __init__(self):
        self.counters: dict[str, int] = {}
        self.histograms: dict[str, list[float]] = {}
    
    def increment(self, name: str, value: int = 1) -> None:
        """Increment a counter"""
        self.counters[name] = self.counters.get(name, 0) + value
    
    def observe(self, name: str, value: float) -> None:
        """Record a histogram value"""
        if name not in self.histograms:
            self.histograms[name] = []
        self.histograms[name].append(value)
    
    def get_counter(self, name: str) -> int:
        """Get counter value"""
        return self.counters.get(name, 0)
    
    def get_histogram_stats(self, name: str) -> dict:
        """Get histogram statistics"""
        if name not in self.histograms or not self.histograms[name]:
            return {}
        
        values = sorted(self.histograms[name])
        count = len(values)
        return {
            "count": count,
            "min": values[0],
            "max": values[-1],
            "p50": values[int(count * 0.5)],
            "p95": values[int(count * 0.95)],
            "p99": values[int(count * 0.99)]
        }
    
    def reset(self) -> None:
        """Reset all metrics"""
        self.counters.clear()
        self.histograms.clear()


# Global metrics instance
metrics = Metrics()


__all__ = [
    'with_retry',
    'with_timeout',
    'with_circuit_breaker',
    'idempotent',
    'db_circuit_breaker',
    'api_circuit_breaker',
    'IdempotencyStore',
    'idempotency_store',
    'CompensationContext',
    'Metrics',
    'metrics',
    'TimeoutError',
    'RetryExhaustedError',
]
