# OSWE Mini Prime - Slug Service (Greenfield replacement)

This repository contains a greenfield replacement for a legacy slug generation service. It demonstrates deterministic slug generation, idempotency, outbox eventing, and mock endpoints to validate retry/backoff/timeouts.

Quick start

PowerShell:

```ps1
# Install dependencies
./setup.sh

# Run tests
./run_tests.sh
```

Project Layout

- src/: service implementation
- mocks/: mock API v2 endpoints (immediate, delayed, error yielding)
- tests/: integration tests
- data/: test inputs
- results/: outputs after running tests
- logs/: sample logs

Design Summary

- Deterministic slugs by default using `slugify_basic`.
- `ensure_unique=True` appends deterministic suffix based on SHA1 hash and low-entropy timestamp bits.
- Idempotency supported via `idempotency_key` mapping.
- In-memory outbox for drafting an event-driven integration.

Limitations: This is a demo; production should use persistent stores, distributed locks, and robust outbox mechanisms.
