# v2 Slug Service — Greenfield Replacement

This repository contains a small FastAPI service demonstrating the replacement of a flaky slug generator with a deterministic service featuring idempotency, outbox, and structured logging.

## Run
PowerShell:

    ./run_tests.ps1

Bash:

    ./run_tests.sh

## Structure
- src/v2_slug_service — service code
- data/test_data.json — canonical input cases
- tests/ — integration tests using TestClient
- logs/ — sample logs
- results/ — test results

## Acceptance Criteria
See `compare_report.md` for rollout guidance. Tests validate deterministic behavior, idempotency, and outbox semantics.
