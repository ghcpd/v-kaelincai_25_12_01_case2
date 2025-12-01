# Compare Report (Legacy vs Target)

## 3.1 Clarification & Data Collection

### Missing Data / Assumptions
1. **Business domain & SLA**: Not provided; assume slug service backs identifiers for entities (e.g., appointments, articles) with deterministic slugs when uniqueness not requested.
2. **Traffic patterns & scale**: Unknown. Assume bursts and concurrent calls; design for idempotency and horizontal scaling.
3. **Persistence**: Legacy is stateless; assume future uniqueness may require persistence or external registry.
4. **Security**: No auth in legacy; assume service will live behind API gateway with mTLS or token-based auth.
5. **PII handling**: Input may contain sensitive names; logs must mask sensitive fields and include request IDs.
6. **Versioning**: No explicit versioning; new design will expose `/api/v2` with explicit versioning and compatibility strategy.

### Collection Checklist
- Source code (legacy) ✔️
- Unit/integration tests (legacy) ✔️ `pytest` failures captured
- Sample traffic / inputs ✔️ `data/sample_names.json`
- Logs / trace IDs ❌ (none)
- Monitoring / metrics ❌ (none)
- DB schema/snapshots ❌ (not applicable yet)
- Deployment topology ❌ (not provided)

## 3.2 Background Reconstruction
- **Core capability**: Convert arbitrary names to URL-safe slugs.
- **Intended behavior**:
  - Deterministic slug when `ensure_unique=False` (idempotent mapping).
  - Unique slug when `ensure_unique=True` (suffix appended).
- **Boundaries**:
  - Input validation (lowercase, alphanumeric, `-`)
  - Optional uniqueness via random suffix; no persistence or collision checks.
- **Dependencies**: Standard library only (regex, uuid).
- **Downstream consumers**: Likely caches/DB keys or API clients relying on stability.
- **Uncertainties**: How collisions handled, how duplicates are reconciled, lifecycle of slug vs source entity.

## 3.3 Current-State Scan & Root-Cause Analysis

| Category | Symptom | Likely Root Cause | Evidence / Needed Evidence |
| --- | --- | --- | --- |
| Functionality | Same input yields different slug when `ensure_unique=False` | Random UUID appended unconditionally in `slugify_name` | Failing pytest: `test_slugify_name_is_deterministic_when_not_ensuring_unique` |
| Functionality | Batch slugs differ across invocations for same list | Same bug propagates via `batch_slugify` | Failing pytest: `test_batch_slugify_consistent_across_calls` |
| Reliability | Flaky identifiers cause duplicates/cache misses | Non-idempotent slug generation | Test failures; need production error logs, duplicate records |
| Maintainability | No logging, observability, or schema contracts | Legacy demo lacks structured logging, API surface | Code inspection; missing instrumentation |
| Security | Potential PII leakage in logs | No masking strategy defined | N/A (no logs). Define logging schema with masking |
| Cost | Rework due to non-deterministic IDs | Flaky behavior triggers retries/duplications | Hypothetical; need operational metrics |

### High-Priority Issue Hypothesis Chains
1. **Non-deterministic slug on idempotent path** → cache misses/duplicate DB keys → increased latency/retries. **Validation**: instrument slug service with request IDs; run repeated calls; assert stable slugs when `ensure_unique=False`.
2. **Lack of idempotency key & state machine** → duplicate processing on retries → inconsistent state. **Validation**: simulate retries with same idempotency key; verify single effect.

### Fix Paths (Legacy Insight)
- Guard suffix generation behind `ensure_unique=True`.
- Introduce idempotency keys and deterministic hashing for core slug; optional suffix with collision-resistant strategy.
- Add structured logging with request/slug IDs, masking input.

## 3.4 Target-State Snapshot (See `raptor-secondary/README.md`)
 - **Services**: `appointments-v2`, `slugifier-v2`, idempotency store, transactional outbox.
 - **State machine**: `INIT → SLUG_REQUESTED → SLUG_ASSIGNED → PERSISTED → IN_PROGRESS → SUCCESS/FAILURE` with compensation on failure.
 - **Resilience**: Idempotency keys, retries with backoff, 500ms RPC timeout, circuit breaker, compensation (`SlugReleased`).
 - **Observability**: JSON logs with masked PII; metrics for success/failure/retry, circuit state.

## 3.5 Testing & Acceptance

### Integration Test Matrix
| Scenario | Target Issue | Preconditions/Data | Steps | Expected Outcome | Observability Assertions |
| --- | --- | --- | --- | --- | --- |
| Idempotent base slug | Flaky non-determinism | `ensure_unique=false`, `name=Hello World`, idempotency key | Call create twice with same key | Same slug both calls | `event=appointment_created` then `event=idempotency_hit` in logs |
| Unique suffix | Uniqueness correctness | `ensure_unique=true` | Create appointment | Slug matches `^hello-world-[0-9a-f]{8}$` | Log includes `ensure_unique=true` |
| Retry with backoff | Transient failures | `simulate.failures_before_success=1` | Create appointment | Succeeds after retry | Logs include `slugify_failed` with attempt count; final success |
| Timeout & circuit breaker | Downstream slowness | `simulate.delay_ms=600`, timeout=200ms | Call twice | 1st: `TimeoutError`; 2nd: `CircuitOpenError` | Logs include timeout events; circuit opens |
| Compensation/Saga | Partial failure | `force_downstream_failure=true` | Create appointment | Appointment `FAILED`; slug released | Logs include `compensated`; `slug_status=RELEASED` |

### Acceptance Criteria (Given-When-Then)
1. **Idempotency**: Given a prior successful creation with key `K`, when the same request is retried, then the service returns the original slug and logs `idempotency_hit`.
2. **Retry/Backoff**: Given the slugifier fails transiently once, when creation is invoked, then the service retries with backoff (<1s total) and succeeds with the expected slug.
3. **Timeout/Circuit**: Given the slugifier exceeds 200ms, when creation is invoked twice in quick succession, then the first call times out and the second is rejected by the circuit breaker.
4. **Compensation**: Given downstream persistence fails, when the saga detects failure, then the slug is released and a `SlugReleased` (compensated) event is logged/emitted.
5. **Healthy Path**: Given valid input and available dependencies, when creation is invoked, then the service responds within 500ms p95 with a deterministic slug.

### Coverage Notes
- **Idempotency**: Covered by `idempotent_base_slug` test.
- **Retry/Backoff**: Covered by `retry_backoff` test.
- **Timeout/Circuit Breaking**: Covered by `timeout_circuit_breaker` test.
- **Compensation/Saga/Outbox**: Covered by `compensation_saga` test (outbox simulated via logs).
- **Audit/Reconciliation**: Out of scope for code but planned via `slug_status` inspection; add reconciliation job to cross-check `appointments` vs `slugs`.
- **Healthy Path**: Covered implicitly by `idempotent_base_slug` and `unique_suffix` tests.

### One-Click Fixture
- **Legacy (pre)**: `Shared/run_all.sh` (runs `issue_project` tests; produces `Shared/results/results_pre.json`).
- **New (post)**: `run_tests.py` or `run_tests.sh` (produces `results/results_post.json` and `logs/log_post.txt`).
- **Aggregates**: `Shared/results/aggregated_metrics.json` summarises pre/post exits.

