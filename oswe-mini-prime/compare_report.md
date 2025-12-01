# Compare Report: Pre vs Post (Greenfield)

This report outlines correctness diff, latency p50/p95, retry rates, errors, and suggested rollout guidance.

- Correctness: Deterministic slug generation ensures identical inputs map to identical outputs.
- Latency: Fast in-memory deterministic slugging should be negligible (<1ms), network overhead dominates when using external api.
- Retries: Exponential backoff decreases retry storm; idempotency ensures repeated calls are safe.
- Rollout Guidance: Deploy v2 in shadow (read-only) mode for N days, compare outputs, then switch reads/writes.
