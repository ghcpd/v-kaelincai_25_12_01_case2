from src.slug_service.slugify import slugify_name, batch_slugify, SlugStore


def test_slugify_name_deterministic():
    first = slugify_name("Hello World", ensure_unique=False)
    second = slugify_name("Hello World", ensure_unique=False)
    assert first == second


def test_batch_slugify_deterministic():
    names = ["Hello World", "Hello World", "Another Name"]
    batch1 = batch_slugify(names, ensure_unique=False)
    batch2 = batch_slugify(names, ensure_unique=False)
    assert batch1 == batch2


def test_ensure_unique_reserves_in_store():
    store = SlugStore()
    s1 = slugify_name("Hello World", ensure_unique=True, store=store)
    s2 = slugify_name("Hello World", ensure_unique=True, store=store)
    # Should be the same, as same name reserved once
    assert s1 == s2

    s3 = slugify_name("Hello World", ensure_unique=True, store=store)
    assert s3 == s1

    # Another name should produce a different slug but may collide with base
    s4 = slugify_name("HelloWorld", ensure_unique=True, store=store)
    assert s4 != s1
