"""
Slugification Service v2

A production-grade greenfield replacement for the legacy slugification service.

Features:
- Deterministic slug generation (fixes v1 non-determinism bug)
- Unicode normalization (NFKD)
- Resilience patterns (retry, circuit breaker, timeout, idempotency, compensation)
- Structured logging and metrics
- REST API with FastAPI

Version: 2.0.0
Date: December 1, 2025
"""

__version__ = "2.0.0"
__author__ = "Architecture and Delivery Team"

from .slugify_v2 import (
    slugify_name,
    batch_slugify,
    validate_name,
    normalize_unicode,
    generate_idempotency_key,
    get_slug_metadata,
    SlugValidationError,
    SlugGenerationError,
)

from .resilience import (
    with_retry,
    with_timeout,
    with_circuit_breaker,
    idempotent,
    db_circuit_breaker,
    api_circuit_breaker,
    IdempotencyStore,
    idempotency_store,
    CompensationContext,
    Metrics,
    metrics,
    TimeoutError,
    RetryExhaustedError,
)

__all__ = [
    # Core slugification
    'slugify_name',
    'batch_slugify',
    'validate_name',
    'normalize_unicode',
    'generate_idempotency_key',
    'get_slug_metadata',
    
    # Exceptions
    'SlugValidationError',
    'SlugGenerationError',
    'TimeoutError',
    'RetryExhaustedError',
    
    # Resilience patterns
    'with_retry',
    'with_timeout',
    'with_circuit_breaker',
    'idempotent',
    'db_circuit_breaker',
    'api_circuit_breaker',
    'idempotency_store',
    'CompensationContext',
    'metrics',
]
