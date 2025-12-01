# oswe-mini-m19a2s435-org

Greenfield replacement focusing on appointment scheduling with robust idempotency, retry/backoff, circuit-breaking, and outbox/Saga compensation patterns.

Structure:
- src/ - new microservice code
- mocks/ - external service mocks (calendar, notification)
- data/ - canonical test data
- tests/ - integration and unit tests
- logs/, results/ - artifacts
- Shared/ - shared schemas and utils

Run:
- Setup: `./setup.sh`
- Run tests: `./run_tests.sh`
- Run all: `./run_all.sh`

See `compare_report.md` for guidance on rollout and validation metrics.
