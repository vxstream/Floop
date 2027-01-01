import io
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "examples"))

import _catalogue  # noqa: E402

SAMPLE = {
    "category": "text",
    "generated_at": "2027-01-01T00:00:00Z",
    "results": [
        {"name": "slow-gemini", "status": "working", "latency_s": 9.0,
         "est_tokens_per_sec": 3.0, "providers": ["Gemini"], "categories": ["text"]},
        {"name": "fast-llama", "status": "working", "latency_s": 1.5,
         "est_tokens_per_sec": 40.0, "providers": ["Together"], "categories": ["text"]},
        {"name": "broken-flux", "status": "failed", "latency_s": None,
         "est_tokens_per_sec": None, "providers": ["Pollinations"], "categories": ["image"]},
    ],
}


class _FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture()
def cache_env(tmp_path, monkeypatch):
    monkeypatch.setenv("FLOOP_CACHE_DIR", str(tmp_path))
    monkeypatch.delenv("FLOOP_CACHE_TTL", raising=False)
    return tmp_path


def _fake_urlopen(payload, counter):
    def fake(url, timeout=30):
        counter.append(url)
        assert "/vxstream/Floop/output/categories/" in url
        return _FakeResponse(json.dumps(payload).encode())
    return fake


def test_load_category_downloads_then_serves_cache(cache_env, monkeypatch):
    calls = []
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen(SAMPLE, calls))

    first = _catalogue.load_category("text")
    assert first["_source"] == "network" and len(calls) == 1

    second = _catalogue.load_category("text")
    assert second["_source"] == "cache" and len(calls) == 1  # сеть не дёргали

    third = _catalogue.load_category("text", refresh=True)
    assert third["_source"] == "network" and len(calls) == 2


def test_load_category_stale_cache_when_network_down(cache_env, monkeypatch):
    calls = []
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen(SAMPLE, calls))
    _catalogue.load_category("text")

    cache_file = cache_env / "categories" / "text.json"
    assert cache_file.exists()
    old = time.time() - 10 * 3600  # старше TTL
    os.utime(cache_file, (old, old))

    def boom(url, timeout=30):
        raise OSError("network is down")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    data = _catalogue.load_category("text")
    assert data["_source"] == "stale-cache"
    assert data["results"][1]["name"] == "fast-llama"


def test_load_category_no_cache_no_network_raises(cache_env, monkeypatch):
    def boom(url, timeout=30):
        raise OSError("network is down")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    with pytest.raises(RuntimeError, match="кэша тоже нет"):
        _catalogue.load_category("text")


def test_working_models_filter_and_sort(cache_env):
    best = _catalogue.pick_best(SAMPLE)
    assert best["name"] == "fast-llama"

    fast_only = _catalogue.working_models(SAMPLE, max_seconds=5)
    assert [r["name"] for r in fast_only] == ["fast-llama"]

    by_tps = _catalogue.working_models(SAMPLE, min_tps=10)
    assert [r["name"] for r in by_tps] == ["fast-llama"]

    by_name = _catalogue.working_models(SAMPLE, name_contains="GEMINI")
    assert [r["name"] for r in by_name] == ["slow-gemini"]

    # битая модель в рабочие никогда не попадает
    assert all(r["status"] == "working" for r in _catalogue.working_models(SAMPLE))


def test_tools_category_sorting_in_examples():
    data = {
        "category": "tools",
        "results": [
            {"name": "text-fast", "status": "working", "latency_s": 0.5,
             "tool_calling_level": "text_only", "tool_calling": {"level": "text_only", "latency_s": 0.5}},
            {"name": "full-slow", "status": "working", "latency_s": 5.0,
             "tool_calling_level": "full", "tool_calling": {"level": "full", "latency_s": 5.0}},
            {"name": "full-fast", "status": "working", "latency_s": 6.0,
             "tool_calling_level": "full", "tool_calling": {"level": "full", "latency_s": 2.0}},
        ],
    }
    ordered = _catalogue.working_models(data)
    assert [r["name"] for r in ordered] == ["full-fast", "full-slow", "text-fast"]
    assert _catalogue.pick_best(data)["name"] == "full-fast"


def test_dynamic_search_main(cache_env, monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen(SAMPLE, calls))

    import dynamic_search

    assert dynamic_search.main(["--only-working"]) == 0
    out = capsys.readouterr().out
    assert "fast-llama" in out and "broken-flux" not in out

    assert dynamic_search.main(["gemini", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["total_found"] == 1
    assert payload["results"][0]["name"] == "slow-gemini"
