import pytest

g4f = pytest.importorskip("g4f", reason="g4f not installed")


def test_discovery_finds_real_catalogue():
    from floop.discovery import discover_models

    models = discover_models()
    assert len(models) > 10
    names = [m.name for m in models]
    assert len(names) == len(set(names))  # no duplicates
    assert all(names)  # unnamed default model is skipped
    # At least the well-known buckets exist in a modern g4f.
    primaries = {m.primary_category for m in models}
    assert {"text", "vision", "image"} & primaries
    for m in models:
        assert m.categories and m.primary_category in m.categories
