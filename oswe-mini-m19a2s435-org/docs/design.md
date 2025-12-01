# Greenfield Design: Appointment Scheduling

## Background Reconstruction
From the repo, we found a minimal 'slugify' utility and tests that rely on deterministic behavior for deterministic slug generation. This suggests a consumer (potentially appointment scheduling or user-facing urls) relies on stable slugs.

Assumptions:
- Slugs are used in appointment URLs and must be stable unless explicitly requested to be unique.
- There is an external calendar component that must store events (we mock it here).

Uncertainties:
- Scale and performance targets.
- Existing DB schema for appointments.
- Side-effects and notification consumers that expect events.

## Key Requirements
- Deterministic slug generation (no random suffixes unless ensure_unique True)
- Idempotent APIs for create operations
- Reliable delivery to external calendar with retry/backoff
- Saga/outbox pattern to ensure consistent state across services
- Instrumentation (request/appointment IDs) and structured logging

## Architecture & Decomposition
- API Gateway (optional) -> Appointment Service (FastAPI)
- Slug Service (local library + external service option)
- Message Broker (e.g., Kafka or SQS) for events/outbox
- External Calendar Service
- Audit & Reconciliation Worker

ASCII Diagram

API Gateway
    |
    v
Appointment Service (create) --- DB (Postgres)
    |                              |
    v                              v
 Outbox table (DB)  -> Event Dispatcher -> Calendar Service
                        |                  |
                        v                  v
                  Notification Service     Audit & Reconciliation

## Key Interfaces / Schemas
- Create Appointment Request:
  - user_id: string (required)
  - start: iso8601 datetime (required)
  - end: iso8601 datetime (required)
  - title: string (required, 3-255 chars)
  - idempotency_key: optional string, 36 chars max

- Response: Appointment object as described in Shared/schemas.json

Field constraints: start < end, user_id must be a valid UUID or internal id, title length 3-255.

## Operational Patterns
- Idempotency: store idempotency_key -> resource id in DB with TTL
- Retry/backoff: exponential backoff with jitter up to a cap (10s)
- Circuit Breaker: track failures to external calendar, open after N failures per time window; short-circuit calls with 503
- Saga/Compensation: if downstream operation permanently fails, compensate by rolling back the local DB change and emitting an event
- Outbox: persist events in DB with a status and have a dispatcher that pops events and re-trys

## Migration & Dual Run
- Shadow traffic: mirror a percentage of live traffic to the new service to validate correctness
- Shadow writes: in progress, write to new DB and/or outbox, but continue primary in legacy DB
- Reconciliation: background job compares new DB vs. old DB on a daily/continuous basis
- Cutover: read-only data freeze window could be employed for final consistency; alternatively, use a two-phase consumer migration

## Observability & Tracing
- Logging: structured JSON logs including request_id, appointment_id, idempotency_key, status, error
- Metrics: create_attempts, create_success, calendar_failures, retry_count, outbox_drains
- Tracing: attach request_id to distributed traces

