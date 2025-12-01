# Analysis & Assumptions

## Missing Data / Assumptions

Important missing artifacts and assumptions to validate before production rollout:
- Traffic profile: TPS, bursts, and concurrency (assume moderate 50 TPS peak)
- Database schema: appointment table schema, unique constraints
- External calendar contract: idempotency, response codes, retry guidance
- Existing integrations: notification systems, authentication/authorization, event consumers
- Observability: logs, traces, metrics (SLOs for latency and error rates), correlation IDs
- Recovery mechanisms: backups and snapshot cadence

## Collection Checklist
- Code: Full source code of legacy scheduler and any libraries called (present: slugify minimal)
- Logs: Application logs for a representative period, including error traces and request/response payloads
- Traffic capture: recent load generator or HTTP access logs showing typical endpoints and rates
- Database: Snapshot of appointment table or anonymized data for a sample of records
- Events: Any event bus topics used (names, formats) and historical messages
- Configs: Runtime env vars, secrets references, feature flags
- Tests: Unit tests, integration tests, and CI configs


## Next Steps
- Collect artifacts above from stakeholders and validation environments.
- Define SLOs (latency, success-rate, error budget) and operational runbook for rollbacks.
