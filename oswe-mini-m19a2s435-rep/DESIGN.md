# Greenfield Design — v2 Slug Service

## 1. Clarifications & Missing Data

Assumptions:
- Slugs are used as appointment identifiers or keys in storage and caches.
- API usage pattern: bulk slugification (batch), single name-to-slug, varying ensure_unique flag.
- No single global DB available in demo; persistent store is JSON file for simulation. Production would use RDBMS/NoSQL.

Missing Data / Questions:
- Traffic volume & QPS to size services and caches.
- Data retention rules & uniqueness constraints in downstream systems.
- Are slugs used as primary keys (unique constraints) in DB tables?
- Are there existing idempotency keys used by clients (e.g., client-provided request IDs)?
- Multi-region active-active requirements.

Collection Checklist (what to gather from legacy system):
- Source code and tests (complete) [DONE]
- Logs (structured logs, request IDs, errors)
- Traces / timings (p50/p95 tail latencies)
- DB snapshots of slug table to check duplicates
- Traffic sample (e.g., last 1 hour of requests)
- Cache hit/miss rates and downstream failure rates
- Production monitoring and alerts


## 2. Background Reconstruction

Context inferred from available code:
- The system exposes a function to convert names into URL-friendly slugs.
- The legacy module appended a random UUID suffix always, which breaks determinism and idempotency.
- Tests fail where determinism is expected — this implies downstream systems expect stable IDs for same name.

Core flows:
- Single slug generation (deterministic when ensure_unique=False)
- Unique slug generation when ensure_unique=True
- Batch slugification across collections

Boundaries:
- Service is stateless aside from optional persistence for idempotency and an outbox for asynchronous events.
- Responsibilities: deterministic slug behavior, idempotency, consistent API contract

Dependencies:
- Persistent store for idempotent writes
- Background processor to flush outbox events into downstream systems

Uncertainties:
- How uniqueness should be managed for collisions (e.g., name collisions across users)
- Whether slugs must be globally unique or per-scope (tenant, user)


## 3. Current-State Scan & Root Cause Analysis

| Category       | Symptom                                   | Likely Root Cause                                 | Evidence / Needed Evidence |
|----------------|-------------------------------------------|---------------------------------------------------|----------------------------|
| Functionality  | Deterministic behavior fails               | Random suffix appended unconditionally             | `randomizer.py` code, failing tests |
| Reliability    | Flaky test failures, IDs change on retry   | Missing idempotency and persistence               | `KNOWN_ISSUE.md`, tests |
| Performance    | Not observed in sample (low volume)        | N/A (no trace evidence)                           | Traffic patterns needed    |
| Security       | No obvious security issues                 | Not assessed (no auth)                            | Auth requirements missing  |
| Maintainability| Hard to reason about deterministic behavior| Mixing randomization with deterministic flag      | Code review `slugify_name`  |
| Cost           | Not meaningful (demo)                      | N/A                                               | N/A                        |

High-priority issues + hypotheses and validation:
1) Determinism
- Hypothesis: `slugify_name` intentionally appends suffix even when it's not requested, causing different results.
- Validation: Fix code (one-line change) or add tests; run tests — they should pass.

2) Idempotency & partial writes
- Hypothesis: Unique slug writes require persistence and idempotency keys to maintain stable mapping
- Validation: Add idempotency key behavior in store; rerun tests for repeated writes.

3) Outbox / eventual consistency
- Hypothesis: Non-idempotent unique writes should post an event (outbox) so downstream records can consume asynchronously.
- Validation: Confirm outbox events appear and reconciliation job can reconcile.


## 4. Greenfield Replacement: Architecture & Data Flow

Goals:
- Deterministic slugs by default
- Unique slug support with idempotency
- Resilient writes with retries, backoff, timeouts, and circuit breakers
- Outbox or Saga-like compensation for async workflows

Service decomposition / responsibilities:
- API layer (FastAPI) — handles request validation, request IDs, and transforms calls to the domain
- Domain (slugifier) — deterministic generation and unique strategy
- Persistence (store) — idempotent writes and outbox
- Background processor (outbox consumer) — persist final state in downstream DBs or send messages
- Observability — structured logs, metrics, and tracing

ASCII Architecture Diagram:

Client -> API (FastAPI)
          |-- deterministic path (ensure_unique=False) -> return base slug
          |-- unique path (ensure_unique=True) -> if idempotency_key present:
                 check store.get_slug(key) -> if present return -> else create slug -> store.set_slug(key)
              else: generate slug -> store.add_to_outbox(event)

Outbox -> background process -> downstream writes (DB or message bus)


Key Interfaces / Schemas:
- POST /slugify
  - Request:
    {
      "name": "string",  # required
      "ensure_unique": bool (false),
      "idempotency_key": "string (optional)"
    }

  - Response:
    {
      "slug": "string",
      "request_id": "uuid"
    }

Field constraints:
- name: max length 256, must have at least one non-whitespace char
- ensure_unique: boolean
- idempotency_key: optional alpha-numeric, length < 64

Idempotency & retries:
- Clients should provide `idempotency_key` for unique writes.
- Server should store slug for idempotency_key and reuse on replay.
- Client should implement exponential backoff and retry when seeing transient 5xx.

Circuit breaker/timeouts:
- Circuit breaker: trips after N consecutive 5xx errors; returns 503 to clients until reset.
- Timeout: client requests with short timeouts; server should return 504 when downstream DB is slow

Compensation & Saga:
- For unique writes without idempotency, push an outbox event and have a background processor perform final writes or rollbacks.
- For partially committed transactions, use compensating actions or create tombstone records to mark collisions.


## 5. Migration & Parallel Run Strategy

Practical rollout with no DB schema changes:
1. Shadowing: Deploy v2 and duplicate read-only traffic to it; don't use dual-write yet.
2. Validation: Compare slugs between v1 and v2; no changes to production behavior yet.
3. Dual-read: Serve read operations from v2 first; fall back to v1 for mismatched results until reconciliation job fixes differences.
4. Dual-write (write-through): Write to v1 for backwards compatibility, also to v2; monitor outbox and idempotency conflicts.
5. Cutover: Switch write routing to v2 once confidence > 99.9% and reconciliation completes.
6. Rollback: Reconfigure routing; keep both systems running while v1 is gradually decommissioned.

Backfill & Reconciliation:
- Run a job that reads DB rows and re-creates deterministic slugs if needed, or maps old slugs to deterministic ones with migration records.
- Use reconciliation to find duplicates and handle with manual interventions or automated compensation.

Rollback paths:
- Revert service routing or remove v2 from load balancers.
- Clear outbox writes if they should not be processed or are idempotent (use unique keys to prevent duplicates).


## 6. Testing & Acceptance Tests (dynamic)

Test cases are implemented under `tests/` and `data/test_data.json`. Key scenarios: deterministic slugs; batch consistency; idempotency; retry/backoff; outbox; uniqueness collisions.

At least 5 integration tests are present:
1) Determinism (ensure_unique=False) — expected stable slug for same input.
2) Batch consistency — same mapping across runs for a fixed input set.
3) Idempotency key reuse — same slug for same idempotency_key.
4) Retry/backoff simulation — transient store failures but final success due to client retry and idempotency.
5) Outbox push and processing — unique slug without idempotency goes to outbox for processing.

Acceptance Criteria (examples):
- Given: name="Hello World", ensure_unique=False
  When: two POST requests
  Then: both responses contain same slug

- SLO/SLA: 99.9% requests succeed within 100ms p50 and 500ms p95 under production load (tunable with monitoring).


## Observability & Logging

Structured log format (JSON):
- ts, level, msg, request_id, idempotency_key (masked), name (masked if sensitive), slug
- Request IDs are unique per incoming request; all logs include request_id

Masking: For fields flagged as sensitive (e.g., PII), ensure masked values or truncation.


## Reconciliation & Audit

- The outbox is used to deliver unique slugs; an audit job compares store snapshots and outbox events; any discrepancies are surfaced and corrected.
- Keep a reconciliation report of mapping from old slug->new slug and vice versa.


## Files & Scripts Delivered
- src/v2_slug_service — service implementation
- data/test_data.json — canonical cases
- tests/ — integration tests
- setup.sh / run_tests.sh / run_all.sh / run_all.ps1 — scripts to prepare and run tests
- results/ — artifacts produced after running tests
- compare_report.md — high-level comparison and rollout guidance

