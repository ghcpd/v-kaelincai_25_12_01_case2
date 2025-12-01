# Legacy System Analysis & Greenfield Replacement Design

**Project:** Flaky Slugifier Service Replacement  
**Date:** December 1, 2025  
**Role:** Senior Architecture and Delivery Engineer  
**Mission:** Design a production-grade greenfield replacement for the legacy slugification service

---

## 3.1 Clarification & Data Collection

### Missing Data / Assumptions

| Category | Item | Status | Impact |
|----------|------|--------|--------|
| **Traffic Profile** | Request volume (QPS), peak loads | MISSING | Cannot size infrastructure, rate limits |
| **Usage Patterns** | Synchronous vs batch processing ratio | ASSUMED: Both | Affects API design |
| **Data Volume** | Total unique names, growth rate | MISSING | Cannot estimate cache sizing |
| **SLA Requirements** | Latency targets (p50, p95, p99), availability | MISSING | Cannot define circuit breaker thresholds |
| **Consistency Model** | Strong vs eventual consistency needs | ASSUMED: Strong | Affects caching strategy |
| **Audit Requirements** | Slug generation audit trail | ASSUMED: Needed | Affects logging/event design |
| **Integration Points** | Downstream consumers, APIs | MISSING | Cannot define interface contracts |
| **Rollback Strategy** | Dual-write period, shadow traffic | ASSUMED: Needed | Affects migration complexity |

### Data Collection Checklist

**Code Analysis:**
- ✅ Source code review (`randomizer.py`)
- ✅ Test coverage analysis (`test_randomizer.py`)
- ⬜ Integration points discovery (requires broader codebase access)
- ⬜ API endpoint definitions
- ⬜ Data model schemas

**Operational Data:**
- ⬜ Production logs (last 7 days, error patterns)
- ⬜ APM/tracing data (latency distribution, error rates)
- ⬜ Traffic metrics (QPS, peak times, geographic distribution)
- ⬜ Database query patterns (if persisting slugs)
- ⬜ Cache hit/miss ratios (if caching exists)

**Business Context:**
- ⬜ Incident history (P1/P2 tickets related to slug inconsistency)
- ⬜ User complaints (support tickets, bug reports)
- ⬜ Downstream impact assessment (services affected by slug flakiness)
- ⬜ Compliance/audit requirements
- ⬜ Cost baseline (compute, storage, operational overhead)

**Testing Assets:**
- ✅ Unit tests
- ⬜ Integration test suite
- ⬜ Load test scenarios
- ⬜ Production traffic recordings/HAR files

---

## 3.2 Background Reconstruction (Model Output)

### Inferred Business Context

**Purpose:** The slugification service converts human-readable names into URL-safe, normalized identifiers (slugs) used across the system for:
- URL generation (e.g., `/users/john-doe-a1b2c3d4`)
- Database primary/foreign keys
- Cache keys
- Event identifiers
- API resource paths

**Core Flows:**

```
Flow 1: Single Name Slugification (Synchronous)
┌──────────┐      ┌────────────┐      ┌──────────┐
│ Client   │─────>│ Slugifier  │─────>│ Response │
│ Request  │      │ Service    │      │ (slug)   │
└──────────┘      └────────────┘      └──────────┘
                        │
                        v
                  [ensure_unique=T/F?]
                        │
                  ┌─────┴─────┐
                  │           │
            False │           │ True
                  │           │
                  v           v
            Deterministic  +Random Suffix
            (BROKEN)       (Works)

Flow 2: Batch Slugification (Potentially Async)
┌──────────┐      ┌────────────┐      ┌──────────┐
│ Client   │─────>│ Slugifier  │─────>│ Response │
│ [names]  │      │ Service    │      │ {map}    │
└──────────┘      └────────────┘      └──────────┘
                        │
                        v
                  Process each name
                  (BROKEN: duplicates get different slugs)
```

**System Boundaries:**
- **Input:** Plain text names (UTF-8, variable length)
- **Output:** Lowercase, alphanumeric + hyphen slugs
- **Persistence:** Unknown (likely external storage for unique slug tracking)
- **Caching:** Unknown (likely missing, contributing to inconsistency)

**Dependencies:**
- **Internal:** None evident in current code
- **External (Inferred):**
  - Database for unique slug registry (if `ensure_unique=True`)
  - Cache layer (Redis/Memcached) - likely missing
  - Logging/observability infrastructure

**Uncertainties:**
1. **Uniqueness Scope:** Is uniqueness global or per-tenant/namespace?
2. **Collision Handling:** What happens when a slug already exists?
3. **Slug Lifecycle:** Are slugs immutable once created? Can they be reclaimed?
4. **Character Set Support:** Unicode normalization strategy unclear
5. **Length Constraints:** No max length validation evident

---

## 3.3 Current-State Scan & Root-Cause Analysis

### Issue Categorization Table

| Category | Symptom | Likely Root Cause | Evidence | Priority |
|----------|---------|-------------------|----------|----------|
| **FUNCTIONALITY** | Non-deterministic slug generation when `ensure_unique=False` | Unconditional UUID suffix appended in lines 38-39 of `randomizer.py` | Test failures in `test_slugify_name_is_deterministic_when_not_ensuring_unique` | **P0 - CRITICAL** |
| **FUNCTIONALITY** | Duplicate names in batch get different slugs | Each `slugify_name` call generates new UUID, no deduplication in `batch_slugify` | Test failure in `test_batch_slugify_consistent_across_calls` | **P0 - CRITICAL** |
| **RELIABILITY** | Cache misses due to slug instability | Same entity gets different slug keys, causing cache poisoning/thrashing | Inferred from non-deterministic behavior | **P1 - HIGH** |
| **RELIABILITY** | Data integrity issues in downstream systems | Inconsistent foreign keys, broken relationships | Inferred - needs evidence from downstream logs | **P1 - HIGH** |
| **PERFORMANCE** | Unnecessary UUID generation on every call | No memoization/caching of deterministic slugs | Code inspection shows no caching layer | **P2 - MEDIUM** |
| **PERFORMANCE** | Batch operations lack optimization | Sequential processing, no parallel execution | `batch_slugify` uses simple loop | **P3 - LOW** |
| **MAINTAINABILITY** | No observability instrumentation | Missing structured logging, metrics, tracing | Code inspection shows no logging | **P1 - HIGH** |
| **MAINTAINABILITY** | No input validation | No length checks, character set validation, sanitization | No validation code present | **P2 - MEDIUM** |
| **SECURITY** | Potential injection vulnerabilities | No sanitization beyond basic regex substitution | Regex pattern may not cover all edge cases | **P2 - MEDIUM** |
| **SECURITY** | No rate limiting | Service vulnerable to DoS via batch processing | No throttling mechanism evident | **P2 - MEDIUM** |
| **COST** | Wasted compute on redundant UUID generation | UUID generation is CPU-intensive | Profiling needed to quantify | **P3 - LOW** |

### Detailed Root-Cause Analysis: Critical Issues

#### Issue 1: Non-Deterministic Slug Generation (P0)

**Hypothesis Chain:**
```
H1: Lines 38-39 append UUID unconditionally
  └─> Verify: Code inspection confirms (VALIDATED ✓)
      └─> H2: ensure_unique flag is checked but bypassed
          └─> Verify: Logic flaw in conditional (VALIDATED ✓)
              └─> H3: This causes same input → different outputs
                  └─> Verify: Test evidence confirms (VALIDATED ✓)
```

**Evidence:**
```python
# Line 32-39 in randomizer.py
if ensure_unique:
    suffix = uuid.uuid4().hex[:8]
    return f"{base}-{suffix}"

# BUG: This block executes regardless of ensure_unique value
suffix = uuid.uuid4().hex[:8]
return f"{base}-{suffix}" if base else suffix
```

**Validation Method:**
1. ✅ Code review (static analysis)
2. ✅ Unit test execution (dynamic proof)
3. ⬜ Production log analysis (need correlation ID traces)

**Fix Path with Causal Chain:**
```
Root Cause: Logical error in conditional branching
    ↓
Immediate Fix: Remove lines 38-39 when ensure_unique=False
    ↓
Return early with deterministic slug: return base
    ↓
Add else clause to prevent fallthrough
    ↓
Result: Deterministic behavior restored
```

**Code Fix (Simplified):**
```python
def slugify_name(name: str, ensure_unique: bool = False) -> str:
    base = _basic_slug(name)
    
    if ensure_unique:
        suffix = uuid.uuid4().hex[:8]
        return f"{base}-{suffix}"
    
    # FIX: Return deterministic slug without suffix
    return base  # Remove lines 38-39 entirely
```

#### Issue 2: Batch Deduplication Missing (P0)

**Hypothesis Chain:**
```
H1: batch_slugify calls slugify_name independently for each name
  └─> Verify: Code shows no deduplication logic (VALIDATED ✓)
      └─> H2: Duplicate names in input list trigger multiple slugify_name calls
          └─> Verify: sample_names.json has "Hello World" twice (VALIDATED ✓)
              └─> H3: Each call generates different UUID (from Issue 1)
                  └─> Result: Same name → different slugs in same batch
```

**Evidence:**
- `sample_names.json`: `["Hello World", "Hello World", "Another Name"]`
- `batch_slugify` does not track seen names, processes sequentially
- Test `test_batch_slugify_consistent_across_calls` fails

**Fix Path:**
```
Root Cause: No memoization within batch processing
    ↓
Implement in-batch cache: seen_names = {}
    ↓
Check cache before calling slugify_name
    ↓
Reuse slug for duplicate input names
    ↓
Result: Deterministic batch behavior
```

**Additional Required Evidence:**
- Production logs showing same entity with multiple slug values
- Database audit trail of slug changes for same entity ID
- Downstream service error logs (foreign key violations, 404s)
- Cache metrics showing low hit rates or frequent evictions

---

## 3.4 New System Design (Greenfield Replacement)

### Design Principles

1. **Idempotency First:** Same input → same output, always
2. **Defense in Depth:** Validation → Processing → Verification
3. **Observability by Default:** Structured logging, metrics, tracing
4. **Fail Fast:** Early validation, explicit error handling
5. **Resilience Patterns:** Retry, circuit breaker, timeout, bulkhead
6. **Stateless Core:** Externalize state for horizontal scaling

### Target State Architecture

#### Service Decomposition

```
┌─────────────────────────────────────────────────────────┐
│                    API Gateway Layer                     │
│  - Rate limiting (token bucket)                          │
│  - Authentication/Authorization                          │
│  - Request ID generation                                 │
│  - Timeout enforcement (5s default)                      │
└────────────────┬────────────────────────────────────────┘
                 │
                 v
┌─────────────────────────────────────────────────────────┐
│              Slugification Service (v2)                  │
│ ┌─────────────────────────────────────────────────────┐ │
│ │  Request Handler                                    │ │
│ │  - Input validation (length, charset, sanitization)│ │
│ │  - Request correlation ID                          │ │
│ └───────────────────┬─────────────────────────────────┘ │
│                     v                                    │
│ ┌─────────────────────────────────────────────────────┐ │
│ │  Slug Generator Engine                              │ │
│ │  - Deterministic slug creation (_basic_slug)       │ │
│ │  - Unicode normalization (NFKD)                    │ │
│ │  - Memoization cache (in-memory LRU)               │ │
│ └───────────────────┬─────────────────────────────────┘ │
│                     v                                    │
│ ┌─────────────────────────────────────────────────────┐ │
│ │  Uniqueness Manager (if ensure_unique=True)        │ │
│ │  - Distributed lock (Redis)                        │ │
│ │  - Collision detection                             │ │
│ │  - Retry with incremental suffix (001, 002, ...)   │ │
│ │  - Idempotency key checking (request_id + name)    │ │
│ └───────────────────┬─────────────────────────────────┘ │
│                     v                                    │
│ ┌─────────────────────────────────────────────────────┐ │
│ │  Response Formatter                                 │ │
│ │  - Structured response (JSON)                      │ │
│ │  - Metadata injection (request_id, timestamp)      │ │
│ └─────────────────────────────────────────────────────┘ │
└────────────────┬────────────────────────────────────────┘
                 │
                 v
┌─────────────────────────────────────────────────────────┐
│                  Persistence Layer                       │
│ ┌──────────────┐  ┌──────────────┐  ┌────────────────┐ │
│ │ Redis Cache  │  │ PostgreSQL   │  │ Event Store    │ │
│ │ (L1 cache)   │  │ (slug registry)│ │ (audit log)   │ │
│ │ TTL: 1h      │  │ Unique index  │  │ Immutable     │ │
│ └──────────────┘  └──────────────┘  └────────────────┘ │
└─────────────────────────────────────────────────────────┘
```

#### Unified State Machine

```
Slug Generation States:
┌──────────┐
│  INIT    │ Entry point, request received
└────┬─────┘
     │
     v
┌──────────┐
│ VALIDATE │ Input validation, sanitization
└────┬─────┘
     │
     ├─[INVALID]─> [ERROR_VALIDATION] → Return 400
     │
     v
┌──────────┐
│ GENERATE │ Create deterministic slug
└────┬─────┘
     │
     v
┌──────────────┐
│ CHECK_CACHE  │ L1/L2 cache lookup
└────┬─────────┘
     │
     ├─[HIT]────> [RETURN_CACHED] → Return 200
     │
     v
┌──────────────────┐
│ CHECK_UNIQUENESS │ (if ensure_unique=True)
└────┬─────────────┘
     │
     ├─[COLLISION]─> [RETRY_WITH_SUFFIX] → Loop (max 3 attempts)
     │                      │
     │                      └─[EXHAUSTED]─> [ERROR_CONFLICT] → Return 409
     │
     v
┌──────────┐
│ PERSIST  │ Store in registry + cache
└────┬─────┘
     │
     ├─[FAILURE]─> [RETRY_PERSIST] → Exponential backoff (max 3 attempts)
     │                    │
     │                    └─[EXHAUSTED]─> [ERROR_STORAGE] → Return 503
     │
     v
┌──────────┐
│ AUDIT    │ Emit event to audit log (async)
└────┬─────┘
     │
     v
┌──────────┐
│ SUCCESS  │ Return 200 with slug
└──────────┘

Crash Points Marked:
❌ VALIDATE: Uncaught exception on malformed input (e.g., null)
❌ GENERATE: No timeout on regex operations (ReDoS potential)
❌ CHECK_UNIQUENESS: Distributed lock not released on timeout
❌ PERSIST: No circuit breaker on DB failures (cascading failures)
❌ AUDIT: Fire-and-forget, no retry (lost audit trail)
```

#### Resilience Patterns

**1. Idempotency**
```python
# Idempotency key: SHA256(request_id + name + ensure_unique)
idempotency_key = hashlib.sha256(
    f"{request_id}:{name}:{ensure_unique}".encode()
).hexdigest()

# Check idempotency store (Redis)
cached_result = redis.get(f"idempotency:{idempotency_key}")
if cached_result:
    return cached_result  # Return previous result, don't reprocess
```

**2. Retry with Exponential Backoff**
```python
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type
)

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_exception_type((ConnectionError, TimeoutError))
)
def persist_slug(slug: str, metadata: dict) -> None:
    db.execute("INSERT INTO slugs ...")
```

**3. Timeout Propagation**
```python
import asyncio

async def slugify_with_timeout(name: str, timeout: float = 5.0) -> str:
    try:
        return await asyncio.wait_for(
            _generate_slug(name),
            timeout=timeout
        )
    except asyncio.TimeoutError:
        raise SlugGenerationTimeout(f"Slug generation exceeded {timeout}s")
```

**4. Circuit Breaker**
```python
from pybreaker import CircuitBreaker

# Open circuit after 5 failures in 60s, half-open after 30s
db_breaker = CircuitBreaker(
    fail_max=5,
    timeout_duration=30,
    expected_exception=DatabaseError
)

@db_breaker
def check_slug_exists(slug: str) -> bool:
    return db.execute("SELECT 1 FROM slugs WHERE slug = ?", slug)
```

**5. Compensation (Saga Pattern for Batch)**
```python
# Batch processing with rollback on partial failure
def batch_slugify_saga(names: list[str]) -> dict:
    results = {}
    compensations = []
    
    try:
        for name in names:
            slug = generate_and_persist(name)
            results[name] = slug
            compensations.append(lambda: delete_slug(slug))
        
        commit_batch()
        return results
    
    except Exception as e:
        # Rollback all successful operations
        for compensate in reversed(compensations):
            try:
                compensate()
            except Exception as rollback_error:
                log.error("Compensation failed", error=rollback_error)
        raise
```

**6. Transactional Outbox**
```python
# Atomic write to slug registry + outbox table
with db.transaction():
    db.execute("INSERT INTO slugs (slug, name, created_at) VALUES (?, ?, ?)")
    db.execute(
        "INSERT INTO outbox (event_type, payload, status) VALUES (?, ?, 'PENDING')",
        ("slug.created", json.dumps({"slug": slug, "name": name}))
    )

# Separate worker polls outbox and publishes to event bus
async def outbox_processor():
    while True:
        pending_events = db.execute("SELECT * FROM outbox WHERE status = 'PENDING' LIMIT 100")
        for event in pending_events:
            try:
                await event_bus.publish(event.event_type, event.payload)
                db.execute("UPDATE outbox SET status = 'PUBLISHED' WHERE id = ?", event.id)
            except Exception:
                db.execute("UPDATE outbox SET status = 'FAILED', retry_count = retry_count + 1")
```

### Key Interfaces & Schemas

#### API Contract (OpenAPI 3.0 Subset)

```yaml
/api/v2/slugs/generate:
  post:
    summary: Generate a single slug
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            required: [name]
            properties:
              name:
                type: string
                minLength: 1
                maxLength: 255
                pattern: "^[\\p{L}\\p{N}\\s._-]+$"  # Unicode letters, numbers, space, ._-
                example: "Hello World"
              ensure_unique:
                type: boolean
                default: false
              request_id:
                type: string
                format: uuid
                description: "Client-provided idempotency key (optional)"
    responses:
      200:
        description: Success
        content:
          application/json:
            schema:
              type: object
              properties:
                slug:
                  type: string
                  example: "hello-world"
                request_id:
                  type: string
                  format: uuid
                created_at:
                  type: string
                  format: date-time
                cache_hit:
                  type: boolean
      400:
        description: Validation error
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/Error'
      409:
        description: Conflict (collision exhausted retries)
      429:
        description: Rate limit exceeded
      503:
        description: Service unavailable (circuit open)

/api/v2/slugs/batch:
  post:
    summary: Generate multiple slugs
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            required: [names]
            properties:
              names:
                type: array
                items:
                  type: string
                  minLength: 1
                  maxLength: 255
                maxItems: 1000  # Rate limiting
              ensure_unique:
                type: boolean
                default: false
              deduplicate:
                type: boolean
                default: true
                description: "If true, duplicate names in input return same slug"
    responses:
      200:
        description: Success
        content:
          application/json:
            schema:
              type: object
              properties:
                results:
                  type: object
                  additionalProperties:
                    type: string
                  example:
                    "Hello World": "hello-world"
                    "Another Name": "another-name"
                metadata:
                  type: object
                  properties:
                    total: integer
                    cache_hits: integer
                    processing_time_ms: integer
```

#### Data Models

```python
from pydantic import BaseModel, Field, validator
from typing import Optional
from datetime import datetime
import re

class SlugRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    ensure_unique: bool = False
    request_id: Optional[str] = None
    
    @validator('name')
    def validate_name(cls, v):
        if not v.strip():
            raise ValueError("Name cannot be empty or whitespace only")
        # Reject control characters, zero-width spaces
        if re.search(r'[\x00-\x1F\x7F-\x9F\u200B-\u200D\uFEFF]', v):
            raise ValueError("Name contains invalid control characters")
        return v

class SlugResponse(BaseModel):
    slug: str
    request_id: str
    created_at: datetime
    cache_hit: bool = False
    
class BatchSlugRequest(BaseModel):
    names: list[str] = Field(..., max_items=1000)
    ensure_unique: bool = False
    deduplicate: bool = True
    
class BatchSlugResponse(BaseModel):
    results: dict[str, str]
    metadata: dict
    
class SlugRecord(BaseModel):
    """Database model"""
    id: int
    slug: str = Field(..., max_length=300)
    original_name: str = Field(..., max_length=255)
    is_unique: bool
    created_at: datetime
    request_id: str
    
    class Config:
        orm_mode = True
```

#### Field Constraints

| Field | Type | Constraints | Validation Rules |
|-------|------|-------------|------------------|
| `name` | string | 1-255 chars | Non-empty, no control chars, Unicode normalized (NFKD) |
| `slug` | string | 1-300 chars | Lowercase, `[a-z0-9-]+`, no leading/trailing hyphens |
| `request_id` | UUID v4 | 36 chars | Valid UUID format, generated if not provided |
| `ensure_unique` | boolean | - | Default `false` |
| `names` (batch) | array | 1-1000 items | Each item follows `name` rules |

### Migration and Parallel Run Strategy

#### Phase 1: Shadow Deployment (Week 1-2)

```
Production Traffic
    │
    ├──> Legacy Service (v1) ──> Primary Response
    │         │
    │         └──> Audit Log: v1_slug
    │
    └──> New Service (v2) ──> Shadow Response (ignored)
              │
              └──> Audit Log: v2_slug
                        │
                        v
                   Comparison Job
                   (Log mismatches)
```

**Goals:**
- Validate v2 produces correct slugs without affecting production
- Measure latency (p50, p95, p99) under real load
- Identify edge cases not covered in tests

**Metrics to Track:**
- Mismatch rate (v1 vs v2 slug outputs)
- Latency comparison (v2 should be ≤ v1 p95)
- Error rate (v2 should be ≤ v1)

#### Phase 2: Read Cutover (Week 3)

```
Write Path: v1 only
Read Path: v2 (with fallback to v1)

┌───────┐     ┌─────┐     ┌─────┐
│ Write │────>│ v1  │────>│ DB  │
└───────┘     └─────┘     └─────┘
                             ↑
┌───────┐     ┌─────┐       │
│ Read  │────>│ v2  │───────┤
└───────┘     └─────┘       │
                │            │
                └─[miss]────>┘
                  fallback to v1
```

**Goals:**
- Validate v2 can read from legacy data store
- Ensure cache warming doesn't cause stampede

#### Phase 3: Dual Write (Week 4-5)

```
┌───────┐     ┌─────┐     ┌──────────┐
│ Write │────>│ v1  │────>│ DB (v1)  │
└───────┘     └──┬──┘     └──────────┘
                 │
                 └────────> ┌─────┐     ┌──────────┐
                  (async)   │ v2  │────>│ DB (v2)  │
                            └─────┘     └──────────┘
                            
Reconciliation Job (nightly):
- Compare v1 vs v2 data stores
- Flag inconsistencies
- Auto-heal if possible
```

**Goals:**
- Build v2 data store with production data
- Detect write path issues
- Minimize risk via async writes (v1 failure doesn't block)

#### Phase 4: Write Cutover (Week 6)

```
┌───────┐     ┌─────┐     ┌──────────┐
│ Write │────>│ v2  │────>│ DB (v2)  │ (Primary)
└───────┘     └──┬──┘     └──────────┘
                 │
                 └────────> ┌─────┐     ┌──────────┐
                  (async)   │ v1  │────>│ DB (v1)  │ (Shadow)
                            └─────┘     └──────────┘
```

**Goals:**
- v2 becomes source of truth
- v1 kept alive for quick rollback

#### Phase 5: Decommission (Week 8+)

- Stop dual writes to v1
- Archive v1 data store
- Remove v1 service
- Update all client SDKs to v2 endpoints

#### Rollback Paths

| Phase | Rollback Trigger | Rollback Procedure | RTO |
|-------|------------------|-------------------|-----|
| Phase 1 (Shadow) | v2 error rate > 1% | Disable shadow traffic | < 1 min |
| Phase 2 (Read) | v2 latency p95 > 2x v1 | Route reads back to v1 | < 5 min |
| Phase 3 (Dual Write) | Data inconsistency > 0.1% | Pause v2 writes, investigate | < 15 min |
| Phase 4 (Write Cutover) | v2 write failures > 0.5% | Flip primary to v1 | < 10 min |

#### Backfill Strategy

If v1 and v2 use separate data stores:

```python
# Backfill script (idempotent, resumable)
def backfill_slugs_to_v2():
    last_processed_id = redis.get("backfill:last_id") or 0
    batch_size = 1000
    
    while True:
        # Fetch batch from v1 DB
        records = v1_db.execute(
            "SELECT id, name, slug, created_at FROM slugs WHERE id > ? LIMIT ?",
            last_processed_id, batch_size
        )
        
        if not records:
            break
        
        for record in records:
            # Regenerate slug using v2 logic (should match v1 for deterministic cases)
            v2_slug = slugify_v2(record.name, ensure_unique=False)
            
            # Compare and flag mismatches
            if v2_slug != record.slug:
                log.warning(
                    "Slug mismatch during backfill",
                    v1_id=record.id,
                    name=record.name,
                    v1_slug=record.slug,
                    v2_slug=v2_slug
                )
                # Decision: keep v1 slug or migrate to v2 slug?
                # For now, preserve v1 slug to avoid breaking links
                v2_slug = record.slug
            
            # Insert into v2 DB
            v2_db.execute(
                "INSERT INTO slugs (name, slug, created_at, migrated_from_v1) VALUES (?, ?, ?, TRUE)",
                record.name, v2_slug, record.created_at
            )
        
        last_processed_id = records[-1].id
        redis.set("backfill:last_id", last_processed_id)
        
        # Rate limit to avoid overwhelming DB
        time.sleep(0.1)
```

---

## 3.5 Testing & Acceptance Strategy

### Integration Test Cases (Minimum 5)

#### Test 1: Idempotency Validation
**Target Issue:** Non-deterministic slug generation  
**Preconditions:**
- Empty cache
- No existing slugs in DB
- Test data: `{"name": "Test User", "ensure_unique": false}`

**Steps:**
1. Send `POST /api/v2/slugs/generate` with same payload 3 times
2. Capture `slug` field from each response
3. Validate all responses have status 200
4. Assert: `response1.slug == response2.slug == response3.slug`
5. Check logs for idempotency key hits (should be 2 cache hits)

**Expected Outcome:**
- All 3 requests return `"slug": "test-user"`
- Latency: p95 < 50ms (cache hit after first)
- Idempotency counter: `idempotency_hits: 2`

**Observability Assertions:**
```json
// Log entry for request 2 & 3
{
  "level": "info",
  "msg": "Idempotency key hit",
  "request_id": "...",
  "idempotency_key": "abc123...",
  "cache_hit": true,
  "latency_ms": 5
}
```

---

#### Test 2: Retry with Exponential Backoff
**Target Issue:** Transient DB failures causing request failures  
**Preconditions:**
- Mock DB to fail first 2 attempts, succeed on 3rd
- Test data: `{"name": "Retry Test", "ensure_unique": true}`

**Steps:**
1. Configure mock DB:
   ```python
   mock_db.fail_count = 2
   mock_db.exception = ConnectionError("Connection timeout")
   ```
2. Send `POST /api/v2/slugs/generate`
3. Observe retry attempts in logs
4. Validate final response is 200 with valid slug

**Expected Outcome:**
- Request eventually succeeds (status 200)
- Logs show 3 attempts with increasing delays:
  - Attempt 1: Delay 0ms → Fail
  - Attempt 2: Delay ~1000ms → Fail
  - Attempt 3: Delay ~2000ms → Success
- Total latency: ~3000ms (acceptable for retries)

**Observability Assertions:**
```json
{
  "level": "warn",
  "msg": "Retry attempt",
  "request_id": "...",
  "attempt": 2,
  "exception": "ConnectionError: Connection timeout",
  "next_retry_ms": 2000
}
```

---

#### Test 3: Timeout Propagation and Circuit Breaker
**Target Issue:** Slow DB queries causing cascading failures  
**Preconditions:**
- Configure DB mock to delay 10s (exceeds 5s timeout)
- Circuit breaker threshold: 5 failures in 60s

**Steps:**
1. Send 6 requests rapidly (within 1s)
2. Requests 1-5: Expect 503 (timeout → failure)
3. Request 6: Expect 503 (circuit open)
4. Validate circuit state transitions:
   - Closed → Open after 5th failure
   - Open → Half-Open after 30s cooldown
5. Send request 7 after 30s: Expect success (circuit half-open allows probe)

**Expected Outcome:**
- Requests 1-5: Status 503, error `"Service temporarily unavailable"`
- Request 6: Status 503, error `"Circuit breaker open"`
- Request 7 (after cooldown): Status 200 if DB recovered
- Circuit closes if request 7 succeeds

**Observability Assertions:**
```json
// Request 5 (triggers circuit open)
{
  "level": "error",
  "msg": "Circuit breaker opened",
  "request_id": "...",
  "failure_count": 5,
  "circuit_state": "OPEN",
  "cooldown_until": "2025-12-01T10:05:30Z"
}
```

---

#### Test 4: Saga Compensation (Batch Partial Failure)
**Target Issue:** Batch operations leaving inconsistent state  
**Preconditions:**
- Test data: `{"names": ["Valid1", "Valid2", "Invalid!@#", "Valid3"]}`
- `Invalid!@#` fails validation

**Steps:**
1. Send `POST /api/v2/slugs/batch`
2. Service processes `Valid1`, `Valid2`, then fails on `Invalid!@#`
3. Compensation triggers: delete slugs for `Valid1`, `Valid2`
4. Validate DB has 0 records after rollback
5. Check audit log for compensation events

**Expected Outcome:**
- Response: Status 400, error `"Validation failed for name at index 2"`
- DB query: `SELECT COUNT(*) FROM slugs` → 0 (all rolled back)
- Audit log contains:
  - `slug.created` for Valid1
  - `slug.created` for Valid2
  - `slug.rollback` for Valid1
  - `slug.rollback` for Valid2

**Observability Assertions:**
```json
{
  "level": "warn",
  "msg": "Batch compensation triggered",
  "request_id": "...",
  "successful_before_failure": 2,
  "compensations_executed": 2,
  "failed_name": "Invalid!@#"
}
```

---

#### Test 5: Transactional Outbox Delivery
**Target Issue:** Audit events lost during service crash  
**Preconditions:**
- Mock event bus to be unavailable
- Test data: `{"name": "Audit Test", "ensure_unique": true}`

**Steps:**
1. Send `POST /api/v2/slugs/generate`
2. Request succeeds (slug created in DB)
3. Outbox worker tries to publish event → fails
4. Outbox record marked `status: FAILED`, `retry_count: 1`
5. Start event bus mock
6. Outbox worker retries after delay → succeeds
7. Validate event published with correct payload

**Expected Outcome:**
- Slug created in DB immediately (status 200)
- Outbox table: 1 record with `status: PENDING` initially
- After retry: `status: PUBLISHED`
- Event bus receives:
  ```json
  {
    "event_type": "slug.created",
    "payload": {
      "slug": "audit-test-abc12345",
      "name": "Audit Test",
      "request_id": "...",
      "timestamp": "2025-12-01T10:00:00Z"
    }
  }
  ```

**Observability Assertions:**
```json
// Outbox worker retry success
{
  "level": "info",
  "msg": "Outbox event published",
  "outbox_id": 123,
  "event_type": "slug.created",
  "retry_count": 1,
  "latency_ms": 150
}
```

---

#### Test 6: Unicode Normalization and Character Set Validation
**Target Issue:** Inconsistent handling of Unicode characters  
**Preconditions:**
- Test data with various Unicode forms:
  - `"Café"` (NFC - composed)
  - `"Café"` (NFD - decomposed, visually identical)
  - `"𝓗𝓮𝓵𝓵𝓸"` (mathematical alphanumeric symbols)
  - `"​Hello"` (zero-width space prefix)

**Steps:**
1. Send all variants to `/api/v2/slugs/generate`
2. Validate normalization produces consistent slugs
3. Reject invalid characters (zero-width spaces)

**Expected Outcome:**
- `"Café"` (NFC) → `"cafe"`
- `"Café"` (NFD) → `"cafe"` (same as NFC)
- `"𝓗𝓮𝓵𝓵𝓸"` → `"hello"` (normalized to ASCII)
- `"​Hello"` → Status 400, error `"Name contains invalid control characters"`

**Observability Assertions:**
```json
{
  "level": "debug",
  "msg": "Unicode normalization applied",
  "original": "Café",
  "normalized": "cafe",
  "form": "NFKD"
}
```

---

### Test Coverage Matrix

| Risk Category | Test Case | Idempotency | Retry | Timeout | Circuit Breaker | Compensation | Audit | Healthy Path |
|---------------|-----------|:-----------:|:-----:|:-------:|:---------------:|:------------:|:-----:|:------------:|
| **Determinism** | Test 1 | ✓ | - | - | - | - | - | ✓ |
| **Transient Failures** | Test 2 | - | ✓ | - | - | - | - | ✓ |
| **Cascading Failures** | Test 3 | - | - | ✓ | ✓ | - | - | - |
| **Data Consistency** | Test 4 | - | - | - | - | ✓ | ✓ | - |
| **Event Reliability** | Test 5 | - | ✓ | - | - | - | ✓ | ✓ |
| **Input Validation** | Test 6 | - | - | - | - | - | - | ✓ |

**Why each risk is covered:**
- **Idempotency:** Critical for preventing duplicate slug creation on retries (Test 1)
- **Retry:** Handles transient network/DB issues without user intervention (Test 2)
- **Timeout:** Prevents resource exhaustion from slow operations (Test 3)
- **Circuit Breaker:** Protects system from cascading failures when dependencies fail (Test 3)
- **Compensation:** Ensures atomicity in batch operations (Test 4)
- **Audit:** Guarantees eventual delivery of audit events even during failures (Test 5)
- **Healthy Path:** Validates core functionality works as expected (Tests 1, 2, 5, 6)

---

### Acceptance Criteria (Given-When-Then)

#### AC1: Deterministic Slug Generation
**Given:** A name `"John Doe"` with `ensure_unique=false`  
**When:** The same request is sent 100 times  
**Then:** All responses contain slug `"john-doe"` (100% consistency)

#### AC2: Unique Slug Generation
**Given:** A name `"Jane Smith"` with `ensure_unique=true`  
**When:** The request is sent 10 times  
**Then:** 10 unique slugs are created: `"jane-smith-001"`, `"jane-smith-002"`, ..., `"jane-smith-010"`

#### AC3: Batch Deduplication
**Given:** A batch request with `["Alice", "Alice", "Bob"]` and `deduplicate=true`  
**When:** The request is processed  
**Then:** The response contains only 2 unique slugs: `{"Alice": "alice", "Bob": "bob"}`

#### AC4: Latency SLO
**Given:** A healthy system under normal load (< 1000 QPS)  
**When:** Measuring latency over 1 hour  
**Then:**
- p50 ≤ 10ms
- p95 ≤ 50ms
- p99 ≤ 100ms

#### AC5: Availability SLA
**Given:** A 30-day observation period  
**When:** Measuring uptime  
**Then:** Service availability ≥ 99.9% (max 43.2 minutes downtime/month)

#### AC6: Error Rate SLO
**Given:** Production traffic  
**When:** Measuring error rate (5xx responses) over 24 hours  
**Then:** Error rate ≤ 0.1% (99.9% success rate)

#### AC7: Idempotency Guarantee
**Given:** A request with `request_id=abc-123`  
**When:** The same request is retried within 24 hours  
**Then:** The exact same response is returned (including slug value and metadata)

#### AC8: Circuit Breaker Protection
**Given:** The database becomes unavailable  
**When:** The circuit breaker opens after 5 failures  
**Then:**
- Subsequent requests fail immediately with 503 (no DB calls)
- Circuit enters half-open state after 30s
- Circuit closes after 3 successful probes

---

## Summary

This analysis provides a comprehensive foundation for replacing the flaky slugification service with a production-grade greenfield system. The new design addresses all identified critical issues (P0/P1) through:

1. **Deterministic core logic** (fixes non-deterministic bug)
2. **Comprehensive resilience patterns** (retry, circuit breaker, timeout)
3. **Strong consistency guarantees** (idempotency, transactional outbox)
4. **Full observability** (structured logging, metrics, distributed tracing)
5. **Safe migration path** (shadow → read → dual-write → cutover)

The test suite provides repeatable validation of all crash points and resilience patterns, with clear acceptance criteria for production readiness.

**Next Steps:**
1. Implement v2 service (see `/Claude-Sonnet-4.5/src/`)
2. Build test infrastructure (see `/Claude-Sonnet-4.5/tests/`)
3. Execute Phase 1 (shadow deployment) with comparison metrics
4. Iterate based on production findings before full cutover
