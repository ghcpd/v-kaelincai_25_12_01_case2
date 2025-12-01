"""
API Service Layer

FastAPI implementation with resilience patterns integrated.
"""
from __future__ import annotations

import uuid
from typing import Optional
from datetime import datetime
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, validator
import structlog

from slugify_v2 import (
    slugify_name,
    batch_slugify,
    SlugValidationError,
    SlugGenerationError,
    generate_idempotency_key
)
from resilience import (
    metrics,
    idempotency_store,
    TimeoutError as ResilienceTimeoutError
)

# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer()
    ],
    wrapper_class=structlog.stdlib.BoundLogger,
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()


# Pydantic models for request/response validation
class SlugRequest(BaseModel):
    """Single slug generation request"""
    name: str = Field(..., min_length=1, max_length=255, description="Name to slugify")
    ensure_unique: bool = Field(False, description="Append unique suffix")
    request_id: Optional[str] = Field(None, description="Client-provided idempotency key")
    
    @validator('name')
    def validate_name(cls, v):
        if not v.strip():
            raise ValueError("Name cannot be empty or whitespace only")
        return v


class SlugResponse(BaseModel):
    """Single slug generation response"""
    slug: str
    request_id: str
    created_at: str
    cache_hit: bool = False
    metadata: dict = {}


class BatchSlugRequest(BaseModel):
    """Batch slug generation request"""
    names: list[str] = Field(..., max_items=1000, description="Names to slugify")
    ensure_unique: bool = Field(False, description="Append unique suffixes")
    deduplicate: bool = Field(True, description="Reuse slug for duplicate names")
    request_id: Optional[str] = Field(None, description="Client-provided idempotency key")


class BatchSlugResponse(BaseModel):
    """Batch slug generation response"""
    results: dict[str, str]
    metadata: dict


class ErrorResponse(BaseModel):
    """Error response"""
    error: str
    detail: str
    request_id: str
    timestamp: str


# Application lifespan
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown hooks"""
    logger.info("Slugification service v2 starting up")
    metrics.reset()
    yield
    logger.info("Slugification service v2 shutting down")


# Create FastAPI app
app = FastAPI(
    title="Slugification Service v2",
    version="2.0.0",
    description="Production-grade slug generation with resilience patterns",
    lifespan=lifespan
)


# Middleware for request logging and metrics
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log all requests and track metrics"""
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    start_time = datetime.utcnow()
    
    log = logger.bind(
        request_id=request_id,
        method=request.method,
        path=request.url.path
    )
    
    log.info("Request received")
    
    try:
        response = await call_next(request)
        duration_ms = (datetime.utcnow() - start_time).total_seconds() * 1000
        
        metrics.increment(f"requests_{response.status_code}")
        metrics.observe("request_duration_ms", duration_ms)
        
        log.info(
            "Request completed",
            status_code=response.status_code,
            duration_ms=duration_ms
        )
        
        return response
    except Exception as e:
        log.error("Request failed", error=str(e))
        metrics.increment("requests_500")
        raise


# Exception handlers
@app.exception_handler(SlugValidationError)
async def validation_error_handler(request: Request, exc: SlugValidationError):
    """Handle validation errors"""
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    return JSONResponse(
        status_code=400,
        content=ErrorResponse(
            error="Validation Error",
            detail=str(exc),
            request_id=request_id,
            timestamp=datetime.utcnow().isoformat()
        ).dict()
    )


@app.exception_handler(SlugGenerationError)
async def generation_error_handler(request: Request, exc: SlugGenerationError):
    """Handle slug generation errors"""
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    return JSONResponse(
        status_code=500,
        content=ErrorResponse(
            error="Slug Generation Error",
            detail=str(exc),
            request_id=request_id,
            timestamp=datetime.utcnow().isoformat()
        ).dict()
    )


@app.exception_handler(ResilienceTimeoutError)
async def timeout_error_handler(request: Request, exc: ResilienceTimeoutError):
    """Handle timeout errors"""
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    return JSONResponse(
        status_code=504,
        content=ErrorResponse(
            error="Request Timeout",
            detail=str(exc),
            request_id=request_id,
            timestamp=datetime.utcnow().isoformat()
        ).dict()
    )


# API endpoints
@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "version": "2.0.0"}


@app.get("/metrics")
async def get_metrics():
    """Get service metrics"""
    return {
        "counters": metrics.counters,
        "histograms": {
            name: metrics.get_histogram_stats(name)
            for name in metrics.histograms.keys()
        }
    }


@app.post("/api/v2/slugs/generate", response_model=SlugResponse)
async def generate_slug(request: SlugRequest) -> SlugResponse:
    """
    Generate a single slug from a name.
    
    - **name**: Name to slugify (1-255 characters)
    - **ensure_unique**: Append unique suffix if True
    - **request_id**: Optional idempotency key
    """
    # Generate request ID if not provided
    req_id = request.request_id or str(uuid.uuid4())
    
    log = logger.bind(request_id=req_id)
    log.info("Generating slug", name=request.name[:50], ensure_unique=request.ensure_unique)
    
    # Check idempotency cache
    cache_key = generate_idempotency_key(req_id, request.name, request.ensure_unique)
    cached_response = idempotency_store.get(cache_key)
    
    if cached_response:
        log.info("Idempotency cache hit")
        metrics.increment("idempotency_cache_hits")
        return cached_response
    
    # Generate slug
    try:
        suffix = None
        if request.ensure_unique:
            # In production, this would query DB for collisions
            # For now, use timestamp-based suffix
            suffix = str(uuid.uuid4().hex[:8])
        
        slug = slugify_name(
            request.name,
            ensure_unique=request.ensure_unique,
            suffix=suffix,
            request_id=req_id
        )
        
        response = SlugResponse(
            slug=slug,
            request_id=req_id,
            created_at=datetime.utcnow().isoformat(),
            cache_hit=False,
            metadata={
                "version": "2.0.0",
                "ensure_unique": request.ensure_unique
            }
        )
        
        # Cache response
        idempotency_store.set(cache_key, response)
        
        metrics.increment("slugs_generated")
        log.info("Slug generated successfully", slug=slug)
        
        return response
    
    except SlugValidationError as e:
        log.error("Slug validation failed", error=str(e))
        metrics.increment("validation_errors")
        raise
    except Exception as e:
        log.error("Unexpected error", error=str(e))
        metrics.increment("internal_errors")
        raise SlugGenerationError(f"Failed to generate slug: {e}") from e


@app.post("/api/v2/slugs/batch", response_model=BatchSlugResponse)
async def generate_batch_slugs(request: BatchSlugRequest) -> BatchSlugResponse:
    """
    Generate multiple slugs from a list of names.
    
    - **names**: List of names (max 1000)
    - **ensure_unique**: Append unique suffixes if True
    - **deduplicate**: Reuse slug for duplicate names if True
    - **request_id**: Optional idempotency key
    """
    req_id = request.request_id or str(uuid.uuid4())
    
    log = logger.bind(request_id=req_id, batch_size=len(request.names))
    log.info("Generating batch slugs")
    
    # Check idempotency cache
    cache_key = generate_idempotency_key(
        req_id,
        "|".join(request.names[:10]),  # Use first 10 names for key
        request.ensure_unique
    )
    cached_response = idempotency_store.get(cache_key)
    
    if cached_response:
        log.info("Idempotency cache hit for batch")
        metrics.increment("idempotency_cache_hits_batch")
        return cached_response
    
    # Generate slugs
    try:
        start_time = datetime.utcnow()
        
        results = batch_slugify(
            request.names,
            ensure_unique=request.ensure_unique,
            deduplicate=request.deduplicate,
            request_id=req_id
        )
        
        duration_ms = (datetime.utcnow() - start_time).total_seconds() * 1000
        
        response = BatchSlugResponse(
            results=results,
            metadata={
                "total": len(request.names),
                "unique_slugs": len(set(results.values())),
                "processing_time_ms": duration_ms,
                "version": "2.0.0"
            }
        )
        
        # Cache response
        idempotency_store.set(cache_key, response)
        
        metrics.increment("batch_requests")
        metrics.increment("slugs_generated", len(results))
        log.info("Batch slugs generated", duration_ms=duration_ms)
        
        return response
    
    except SlugValidationError as e:
        log.error("Batch validation failed", error=str(e))
        metrics.increment("validation_errors")
        raise
    except Exception as e:
        log.error("Batch processing failed", error=str(e))
        metrics.increment("internal_errors")
        raise SlugGenerationError(f"Failed to generate batch slugs: {e}") from e


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
