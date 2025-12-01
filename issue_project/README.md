# Flaky Slugifier (Demo Bug)

This is a minimal Python project demonstrating a **flaky behavior** bug: the same input yields different outputs due to unintended randomness.

## Scenario
- **Type:** Bug-related flaky behavior — same input produces inconsistent outputs.
- **Core bug:** `slugify_name()` appends a random UUID suffix on every call even when `ensure_unique=False`.

## Project Structure
```
src/
  flaky_service/
    __init__.py
    randomizer.py     # core logic with intentional bug

tests/
  conftest.py         # adds src/ to PYTHONPATH
  test_randomizer.py  # two failing tests asserting determinism

data/
  sample_names.json   # sample inputs with duplicates

README.md
KNOWN_ISSUE.md
requirements.txt
```

## How to Run
```powershell
# From repository root (PowerShell)
python -m pip install -r requirements.txt; python -m pytest
```
> Tests are expected to **fail** because the bug is intentionally present.

## Reproduction
- Call `slugify_name("Hello World", ensure_unique=False)` twice → different slugs.
- Call `batch_slugify(["Hello World", "Hello World"], ensure_unique=False)` in two runs → mappings differ.

## Notes
- The code is intentionally **not fixed**; see `KNOWN_ISSUE.md` for the bug summary and a suggested fix direction.
