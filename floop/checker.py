"""Live-probe g4f models: one tiny request per model, timed.

The probe is intentionally minimal ("Reply with exactly: OK") so the
whole catalogue can be checked in a few minutes. Every check is
bounded by a timeout; the worker threads are daemons, so a provider
that hangs forever cannot block the run (or the CI job) - the model
is simply recorded as ``timeout``.
"""

from __future__ import annotations

import queue
import re
import threading
import time
from concurrent.futures import Future
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional

TEXT_PROMPT = "Reply with exactly: OK"
VISION_PROMPT = "Look at this image. Reply with exactly: OK"
IMAGE_PROMPT = "a small red circle on a white background"
# 1x1 red PNG
TINY_PNG_DATA_URI = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII="
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def classify_error(exc: Exception) -> str:
    msg = f"{type(exc).__name__}: {exc}".lower()
    if "timeout" in msg or "timed out" in msg:
        return "timeout"
    if any(s in msg for s in ("401", "403", "unauthorized", "api key", "api_key", "authentication", "forbidden")):
        return "auth"
    if "429" in msg or "rate limit" in msg or "too many requests" in msg or "quota" in msg:
        return "rate_limit"
    if any(s in msg for s in ("ssl", "certificate", "connection", "dns", "max retries", "eof")):
        return "network"
    if any(s in msg for s in ("404", "not found", "no provider", "model not", "not supported", "unsupported")):
        return "provider_or_model"
    return "error"


def _extract_text(response) -> str:
    try:
        content = response.choices[0].message.content
    except Exception:
        return ""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, (list, tuple)):  # content parts
        parts = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            else:
                parts.append(str(getattr(part, "text", "") or getattr(part, "content", "") or ""))
        return "".join(parts).strip()
    return str(content or "").strip()


def _clean(text: str, limit: int) -> str:
    return re.sub(r"\s+", " ", text or "").strip()[:limit]


# ---------------------------------------------------------------------------
# Single-model probes. Each returns (preview_text, probe_kind).
# ---------------------------------------------------------------------------

def _probe_chat(model_name: str, vision: bool = False) -> str:
    import g4f

    client = g4f.Client()
    if vision:
        messages = [{"role": "user", "content": [
            {"type": "text", "text": VISION_PROMPT},
            {"type": "image_url", "image_url": {"url": TINY_PNG_DATA_URI}},
        ]}]
    else:
        messages = [{"role": "user", "content": TEXT_PROMPT}]
    response = client.chat.completions.create(
        model=model_name, messages=messages, max_tokens=16,
    )
    return _extract_text(response)


def _probe_image(model_name: str) -> str:
    import g4f

    client = g4f.Client()
    response = client.images.generate(prompt=IMAGE_PROMPT, model=model_name)
    data = getattr(response, "data", None) or []
    if data:
        first = data[0]
        url = getattr(first, "url", None) or getattr(first, "b64_json", None) or ""
        return "image generated" if url else "image response (empty payload)"
    return ""


PROBE_BY_CATEGORY = {
    "text": ("chat", lambda name: _probe_chat(name, vision=False)),
    "vision": ("chat_vision", lambda name: _probe_chat(name, vision=True)),
    "audio": ("chat", lambda name: _probe_chat(name, vision=False)),
    "video": ("chat", lambda name: _probe_chat(name, vision=False)),
    "image": ("image", _probe_image),
}


def ping_model(model, retries: int = 0) -> dict:
    """Probe one discovered model (or bare name). Never raises."""
    if isinstance(model, str):
        name, categories, primary = model, ["text"], "text"
        providers: List[str] = []
    else:
        name = model.name
        categories = list(getattr(model, "categories", ["text"]))
        primary = getattr(model, "primary_category", "text")
        providers = list(getattr(model, "providers", []))

    probe_kind, probe_fn = PROBE_BY_CATEGORY.get(primary, PROBE_BY_CATEGORY["text"])
    started = _now_iso()
    result: Dict[str, object] = {
        "name": name,
        "long_name": getattr(model, "long_name", "") or name,
        "categories": categories,
        "primary_category": primary,
        "base_provider": getattr(model, "base_provider", "") or "",
        "providers": providers,
        "model_class": getattr(model, "model_class", "Model"),
        "status": "failed",
        "probe": probe_kind,
        "latency_s": None,
        "chars": 0,
        "est_tokens": 0,
        "est_tokens_per_sec": None,
        "response_preview": "",
        "error_type": None,
        "error": None,
        "attempts": 0,
        "checked_at": started,
    }

    last_exc: Optional[Exception] = None
    for _attempt in range(retries + 1):
        result["attempts"] = int(result["attempts"]) + 1
        t0 = time.monotonic()
        try:
            text = probe_fn(name)
        except Exception as exc:  # providers fail in creative ways
            last_exc = exc
            continue
        latency = round(time.monotonic() - t0, 3)
        text = text or ""
        if text:
            est_tokens = max(1, len(text) // 4)
            result.update(
                status="working",
                latency_s=latency,
                chars=len(text),
                est_tokens=est_tokens,
                est_tokens_per_sec=round(est_tokens / latency, 2) if latency > 0 else None,
                response_preview=_clean(text, 120),
            )
            return result
        last_exc = ValueError("Empty response from provider")
        break

    if last_exc is not None:
        result["error_type"] = classify_error(last_exc)
        result["error"] = _clean(f"{type(last_exc).__name__}: {last_exc}", 300)
    return result


def skipped_result(model, reason: str) -> dict:
    name = model if isinstance(model, str) else model.name
    return {
        "name": name,
        "long_name": getattr(model, "long_name", "") or name,
        "categories": list(getattr(model, "categories", ["text"])),
        "primary_category": getattr(model, "primary_category", "text"),
        "base_provider": getattr(model, "base_provider", "") or "",
        "providers": list(getattr(model, "providers", [])),
        "model_class": getattr(model, "model_class", "Model"),
        "status": "skipped",
        "probe": "none",
        "latency_s": None,
        "chars": 0,
        "est_tokens": 0,
        "est_tokens_per_sec": None,
        "response_preview": "",
        "error_type": "skipped",
        "error": reason,
        "attempts": 0,
        "checked_at": _now_iso(),
    }


# ---------------------------------------------------------------------------
# Daemon thread pool: hung providers must not hang the whole run.
# ---------------------------------------------------------------------------

class _DaemonPool:
    def __init__(self, workers: int):
        self._queue: "queue.Queue" = queue.Queue()
        self._threads: List[threading.Thread] = []
        for i in range(max(1, workers)):
            t = threading.Thread(target=self._worker, daemon=True, name=f"floop-ping-{i}")
            t.start()
            self._threads.append(t)

    def _worker(self):
        while True:
            item = self._queue.get()
            if item is None:
                return
            fn, args, kwargs, future = item
            if not future.set_running_or_notify_cancel():
                continue
            try:
                future.set_result(fn(*args, **kwargs))
            except BaseException as exc:  # noqa: BLE001 - surfaced via Future
                future.set_exception(exc)

    def submit(self, fn, *args, **kwargs) -> Future:
        future: Future = Future()
        self._queue.put((fn, args, kwargs, future))
        return future

    def shutdown(self, wait: bool = False):
        for _ in self._threads:
            self._queue.put(None)
        if wait:
            for t in self._threads:
                t.join(timeout=1)


def check_models(
    models,
    timeout: float = 25.0,
    workers: int = 6,
    retries: int = 0,
    pinger: Callable = ping_model,
    on_result: Optional[Callable[[dict, int, int], None]] = None,
) -> List[dict]:
    """Check every model, enforcing a per-model timeout. Returns raw results."""
    pool = _DaemonPool(workers)
    futures = {}
    try:
        for model in models:
            futures[pool.submit(pinger, model, retries)] = model
        results: List[dict] = []
        total = len(futures)
        for done, (future, model) in enumerate(futures.items(), start=1):
            budget = timeout * (retries + 1) + 2  # small slack for retries
            try:
                result = future.result(timeout=budget)
            except TimeoutError:
                result = skipped_result(model, "timeout") if isinstance(model, str) else dict(
                    skipped_result(model, "timeout"))
                result.update(status="timeout", error_type="timeout",
                              error=f"Provider did not answer within {timeout:g}s")
            except Exception as exc:  # pinger itself blew up
                result = {
                    **skipped_result(model, "error"),
                    "status": "failed", "error_type": classify_error(exc),
                    "error": _clean(f"{type(exc).__name__}: {exc}", 300),
                }
            results.append(result)
            if on_result:
                on_result(result, done, total)
        return results
    finally:
        pool.shutdown(wait=False)
