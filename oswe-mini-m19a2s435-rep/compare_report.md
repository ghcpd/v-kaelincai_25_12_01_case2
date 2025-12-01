# Compare Report — Legacy vs V2

This report summarizes deterministic slug behavior and integration test outcomes.

## Summary
- Legacy (issue_project): Failing tests due to non-deterministic slug generation when ensure_unique=False.
- V2 (greenfield): Deterministic behavior implemented, idempotency support, outbox for asynchronous writes.

## Key metrics
- Determinism: V2 passes determinism tests (same input, same slug when ensure_unique=False).
- Idempotency: V2 guarantees idempotent writes when idempotency_key is provided.
- Outbox: V2 supports outbox push for non-idempotent unique writes.

## Rollout guidance
1. Shadow traffic: Route a fraction of requests through v2 with dual-write disabled initially.
2. Validation: Compare slugs for identical inputs, monitor errors and outbox processing.
3. Cutover: Promote V2 as read/write after verification; maintain a reconciliation job for 24-48h.
4. Rollback: Revert traffic and remove v2 from routing if major errors occur.

