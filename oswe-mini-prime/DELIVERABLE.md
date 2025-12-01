# Greenfield Replacement Design & Analysis (Slug Service)

This document contains an architecture and delivery plan for a greenfield replacement of the legacy `flaky_service` slug generation, tailored for appointment-like IDs.

## 1. Clarification & Data Collection

Missing data / assumptions

- Missing: exact downstream schemas that use slugs (e.g., DB tables, field constraints).
- Missing: scale (throughput per second), expected QPS, and latency SLOs.
- Missing: storage: where slug to object mapping is persisted (DB table? events?)
- Missing: whether slugs are public identifiers (URL-safe) or internal.

Assumptions

- Slugs are used as friendly deterministic identifiers for appointments.
- Deterministic mapping important for caches, indexing and referencing.
- Duplicate names may exist; `ensure_unique` expects unique suffix when provided.
- We will support idempotency keys for client requests.

Collection checklist (recommended)

- Code: all service code, 3rd party libs, tests, and CI config.
- Logs: sample logs at debug level and structured JSON logs.
- Traffic: synthetic traffic showing duplicate names & retry storms.
- DB snapshots: current slug->object tables (if any) to validate collisions.
- Test Commands: Unit and integration tests, CI commands.

---

## 2. Background Reconstruction (Model Output)

From `issue_project` demo: `slugify_name` generates slugs by replacing non-alphanumeric characters with `-` and lowercasing. However, due to a bug, the function appended a 8-char random UUID suffix, even when `ensure_unique=False`, making the output non-deterministic.

Business context & core flow (inferred):

- Primary business intent: generate stable slugs for appointments, names or resources that can be persisted or used as keys.
- Core flows:
  - Create slug for an appointment or resource.
  - Optionally ensure uniqueness (create slug with a suffix).
  - Clients batch requests: duplicates should map to deterministic slugs when uniqueness not requested.

Dependencies and boundaries:

- Input clients (UI or API) use slug service to generate stable IDs.
- Downstream DB stores slug + metadata.
- ID uniqueness must be enforced if requested, or via DB constraints.

Uncertainties

- Where slugs are stored and how duplicates are handled at DB level.
- Expectations on slug length/char set vs. URLs.
- Performance and availability SLO (QPS and latency constraints).

---

## 3. Current State Scan & Root-Cause Analysis

| Category | Symptom | Likely Root Cause | Evidence / Needed Evidence |
|---|---|---|---|
| Functionality | Non-deterministic slugs when `ensure_unique=False` | Bug: random suffix appended unconditionally in `slugify_name` | Code review: `randomizer.py` shows unconditional suffix; failing tests (KNOWN_ISSUE.md) show breakage |
| Performance | N/A in demo | No heavy patterns; but if app used in high QPS, current implementation is in-memory; no caches | Need production traffic patterns and CPU measurements |
| Reliability | Flaky downstream calls due to inconsistent IDs (cache misses, duplicates) | Non-deterministic IDs cause duplicate records and inconsistent cache references | Test failure evidence + downstream cache miss traces (need logs) |
| Security | N/A (no sensitive data), but logs lacking request IDs or field masking | No structured logging schema in demo | Review of logs; none present in demo repo. |
| Maintainability | Small module with test coverage; bug indicates insufficient tests for determinism | One-liner bug introduced intentionally; tests exist but show bug| Test coverage is limited to deterministic behavior, not idempotency or fallback.| 
| Cost | N/A in demo | Unnecessary random suffixes cause duplicate DB records and retries | Need metrics: DB costs and duplication rates |

High Priority Issues

1) Deterministic failure (Functionality): The highest priority is fixing deterministic slug semantics because it breaks caches and data identity.
2) Lack of idempotency & retries at client layer: Without idempotency, duplicate operations can lead to duplicate records.

Hypothesis & Validation

- Hypothesis: The random suffix results in duplicate records and cache misses; validation: Reproduce by generating slugs twice for same input and inspect DB log entries.
- Hypothesis: Non-deterministic outputs cause higher error rates when clients assume deterministic slugs; validation: correlate retries and DB inserts in logs.

Fix path

- Fix: Make `slugify_name` return deterministic slug by default; append suffix only when ensure_unique=True.
- Implement idempotency keys in the service to return the same slug for repeated requests.
- Add outbox events so downstream systems (DB) can process inserts asynchronously and idempotently.

---

## 4. Greenfield Replacement: Design

Key design goals

- Deterministic default behavior to preserve stability.
- Idempotent request handling using idempotency keys.
- Optional uniqueness guaranteed by unique suffix and DB constraints.
- Graceful handling of transient downstream errors using retry/backoff and circuit breakers.
- Outbox for transactional eventing and compensating actions (Saga) for rollbacks.

Service decomposition

- API Layer (HTTP): Expose `POST /v1/slug` and `POST /v1/slug/batch`.
- Business Service: Deterministic slug generation.
- Idempotency Store: Key-value mapping idempotency_key -> slug record.
- Unique Resolver: If ensure_unique true, support suffix generation with a persistent sequence, or use a hashed-suffix + timestamp scheme.
- Outbox/Event Bus: Persist events (slug_created) for downstream sync.
- Audit & Reconciliation Worker: Convergence job that ensures DB consistency.

Unified state machine (for resource creation)

- INIT -> REQUEST_RECEIVED -> SLUG_CREATED -> OUTBOX_EVENT_PUSHED -> DB_WRITE_SUCCESS -> COMPLETED
- In case of DB failure: COMPENSATING_ACTION -> RETRY -> (DB_WRITE_SUCCESS or ROLLBACK)

Idempotency & Retry Strategies

- Idempotency key: Client-provided key or request-id. The service stores creation record and responds the same for repeated attempts.
- Retries: Client-side retry with exponential backoff (e.g., 100ms, 200ms, 400ms) and server-side idempotent handlers.
- Circuit breaker: On repeated transient failures with a rolling error rate > 50% for N requests, open circuit to fail-fast.

Sagas / Compensation

- For operations that require DB writes across systems, use a Saga pattern or transactional outbox + eventual processing to ensure consistent writes.
- If downstream DB write fails and cannot be retried (irrecoverable), the outbox can mark event as failed and notify a reconciliation worker.

Data Flow (ASCII)

Client -> API (POST /slug) -> Idempotency check -> Slug generation -> Persist outbox event -> Acknowledge -> Event Dispatcher -> DB worker consumes outbox -> DB write -> Success/Retry/Compensate

Sequence diagram:

Client -> API: POST /slug {name, idempotency_key}
API -> IdempotencyStore: GET idempotency_key
API -> SlugService: compute deterministic slug
API -> Outbox: persist event (slug_created)
API -> Response: {slug, request_id}
Event Dispatcher -> DB: write slug mapping
DB -> Dispatcher: success

Interfaces & Schemas

POST /v1/slug
Request body:
{
  "name": "string", (<= 256 chars, sanitized)
  "ensure_unique": bool, (optional)
  "idempotency_key": "string" (optional)
}
Response:
{
  "slug": "string", (<= 128 chars, url-safe)
  "name": "string",
  "request_id": "uuid",
}

Validation:
- name: must be non-empty, max 256 characters.
- ensure_unique: default false.
- idempotency_key: optional 128 char string.

---

## 5. Migration & Parallel Run Plan

Phases

- Shadow mode: v2 deployed as sidecar in shadow mode (no writes, only read/compare) to receive a copy of the traffic. Collect mapping differences.
- Compare: Run daily diffs between existing slug outputs and v2 outputs; check collisions, duplicates, and data. Use reconciliation jobs for non-determinism.
- Dual-write (safe): Both systems write slug->object records; v2 writes with new schema while v1 continues to serve.
- Read migration: Update new read paths to prefer v2 if mappings match; if differences found, hold back.
- Cutover: Switch traffic to v2; monitor metrics; rollback plan ready to flip to v1.

Backfill & Rollback

- Backfill: For existing records, produce slugs in v2 and reconcile; store v2 slug in column `slug_v2` while preserving `slug_v1` for fallback.
- Rollback: Keep v1 running; if issues found, flip back reads/writes to v1 and quarantine outbox if needed.

---

## 6. Testing & Acceptance

Essential tests

1) Deterministic slug creation
- Preconditions: name provided
- Steps: call slugify twice with ensure_unique=False
- Expected: identical slugs
- Observability: logs show identical request_id and hash

2) Batch stability
- Preconditions: list of names with duplicates
- Steps: call batch; call again
- Expected: same mapping
- Observability: outbox contains events once per name if not unique

3) Idempotency with unique suffix
- Preconditions: ensure_unique=True, idempotency_key provided
- Steps: call twice with same idempotency key
- Expected: identical slugs
- Observability: idempotency store consulted; no new outbox events on second call

4) Retry with backoff on transient error
- Preconditions: mock failure for first attempt
- Steps: client retries with backoff
- Expected: eventual success and no duplicate DB writes due to idempotency
- Observability: retry counts reported metric

5) Timeout propagation & circuit breaker
- Preconditions: delayed downstream write
- Steps: exceed timeout threshold
- Expected: client receives timeout; circuit opens after high error rate
- Observability: metrics: circuit opens, requests fail-fast

Acceptance criteria (given/when/then)
- Given: Deterministic input names and the service running with default config
- When: The same name is slugified multiple times with ensure_unique=false
- Then: The returned slug must match (100% success), p50 latency < 50ms for in-memory op, p95 < 200ms, 0% incorrect collisions for existing DB (if known dataset).

SLOs & SLAs (example)
- Availability: 99.95% for slug API
- Latency: p95 < 200ms
- Idempotency correctness: 100% for consistent idempotency keys

---

## 7. Observability & Logging

Structured logging schema (JSON):
{
  "timestamp": "ISO8601",
  "service": "sluggify-service",
  "level": "INFO|ERROR",
  "request_id": "uuid",
  "idempotency_key": "string|null",
  "name": "string",
  "slug": "string|null",
  "event": "slug_created|outbox_persisted|db_write_success|db_write_fail",
  "duration_ms": 12.3,
  "retry_count": 0
}

Sensitive Data Handling: Do not include PII fields like `email`, `phone`; mask if present.

---

## 8. Implementation Plans & Scripts

- Implement a FastAPI service with the `SlugService` as described above.
- Use either a persistent datastore for idempotency/outbox (e.g., Redis + Kafka) or a single DB table with unique constraints.
- Build acceptance tests: the test suite in `tests/` covers deterministic, idempotency, retry/backoff, and timeout.

---

## 9. Provided Artifacts

- `src/` implementation of `SlugService` with deterministic behavior, idempotency, and in-memory outbox.
- `tests/` includes 6 tests covering deterministic behavior, batch stability, idempotency, retry/backoff simulation, timeout behavior and outbox events.
- `data/test_data.json` with sample inputs.
- `run_tests.sh` and `setup.sh` to install dependencies and run tests.
- `compare_report.md` with short rollout guidance and metrics.

---

## 10. Next Steps & Recommendations

- Integrate persistence for idempotency, outbox, and canonical mapping.
- Add schema validations and DB migration scripts for slug fields.
- Add real HTTP/GRPC interface with appropriate headers and tracing.
- Add more telemetry: counters for retries, idempotency hits, circuit breaker opens, collisions.
- Add E2E backfill & reconciliation tool to migrate existing data to the new deterministic scheme.


---

Files created: one-click test harness/commands and test artifacts are included in the repo under `oswe-mini-prime`.

