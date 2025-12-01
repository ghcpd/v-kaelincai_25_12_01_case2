import json
from flaky_service import slugify_name, batch_slugify


def test_slugify_name_is_deterministic_when_not_ensuring_unique():
    # Same input should yield same output when ensure_unique is False
    name = "Hello World"
    first = slugify_name(name, ensure_unique=False)
    second = slugify_name(name, ensure_unique=False)
    assert first == second, (
        "Expected slugify_name to be deterministic for the same input when "
        "ensure_unique=False"
    )


def test_batch_slugify_consistent_across_calls():
    # Loading sample data with duplicates to illustrate flakiness across batch invocations
    with open("data/sample_names.json", "r", encoding="utf-8") as f:
        names = json.load(f)

    first_batch = batch_slugify(names, ensure_unique=False)
    second_batch = batch_slugify(names, ensure_unique=False)

    assert first_batch == second_batch, (
        "Expected batch_slugify to be stable for the same input list when "
        "ensure_unique=False"
    )
