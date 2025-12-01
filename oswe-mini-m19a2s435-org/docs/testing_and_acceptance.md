# Testing & Acceptance

## Test Cases (Integration)

1) Deterministic Slugging
- Target issue: Non-deterministic slug generation
- Preconditions: sample names loaded
- Steps: call batch_slugify twice with ensure_unique=False
- Expected: identical outputs
- Observability: log messages with slug; metrics: 0 duplicates

2) Idempotent Create
- Target issue: duplicate appointment creation
- Preconditions: Calendar service mocked to accept
- Steps: POST create appointment twice with same idempotency_key
- Expected: single appointment persisted; second call returns same id
- Observability: check DB, logs showing idempotency handling

3) Retry & Backoff
- Target issue: transient calendar errors
- Preconditions: calendar_client.fail_first_n = 1
- Steps: POST create appointment
- Expected: eventual success | retries > 0
- Observability: calendar_client._calls; metrics: retry_count

4) Timeout & Circuit Breaker
- Target issue: repeated timeouts open circuit
- Preconditions: calendar_client.timeout_first_n >= 3
- Steps: POST create appointment
- Expected: appointment status marked ‘calendar_failed’, outbox contains item
- Observability: logs; circuit breaker metrics (for demo we check status)

5) Saga Compensation on Permanent Failure
- Target issue: partial external failure causing inconsistent state
- Preconditions: calendar_client.fail_permanent = True
- Steps: POST create appointment, call outbox/compensate
- Expected: DB cleaned up; outbox cleared
- Observability: DB length, outbox length, logs

## Acceptance Criteria (SLO)
- Functionality: Slugs deterministic (100%) unless ensure_unique True
- Idempotency: Duplicate create with same key returns same appointment & no duplicates (100%)
- Reliability: Retries result in success for transient errors 95% of time
- Timeout behavior: For repeated transient timeouts, the service marks failed and triggers compensation; no more than 0.1% of operations leave inconsistent state
- Observability: Each request emits a structured log including request_id and appointment_id

## Observability Assertions
- Logs include request_id, appointment_id, idempotency_key
- Metrics include: create_requests_total, create_success_total, calendar_failure_total, retries_total, outbox_size

