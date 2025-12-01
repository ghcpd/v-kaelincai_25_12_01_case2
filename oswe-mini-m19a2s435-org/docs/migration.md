# Migration & Parallel Run Strategy

Options:
- Shadow Traffic & Dual Write: Mirror reads and writes to the new service while continuing to write to the legacy service. Reconcile for discrepancies.
- Parallel Run with Feature Flag: Enable a subset of traffic for the new service and compare results.
- Read-only freeze with final cutover: For smaller installations, freeze writes, migrate DB, then cutover.

Steps:
1) Deploy new service in staging; run the test suite and load tests.
2) Mirror a % of traffic from API gateway to new service; validate logs/metrics.
3) Enable dual-write to new DB/outbox in production for a subset of requests; run reconciliation.
4) When SLOs are met for a rolling window (e.g., 24 hours), increase traffic share.
5) Scale down legacy service and remove dual writes after reconciliation.

Rollback:
- Keep legacy service running as primary; if issues appear, route traffic back to legacy endpoints.
- Revert traffic split and disable dual writes immediately.

Backfill:
- For historical events, re-run a migration job to backfill new DB and emit events into the new bus/outbox.
