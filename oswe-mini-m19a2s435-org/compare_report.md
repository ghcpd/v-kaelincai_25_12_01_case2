# Compare Report

This report summarizes differences between the legacy `issue_project` and the new greenfield implementation in `oswe-mini-m19a2s435-org`.

Metrics to collect:
- Determinism: deterministic slug behavior with/without ensure_unique
- Idempotency: requests with same idempotency_key should not duplicate
- Retries and backoff: measure retries for transient calendar errors
- Timeout propagation and circuit breaking: circuit breaker not yet implemented in prototype
- Saga-based compensation: ensure that partial failures are compensated and DB state is consistent

p50/p95 latency: measure during load test (TBD)
Errors/Retries: collect via logs

Rollout guidance:
- Deploy new service shadowed to production for traffic validation
- Run dual-writes to DB / mirrored outbox
- Validate consistency using reconciliation job
- Cutover when success-rate and latency SLO are met
