"""
Slugification Service v2 - Core Module

Production-grade slug generation with:
- Deterministic behavior (idempotency)
- Unicode normalization (NFKD)
- Resilience patterns (retry, circuit breaker, timeout)
- Structured logging
- Input validation
"""
from __future__ import annotations

import re
import hashlib
import unicodedata
from typing import Dict, Optional
from datetime import datetime
import structlog

from resilience import metrics

logger = structlog.get_logger()

# Regex for slug normalization (lowercase alphanumeric + hyphen)
_slug_re = re.compile(r"[^a-z0-9]+")

# Control characters to reject (including zero-width spaces)
_control_chars_re = re.compile(r'[\x00-\x1F\x7F-\x9F\u200B-\u200D\uFEFF]')


class SlugValidationError(ValueError):
    """Raised when input validation fails"""
    pass


class SlugGenerationError(Exception):
    """Raised when slug generation fails"""
    pass


def validate_name(name: str) -> None:
    """
    Validate input name before slug generation.
    
    Raises:
        SlugValidationError: If validation fails
    """
    if not name or not name.strip():
        raise SlugValidationError("Name cannot be empty or whitespace only")
    
    if len(name) > 255:
        raise SlugValidationError(f"Name exceeds maximum length of 255 characters: {len(name)}")
    
    if _control_chars_re.search(name):
        raise SlugValidationError("Name contains invalid control characters")
    
    logger.debug("Name validation passed", name=name[:50])


def normalize_unicode(text: str) -> str:
    """
    Normalize Unicode text using NFKD form.
    
    This ensures visually identical characters (e.g., NFC vs NFD)
    produce the same slug.
    
    Example:
        "Café" (NFC) -> "Cafe"
        "Café" (NFD) -> "Cafe"
    """
    # NFKD: Compatibility decomposition + canonical decomposition
    normalized = unicodedata.normalize('NFKD', text)
    
    # Remove combining characters (accents, diacritics)
    ascii_text = ''.join(
        char for char in normalized 
        if not unicodedata.combining(char)
    )
    
    logger.debug(
        "Unicode normalization applied",
        original=text[:50],
        normalized=ascii_text[:50]
    )
    
    return ascii_text


def _basic_slug(name: str) -> str:
    """
    Create a basic slug from a name (deterministic).
    
    Steps:
    1. Unicode normalization (NFKD)
    2. Lowercase conversion
    3. Replace non-alphanumeric with hyphens
    4. Strip leading/trailing hyphens
    """
    # Unicode normalization
    normalized = normalize_unicode(name)
    
    # Lowercase
    slug = normalized.strip().lower()
    
    # Replace non-alphanumeric sequences with single hyphen
    slug = _slug_re.sub("-", slug)
    
    # Remove leading/trailing hyphens
    slug = slug.strip("-")
    
    return slug


def slugify_name(
    name: str,
    ensure_unique: bool = False,
    suffix: Optional[str] = None,
    request_id: Optional[str] = None
) -> str:
    """
    Create a slug from a name (FIXED VERSION).
    
    Args:
        name: Input name to slugify
        ensure_unique: If True, append suffix for uniqueness
        suffix: Optional custom suffix (e.g., "001", "abc123")
        request_id: Optional request ID for logging
    
    Returns:
        Slug string (e.g., "hello-world" or "hello-world-001")
    
    Raises:
        SlugValidationError: If input validation fails
        SlugGenerationError: If slug generation fails
    """
    log = logger.bind(request_id=request_id, name=name[:50])
    
    try:
        # Step 1: Validate input
        validate_name(name)
        
        # Step 2: Generate base slug (deterministic)
        base = _basic_slug(name)
        
        if not base:
            raise SlugGenerationError("Generated slug is empty after normalization")
        
        # Step 3: Add suffix only if uniqueness requested
        if ensure_unique and suffix:
            result = f"{base}-{suffix}"
            log.info(
                "Slug generated with uniqueness suffix",
                slug=result,
                ensure_unique=True
            )
            
            # Track metrics
            metrics.increment("slugs_generated")
            
            return result
        
        # FIX: Return deterministic slug without suffix when ensure_unique=False
        log.info(
            "Slug generated deterministically",
            slug=base,
            ensure_unique=False
        )
        
        # Track metrics
        metrics.increment("slugs_generated")
        
        return base
    
    except SlugValidationError:
        log.error("Slug validation failed", name=name)
        raise
    except Exception as e:
        log.error("Slug generation failed", error=str(e))
        raise SlugGenerationError(f"Failed to generate slug: {e}") from e


def batch_slugify(
    names: list[str],
    ensure_unique: bool = False,
    deduplicate: bool = True,
    request_id: Optional[str] = None
) -> Dict[str, str] | list[tuple[str, str]]:
    """
    Convert a list of names to slugs (FIXED VERSION with deduplication).
    
    Args:
        names: List of names to slugify
        ensure_unique: If True, generate unique suffixes for each slug
        deduplicate: If True, duplicate names get same slug (cached within batch)
                     Returns dict mapping names to slugs.
                     If False, each name is processed independently.
                     Returns list of (name, slug) tuples to preserve all entries.
        request_id: Optional request ID for logging
    
    Returns:
        If deduplicate=True: Dictionary mapping original names to slugs
        If deduplicate=False: List of (name, slug) tuples preserving all entries
    
    Raises:
        SlugValidationError: If any name validation fails
    """
    log = logger.bind(request_id=request_id, batch_size=len(names))
    log.info("Starting batch slugification", deduplicate=deduplicate)
    
    result: Dict[str, str] = {} if deduplicate else []
    cache: Dict[str, str] = {}  # In-batch cache for deduplication
    suffix_counter: Dict[str, int] = {}  # Track suffix numbers per base slug
    
    try:
        for idx, name in enumerate(names):
            # Check in-batch cache for deduplication
            if deduplicate and name in cache:
                result[name] = cache[name]
                log.debug("Reused cached slug", name=name[:50], slug=cache[name])
                continue
            
            # Generate new slug
            if ensure_unique:
                # Get base slug to track collisions
                base = _basic_slug(name)
                suffix_counter[base] = suffix_counter.get(base, 0) + 1
                suffix = f"{suffix_counter[base]:03d}"
                slug = slugify_name(name, ensure_unique=True, suffix=suffix, request_id=request_id)
            else:
                slug = slugify_name(name, ensure_unique=False, request_id=request_id)
            
            if deduplicate:
                result[name] = slug
                cache[name] = slug
            else:
                result.append((name, slug))
        
        if deduplicate:
            log.info(
                "Batch slugification completed",
                total=len(names),
                unique_slugs=len(set(result.values())),
                cache_hits=len(names) - len(cache)
            )
            # Track metrics for deduplicated batch
            metrics.increment("slugs_generated", len(result))
        else:
            log.info(
                "Batch slugification completed (no dedup)",
                total=len(names),
                unique_slugs=len(set(s for _, s in result))
            )
            # Track metrics for non-deduplicated batch
            metrics.increment("slugs_generated", len(result))
        
        return result
    
    except Exception as e:
        log.error("Batch slugification failed", error=str(e), processed=len(result))
        raise


def generate_idempotency_key(request_id: str, name: str, ensure_unique: bool) -> str:
    """
    Generate an idempotency key for caching.
    
    Args:
        request_id: Unique request identifier
        name: Input name
        ensure_unique: Uniqueness flag
    
    Returns:
        SHA256 hash as hex string
    """
    key_material = f"{request_id}:{name}:{ensure_unique}"
    return hashlib.sha256(key_material.encode('utf-8')).hexdigest()


def get_slug_metadata() -> dict:
    """Return metadata about slug generation"""
    return {
        "version": "2.0.0",
        "timestamp": datetime.utcnow().isoformat(),
        "deterministic": True,
        "unicode_normalization": "NFKD"
    }


# Package exports
__all__ = [
    'slugify_name',
    'batch_slugify',
    'validate_name',
    'normalize_unicode',
    'generate_idempotency_key',
    'get_slug_metadata',
    'SlugValidationError',
    'SlugGenerationError',
]
