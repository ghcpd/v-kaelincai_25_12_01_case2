# Raptor Secondary (Greenfield Replacement)

## 4. New System Design (Greenfield Replacement)

### 4.1 Capability Boundaries & Services
- **API Gateway**: AuthN/Z, rate limiting, request ID injection, circuit breaking.
- **Appointment Service (`appointments-v2`)**: Owns appointment lifecycle & state machine; orchestrates slug creation and persistence.
- **Slug Service (`slugifier-v2`)**: Deterministic slug generation with optional uniqueness, idempotency keys, and collision handling.
- **Idempotency Service**: Stores idempotency keys → response for at-least-once clients; TTL + purge.
- **Outbox/Events Service**: Transactional outbox for emitting domain events (e.g., `AppointmentCreated`) to Kafka/SNS.
- **Audit/Reconciliation**: Periodic jobs to reconcile appointments vs slugs and outbox delivery.

```
[Client]
   |
   v
[API Gateway]--(idempotency key)-->
   |                               \
   v                                v
[appointments-v2] ------ RPC ----> [slugifier-v2]
   |                                   |
   | (Tx)                              | (idempotent slug gen)
   v                                   v
[DB: appointments]              [DB: slugs/idempotency]
   |
   v
[Outbox] -> [Event Bus] -> [Downstream Consumers]
```

### 4.2 Unified State Machine (Appointment Lifecycle)
```
INIT
  |  (Create request validated; idempotency key recorded)
  v
SLUG_REQUESTED
  |  (Slug RPC success)                | (timeout/circuit-open)
  v                                     v
SLUG_ASSIGNED                       SLUG_RETRY_PENDING
  | (Tx commit; outbox write)          | (backoff, max attempts)
  v                                     |-->(exhausted)-> FAILED_SLUG
PERSISTED
  | (event dispatched)
  v
IN_PROGRESS
  | (business workflow)
  v
SUCCESS / FAILURE
```
- **Crash points**: RPC timeout, duplicate requests, DB deadlocks, outbox publish failure.
- **Recovery**: Idempotency lookup; retries with exponential backoff; circuit breaker to protect slug service; DLQ for outbox failures.

### 4.3 Resilience Strategies
- **Idempotency**: Required header `Idempotency-Key`; persisted with request body hash + response snapshot.
- **Retry & Backoff**: `slugifier-v2` RPC calls use exponential backoff (`base=200ms`, `factor=2`, `jitter`), max 5 attempts.
- **Timeouts**: Client → Gateway (2s), Gateway → appointments (1.5s), appointments → slugifier (500ms). Timeouts propagate; include `x-deadline-ms` header.
- **Circuit Breaker**: Open after 5 failures/rolling 30s; half-open probes; fallback to deterministic slug w/o uniqueness (configurable) + raise event for ops.
- **Compensation / Saga**: If appointment creation fails after slug assignment, a compensating action releases the slug (marks unused) via outbox event `SlugReleased`.
- **Transactional Outbox**: Append to outbox table in same transaction as appointment record; background dispatcher publishes to event bus with at-least-once semantics.

### 4.4 Interfaces & Schemas (JSON)

**POST /api/v2/appointments**
```json
{
  "idempotency_key": "uuid-v4-required",
  "client_request_id": "opaque-string",
  "patient_name": "John Doe",
  "provider_id": "prov_123",
  "scheduled_start": "2025-12-01T10:00:00Z",
  "ensure_unique_slug": false
}
```
Constraints:
- `idempotency_key`: non-empty, max 64 chars.
- `patient_name`: max 255 chars; will be masked in logs.
- `scheduled_start`: ISO 8601 UTC.

**Response 201**
```json
{
  "appointment_id": "appt_01HH...",
  "slug": "john-doe",
  "state": "PERSISTED",
  "request_id": "req-...",
  "created_at": "2025-12-01T09:59:00Z"
}
```

**RPC: slugifier-v2.GenerateSlug**
```json
{
  "idempotency_key": "uuid-v4",
  "name": "John Doe",
  "ensure_unique": false,
  "collision_strategy": "suffix|reject|hash"
}
```
**Response**
```json
{
  "slug": "john-doe",
  "collision": false,
  "request_id": "slug-...",
  "version": 1
}
```

### 4.5 Data Model (Illustrative)
- `slugs` table: `slug_pk`, `base_slug`, `version`, `owner_type`, `owner_id`, `status (ASSIGNED|RELEASED)`, `idempotency_key`, `created_at`.
- `appointments` table: `appointment_pk`, `slug_pk`, `state`, `idempotency_key`, `payload_hash`, timestamps.
- `outbox` table: `event_id`, `aggregate_type`, `aggregate_id`, `event_type`, `payload`, `status`, `created_at`, `visible_at`.

### 4.6 Migration & Parallel Run
- **Read path**: `v1` (legacy) remains for existing clients; `v2` behind feature flag.
- **Write path**: Dual-write during transition: appointments created via `v2` write to new tables and optionally mirror slugs to legacy store (via adapter).
- **Backfill**: One-time job to regenerate deterministic slugs for existing records; reconcile duplicates; record mapping.
- **Shadow traffic**: Mirror a slice of production requests to `slugifier-v2` in shadow mode; compare outputs vs legacy; store diffs.
- **Rollback**: Feature flag to route traffic back to `v1`; data migration scripts to mark `v2` slugs as released if needed.

### 4.7 Observability & Logging Schema
- **Structured log fields**: `timestamp`, `level`, `logger`, `request_id`, `idempotency_key`, `client_request_id`, `operation`, `duration_ms`, `attempt`, `slug`, `slug_base`, `ensure_unique`, `collision`, `status`, `error_code`, `error_message`.
- **Masking**: `patient_name` → hashed or redacted before logging; no raw PII.
- **Metrics**: `slug.generate.success_count`, `slug.generate.failure_count`, `slug.generate.retry_count`, `slug.generate.duration_ms` (histogram), circuit breaker state, idempotency cache hit rate.

## 5. How to Run
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q
# or
python run_tests.py
```
Outputs:
- Logs: `logs/log_post.txt` (JSONL)
- Results: `results/results_post.json`

