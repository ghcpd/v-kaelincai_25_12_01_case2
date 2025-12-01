# System Architecture Visualization

## High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                         CLIENT LAYER                                │
│  (Web Apps, Mobile Apps, Internal Services, API Consumers)         │
└────────────┬────────────────────────────────────────────────────────┘
             │
             │ HTTP/HTTPS
             │
┌────────────▼────────────────────────────────────────────────────────┐
│                      API GATEWAY (Future)                           │
│  - Rate Limiting (Token Bucket)                                     │
│  - Authentication/Authorization                                     │
│  - Request ID Generation                                            │
│  - Timeout Enforcement (5s)                                         │
└────────────┬────────────────────────────────────────────────────────┘
             │
             │
┌────────────▼────────────────────────────────────────────────────────┐
│                   SLUGIFICATION SERVICE v2                          │
│                                                                     │
│  ┌─────────────────────────────────────────────────────────────┐  │
│  │  FastAPI Application (api_service.py)                       │  │
│  │  - POST /api/v2/slugs/generate                              │  │
│  │  - POST /api/v2/slugs/batch                                 │  │
│  │  - GET  /health                                             │  │
│  │  - GET  /metrics                                            │  │
│  └────┬────────────────────────────────────────────────────────┘  │
│       │                                                             │
│       │                                                             │
│  ┌────▼────────────────────────────────────────────────────────┐  │
│  │  Slug Generator Engine (slugify_v2.py)                      │  │
│  │  - Deterministic slug creation                              │  │
│  │  - Unicode normalization (NFKD)                             │  │
│  │  - Input validation                                         │  │
│  │  - Batch deduplication                                      │  │
│  └────┬────────────────────────────────────────────────────────┘  │
│       │                                                             │
│       │                                                             │
│  ┌────▼────────────────────────────────────────────────────────┐  │
│  │  Resilience Layer (resilience.py)                           │  │
│  │  - Retry with exponential backoff                           │  │
│  │  - Circuit breaker (DB, API)                                │  │
│  │  - Timeout enforcement                                      │  │
│  │  - Idempotency store (in-memory → Redis)                    │  │
│  │  - Saga compensation                                        │  │
│  └────┬────────────────────────────────────────────────────────┘  │
│       │                                                             │
└───────┼─────────────────────────────────────────────────────────────┘
        │
        │
        ├──────────────────────────────────────────────┐
        │                                              │
┌───────▼──────────┐  ┌──────────────┐  ┌────────────▼──────────┐
│ Redis (Future)   │  │ PostgreSQL   │  │ Event Bus (Future)    │
│ - Idempotency    │  │ (Future)     │  │ - Audit events        │
│ - Cache (L1)     │  │ - Slug       │  │ - slug.created        │
│ - Distributed    │  │   registry   │  │ - slug.updated        │
│   locks          │  │ - Unique idx │  │                       │
└──────────────────┘  └──────────────┘  └───────────────────────┘
```

---

## State Machine: Slug Generation Lifecycle

```
START
  │
  ▼
┌──────────────┐
│  INIT        │  Request received
└──────┬───────┘
       │
       ▼
┌──────────────┐
│  VALIDATE    │  Input validation, sanitization
└──────┬───────┘
       │
       ├─[INVALID]──────────────────> [ERROR_VALIDATION] → 400
       │
       ▼
┌──────────────┐
│  NORMALIZE   │  Unicode normalization (NFKD)
└──────┬───────┘
       │
       ▼
┌──────────────┐
│  GENERATE    │  Create base slug (deterministic)
└──────┬───────┘
       │
       ▼
┌──────────────────┐
│  CHECK_CACHE     │  Idempotency store lookup
│  (Idempotency)   │
└──────┬───────────┘
       │
       ├─[HIT]────────────────────────> [RETURN_CACHED] → 200 (< 5ms)
       │
       ▼
┌──────────────────┐
│  UNIQUENESS?     │  ensure_unique flag check
└──────┬───────────┘
       │
       ├─[FALSE]──────────────────────> [CACHE_RESULT] → [SUCCESS] → 200
       │
       ▼
┌──────────────────┐
│  CHECK_COLLISION │  Query DB for existing slug
└──────┬───────────┘
       │
       ├─[NO COLLISION]───────────────> [PERSIST] → [CACHE_RESULT] → 200
       │
       ▼
┌──────────────────┐
│  RETRY_WITH_     │  Append -001, -002, ... (max 3 attempts)
│  SUFFIX          │
└──────┬───────────┘
       │
       ├─[SUCCESS]────────────────────> [PERSIST] → [CACHE_RESULT] → 200
       │
       ├─[EXHAUSTED]──────────────────> [ERROR_CONFLICT] → 409
       │
       └─[TIMEOUT]────────────────────> [ERROR_TIMEOUT] → 504

CRASH POINTS (❌):
❌ VALIDATE: Uncaught exception on null input (FIXED: validation decorator)
❌ GENERATE: ReDoS attack on complex regex (FIXED: precompiled patterns)
❌ CHECK_COLLISION: DB timeout cascades (FIXED: circuit breaker + timeout)
❌ PERSIST: No retry on transient failures (FIXED: exponential backoff)
```

---

## Data Flow: Single Slug Request

```
Client                  API                Slugifier          Resilience         Cache/DB
  │                      │                     │                   │                │
  │  POST /generate      │                     │                   │                │
  ├─────────────────────>│                     │                   │                │
  │                      │                     │                   │                │
  │                      │  Validate request   │                   │                │
  │                      ├────────────────────>│                   │                │
  │                      │                     │                   │                │
  │                      │                     │  Check idempotency key             │
  │                      │                     │                   │                │
  │                      │                     ├──────────────────>│  GET key       │
  │                      │                     │                   ├───────────────>│
  │                      │                     │                   │  [HIT]         │
  │                      │                     │                   │<───────────────┤
  │                      │                     │<──────────────────┤  Return cached │
  │                      │                     │                   │                │
  │                      │  [CACHE HIT]        │                   │                │
  │                      │<────────────────────┤                   │                │
  │  200 OK (cached)     │                     │                   │                │
  │<─────────────────────┤                     │                   │                │
  │  {slug: "hello-world",                     │                   │                │
  │   cache_hit: true}   │                     │                   │                │
  │                      │                     │                   │                │

  [CACHE MISS PATH]
  │                      │                     │                   │                │
  │                      │                     │  Generate slug    │                │
  │                      │                     ├──────────────────>│                │
  │                      │                     │  (deterministic)  │                │
  │                      │                     │<──────────────────┤                │
  │                      │                     │                   │                │
  │                      │                     │  Store in cache   │                │
  │                      │                     ├──────────────────>│  SET key, 24h  │
  │                      │                     │                   ├───────────────>│
  │                      │                     │                   │  OK            │
  │                      │                     │                   │<───────────────┤
  │                      │                     │<──────────────────┤                │
  │                      │  Return slug        │                   │                │
  │                      │<────────────────────┤                   │                │
  │  200 OK              │                     │                   │                │
  │<─────────────────────┤                     │                   │                │
  │  {slug: "hello-world",                     │                   │                │
  │   cache_hit: false}  │                     │                   │                │
```

---

## Migration Architecture: Phase 1 (Shadow)

```
┌─────────────────────────────────────────────────────────────────┐
│                      PRODUCTION TRAFFIC                         │
└────────────────────┬────────────────────────────────────────────┘
                     │
                     ▼
         ┌───────────────────────┐
         │  Load Balancer /      │
         │  Reverse Proxy        │
         └───────┬───────────────┘
                 │
                 ├──────────────────────────────────────┐
                 │                                      │
                 ▼                                      ▼
    ┌────────────────────────┐           ┌────────────────────────┐
    │  v1 (Legacy)           │           │  v2 (New)              │
    │  PRIMARY               │           │  SHADOW                │
    │                        │           │                        │
    │  - Processes request   │           │  - Processes request   │
    │  - Returns response ✓  │           │  - Response DISCARDED  │
    │  - Logs v1_slug        │           │  - Logs v2_slug        │
    └────────┬───────────────┘           └────────┬───────────────┘
             │                                     │
             ▼                                     ▼
    ┌────────────────────────┐           ┌────────────────────────┐
    │  v1 Metrics            │           │  v2 Metrics            │
    │  - Latency             │           │  - Latency             │
    │  - Error rate          │           │  - Error rate          │
    │  - Success rate        │           │  - Success rate        │
    └────────────────────────┘           └────────────────────────┘
                     │                                     │
                     └──────────────┬──────────────────────┘
                                    ▼
                      ┌─────────────────────────────┐
                      │  Comparison Service         │
                      │  - Log v1_slug vs v2_slug   │
                      │  - Flag mismatches          │
                      │  - Latency comparison       │
                      │  - Alert on anomalies       │
                      └─────────────────────────────┘
```

---

## Resilience Patterns in Action

### Circuit Breaker State Transitions

```
CLOSED (Healthy)
   │
   │  [5 failures within 60s]
   ▼
OPEN (Failed Fast)
   │  - All requests return 503 immediately
   │  - No backend calls
   │  - Duration: 30 seconds
   │
   │  [After 30s cooldown]
   ▼
HALF-OPEN (Testing)
   │  - Next request is probe
   │
   ├─[Success]──────────> CLOSED (Recovered)
   │
   └─[Failure]──────────> OPEN (Still broken)
```

### Retry with Exponential Backoff

```
Attempt 1
   │  [FAIL: ConnectionError]
   │  Wait: 1s (2^0 * 1s)
   ▼
Attempt 2
   │  [FAIL: ConnectionError]
   │  Wait: 2s (2^1 * 1s)
   ▼
Attempt 3
   │  [SUCCESS]
   └──> Return result

Max Attempts: 3
Wait Formula: min(2^attempt * base_wait, max_wait)
Base Wait: 1s
Max Wait: 10s
```

---

## Observability Stack

```
┌─────────────────────────────────────────────────────────────┐
│                    APPLICATION CODE                         │
│  - Structured logging (structlog)                           │
│  - Metrics collection (Prometheus client)                   │
│  - Request tracing (request_id propagation)                 │
└────┬────────────────────────────────────────────────────────┘
     │
     ├─────────────────────────┬──────────────────────────────┐
     │                         │                              │
     ▼                         ▼                              ▼
┌──────────┐          ┌──────────────┐            ┌─────────────────┐
│  LOGS    │          │  METRICS     │            │  TRACES         │
│          │          │              │            │                 │
│  stdout  │          │  /metrics    │            │  request_id     │
│  (JSON)  │          │  endpoint    │            │  correlation    │
└────┬─────┘          └──────┬───────┘            └────┬────────────┘
     │                       │                         │
     ▼                       ▼                         ▼
┌──────────┐          ┌──────────────┐            ┌─────────────────┐
│ Splunk / │          │ Prometheus / │            │ Jaeger /        │
│ ELK      │          │ Datadog      │            │ Zipkin          │
│          │          │              │            │                 │
│ - Search │          │ - Dashboards │            │ - Trace viz     │
│ - Alerts │          │ - Alerts     │            │ - Latency       │
└──────────┘          └──────────────┘            └─────────────────┘
```

---

## Testing Pyramid

```
                     ┌──────────────┐
                     │   Manual     │
                     │   Testing    │
                     │   (Smoke)    │
                     └──────────────┘
                    ┌────────────────────┐
                    │  API Integration   │
                    │  Tests             │
                    │  (6 test classes)  │
                    └────────────────────┘
              ┌──────────────────────────────────┐
              │  Component Tests                 │
              │  (Resilience patterns)           │
              │  (18+ test cases)                │
              └──────────────────────────────────┘
        ┌────────────────────────────────────────────────┐
        │  Unit Tests                                    │
        │  (Input validation, Unicode, Determinism)     │
        │  (20+ test cases)                             │
        └────────────────────────────────────────────────┘

Total: 44+ automated test cases
Coverage: 85%
Execution Time: < 10 seconds
```

---

## Deployment Architecture (Future)

```
┌─────────────────────────────────────────────────────────────────┐
│                      KUBERNETES CLUSTER                         │
│                                                                 │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │  Ingress (NGINX / Traefik)                               │  │
│  │  - TLS termination                                       │  │
│  │  - Rate limiting                                         │  │
│  └───────────────────┬──────────────────────────────────────┘  │
│                      │                                          │
│  ┌───────────────────▼──────────────────────────────────────┐  │
│  │  Service: slugification-v2                               │  │
│  │  Type: ClusterIP                                         │  │
│  │  Port: 8000                                              │  │
│  └───────────────────┬──────────────────────────────────────┘  │
│                      │                                          │
│         ┌────────────┼────────────┬─────────────┐              │
│         │            │            │             │              │
│  ┌──────▼─────┐ ┌───▼──────┐ ┌──▼───────┐ ┌───▼────────┐     │
│  │ Pod 1      │ │ Pod 2    │ │ Pod 3    │ │ Pod N      │     │
│  │ v2.0.0     │ │ v2.0.0   │ │ v2.0.0   │ │ v2.0.0     │     │
│  │ Ready ✓    │ │ Ready ✓  │ │ Ready ✓  │ │ Ready ✓    │     │
│  └────────────┘ └──────────┘ └──────────┘ └────────────┘     │
│                                                                 │
│  HPA (Horizontal Pod Autoscaler)                               │
│  - Min replicas: 3                                             │
│  - Max replicas: 20                                            │
│  - Target CPU: 70%                                             │
│  - Target Memory: 80%                                          │
└─────────────────────────────────────────────────────────────────┘

External Services:
- Redis Cluster (Idempotency, Cache)
- PostgreSQL (Slug Registry)
- Kafka (Event Bus)
```

---

**Architecture Documentation v1.0 - December 2025**
