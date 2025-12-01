# Current-State Scan & Root Cause Analysis

From inspecting `issue_project`, the observed issue is that `slugify_name` appends a random UUID suffix even when ensure_unique=False.

| Category | Symptom | Likely Root Cause | Evidence | Validation / Needed Evidence |
|---|---|---|---|---|
| Functionality | Non-deterministic slugs for same input | Logic in `slugify_name` appends UUID regardless of `ensure_unique` flag | `randomizer.py` shows unconditional suffix appended | Run tests proving determinism fails; unit test in `issue_project/tests` fails |
| Reliability | Duplicate names produce different slugs in batch | Unconditional suffix leads to duplicates being treated as distinct | `batch_slugify` uses `slugify_name` leading to inconsistent batch mapping | Verify by running `batch_slugify` with duplicated names and confirm differs across runs |
| Maintainability | Hidden bug in code comments but no fix | No tests or CI enforcing determinism | Presence of test that expects deterministic behavior indicates test failing previously | Add test coverage and fix code; run CI
| Security | N/A | N/A | None | Not applicable (slug content not secret)
| Cost/Performance | Not critically impacted by bug but could cause downstream costs due to duplicated records | Ts when APIs retry or create duplicates | Test evidence lacking | Monitor duplicate creation and downstream storage |

## Hypothesis Chains
1) If code always appends random suffix, then the same name results in unique slugs causing duplicates; cause: unconditional UUID usage. Validate: run tests and observe difference.

2) The service that consumes slugs (URLs, DB uniqueness) may have relied on stable slugs; duplicates may cause downstream duplicated records. Validate: search for slug usage in downstream services and DB unique constraints.

## Fix Paths
- Fix the slugify implementation to return deterministic base unless ensure_unique True.
- Add SlugStore to reserve unique slugs when requested.
- Add unit and integration tests to ensure determinism and uniqueness guarantees.
- Add end-to-end tests tied to appointment creation, verifying idempotency and digestable events.

