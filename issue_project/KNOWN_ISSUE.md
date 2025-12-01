# Known Issue: Non-Deterministic Slug Generation

- **Type:** Simple idempotence missing / unintended randomness
- **Location:** `src/flaky_service/randomizer.py` — `slugify_name()` lines appending `uuid.uuid4` even when `ensure_unique=False`.
- **Trigger:** Calling `slugify_name` (or `batch_slugify`) with the same input more than once while `ensure_unique=False`.
- **Expected:** Same input yields the same slug (deterministic behavior) when uniqueness is not requested.
- **Actual:** Each call appends a new random suffix, so outputs differ.
- **Impact:** Flaky downstream behavior (e.g., cache misses, duplicate records, unstable IDs).

## Repro Steps
1. Run `pytest`.
2. Observe failures in:
   - `tests/test_randomizer.py::test_slugify_name_is_deterministic_when_not_ensuring_unique`
   - `tests/test_randomizer.py::test_batch_slugify_consistent_across_calls`

## Suggested Fix (not implemented)
- Append random suffix **only** when `ensure_unique=True`.
- Optionally cache deterministic slugs when `ensure_unique=False`.
