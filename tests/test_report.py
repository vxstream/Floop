import json

from floop.report import (
    build_payload,
    build_summary,
    category_results,
    sort_results,
    tool_level,
    write_outputs,
)


def _result(name, status, latency=None, categories=("text",), providers=("Pollinations",)):
    return {
        "name": name,
        "long_name": name,
        "categories": list(categories),
        "primary_category": categories[0],
        "base_provider": "Test",
        "providers": list(providers),
        "model_class": "Model",
        "status": status,
        "probe": "chat",
        "latency_s": latency,
        "chars": 2 if status == "working" else 0,
        "est_tokens": 1 if status == "working" else 0,
        "est_tokens_per_sec": round(1 / latency, 2) if latency else None,
        "response_preview": "OK" if status == "working" else "",
        "error_type": None if status == "working" else "network",
        "error": None if status == "working" else "Connection error",
        "attempts": 1,
        "checked_at": "2027-01-01T00:00:00Z",
    }


def _sample():
    return [
        _result("slow-model", "working", 9.5),
        _result("fast-model", "working", 1.2),
        _result("vision-fast", "working", 2.0, categories=("text", "vision")),
        _result("broken-model", "failed"),
    ]


def test_sort_working_first_by_latency_then_rest_by_name():
    out = sort_results(_sample())
    assert [r["name"] for r in out] == ["fast-model", "vision-fast", "slow-model", "broken-model"]


def test_payload_by_category_and_fastest():
    payload = build_payload(_sample(), g4f_version="9.3.4")
    assert payload["working"] == 3 and payload["total"] == 4
    assert payload["by_category"]["vision"]["fastest"]["name"] == "vision-fast"
    assert payload["by_category"]["all"]["fastest"]["name"] == "fast-model"
    assert payload["by_category"]["image"]["total"] == 0


def test_summary_is_shields_endpoint_ready():
    summary = build_summary(build_payload(_sample(), "9.3.4"))
    assert summary["schemaVersion"] == 1
    assert summary["message"] == "3/4"
    assert summary["color"] == "brightgreen"


def test_write_outputs_layout_and_history_append(tmp_path):
    payload = build_payload(_sample(), g4f_version="9.3.4")
    write_outputs(tmp_path, payload)
    for rel in ("README.md", "results.json", "summary.json", "history.jsonl",
                "categories/all.md", "categories/vision.json", "categories/text.md"):
        assert (tmp_path / rel).exists(), rel
    data = json.loads((tmp_path / "results.json").read_text(encoding="utf-8"))
    assert data["results"][0]["name"] == "fast-model"
    md = (tmp_path / "categories/vision.md").read_text(encoding="utf-8")
    assert "vision-fast" in md and "broken-model" not in md

    # Second run appends to history instead of overwriting it.
    write_outputs(tmp_path, payload)
    assert len((tmp_path / "history.jsonl").read_text(encoding="utf-8").splitlines()) == 2


def test_delta_vs_previous():
    previous = {"generated_at": "2026-12-31T00:00:00Z", "results": [
        {"name": "fast-model", "status": "failed"},
        {"name": "slow-model", "status": "working"},
    ]}
    payload = build_payload(_sample(), "9.3.4", previous=previous)
    delta = payload["delta_vs_previous"]
    assert "fast-model" in delta["newly_working"]
    assert "slow-model" not in delta["newly_broken"]  # still working in _sample
