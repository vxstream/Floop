import time

from floop.checker import check_models, classify_error, ping_model
from floop.discovery import DiscoveredModel


def _model(name="fake-model", primary="text", categories=("text",)):
    return DiscoveredModel(
        name=name, base_provider="Test", providers=["TestProvider"],
        model_class="Model", categories=list(categories), primary_category=primary,
    )


def test_ping_model_with_stubbed_probe(monkeypatch):
    from floop import checker

    monkeypatch.setitem(checker.PROBE_BY_CATEGORY, "text", ("chat", lambda name: "OK"))
    result = ping_model(_model(), tool_check=False)
    assert result["status"] == "working"
    assert result["latency_s"] is not None and result["latency_s"] >= 0
    assert result["response_preview"] == "OK"
    assert result["tool_calling_level"] == "unknown"  # проверка отключена
    assert result["supports_tool_calling"] is False


def test_check_models_records_failures_not_exceptions():
    def boom(model, retries=0):
        raise RuntimeError("provider exploded")

    results = check_models([_model("a"), _model("b")], workers=2, pinger=boom)
    assert {r["status"] for r in results} == {"failed"}
    assert all(r["error_type"] for r in results)


def test_check_models_enforces_timeout():
    def sleepy(model, retries=0):
        time.sleep(5)
        return {"name": model.name, "status": "working"}

    started = time.monotonic()
    results = check_models([_model("hangs")], workers=1, timeout=0.2, pinger=sleepy)
    assert time.monotonic() - started < 3  # did not wait for the full sleep
    assert results[0]["status"] == "timeout"
    assert results[0]["error_type"] == "timeout"


def test_classify_error_buckets():
    assert classify_error(TimeoutError("timed out")) == "timeout"
    assert classify_error(RuntimeError("401 Unauthorized")) == "auth"
    assert classify_error(RuntimeError("429 Too Many Requests")) == "rate_limit"
    assert classify_error(ConnectionError("SSL certificate verify failed")) == "network"
    assert classify_error(RuntimeError("model not found")) == "provider_or_model"
    assert classify_error(ValueError("???")) == "error"
