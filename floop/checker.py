"""Live-probe g4f models: one tiny request per model, timed.

The probe is intentionally minimal ("Reply with exactly: OK") so the
whole catalogue can be checked in a few minutes. Every check is
bounded by a timeout; the worker threads are daemons, so a provider
that hangs forever cannot block the run (or the CI job) - the model
is simply recorded as ``timeout``.
"""

from __future__ import annotations

import inspect
import json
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


# ---------------------------------------------------------------------------
# Full tool-calling probe.
#
# Stage 1: ask the model to call a specific function (get_weather) with
#          OpenAI-style `tools=` / `tool_choice=`, forced first, auto as
#          fallback. Accept native `tool_calls` on the response message
#          or a tool call expressed in plain text / JSON.
# Stage 2: verify the called tool name and that the arguments actually
#          contain the requested city (Paris).
# Stage 3: feed the tool result back ("Sunny, 21°C in Paris") and check
#          the model can continue the conversation and use the result
#          (its final answer must mention 21).
#
# Levels: full (native + right tool + right args + follow-up OK),
#         partial (native tool_calls, but something along the way failed),
#         text_only (call only expressed in text/JSON, no native tool_calls),
#         none (asked properly, no tool call at all),
#         unknown (not attempted: primary probe failed / not a chat model /
#                  tool check disabled).
# ---------------------------------------------------------------------------

TOOL_NAME = "get_weather"
TOOL_PROMPT = (
    "What is the weather in Paris right now? "
    f"You must use the {TOOL_NAME} tool to answer — do not guess."
)
TOOL_RESULT = "Sunny and 21°C in Paris"
TOOL_EXPECTED_MARKER = "21"
TOOL_DEFS = [{
    "type": "function",
    "function": {
        "name": TOOL_NAME,
        "description": "Get the current weather for a city.",
        "parameters": {
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "City name, e.g. Paris"},
            },
            "required": ["city"],
        },
    },
}]
TOOL_LEVELS = ("full", "partial", "text_only", "none", "unknown")
_TOOL_RANK = {"full": 0, "partial": 1, "text_only": 2, "none": 3, "unknown": 4}


def _tool_result(level="unknown", mode="none", supported=False, error=None, **extra):
    out = {
        "level": level,
        "mode": mode,
        "supported": supported,
        "called_tool": None,
        "arguments": None,
        "tool_name_ok": False,
        "arguments_ok": False,
        "followup_ok": None,
        "latency_s": None,
        "followup_latency_s": None,
        "error": error,
        "checked_at": _now_iso(),
    }
    out.update(extra)
    return out


def _get(obj, *names, default=None):
    for name in names:
        if isinstance(obj, dict) and obj.get(name) is not None:
            return obj[name]
        val = getattr(obj, name, None)
        if val is not None:
            return val
    return default


def _extract_tool_calls(response) -> list:
    """Normalized [{id, name, arguments(raw)}] from any response flavour."""
    try:
        message = response.choices[0].message
    except Exception:
        return []
    raw_calls = _get(message, "tool_calls", default=None) or []
    out = []
    for call in raw_calls:
        fn = _get(call, "function", default=None) or {}
        name = _get(fn, "name") or _get(call, "name")
        arguments = _get(fn, "arguments")
        if arguments is None:
            arguments = _get(call, "arguments", "args", default={})
        if name:
            out.append({"id": _get(call, "id", default="call_1"),
                        "name": str(name), "arguments": arguments})
    return out


def _parse_arguments(raw):
    if isinstance(raw, (dict, list)):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            return json.loads(raw)
        except Exception:
            return raw.strip()
    return raw


def _args_contain(args, needle="paris") -> bool:
    if args is None:
        return False
    haystack = args if isinstance(args, str) else json.dumps(args, ensure_ascii=False)
    return needle in haystack.lower()


def _parse_text_tool_call(text: str, expected: str = TOOL_NAME):
    """Find a tool call expressed in plain text / JSON. Returns {name, arguments} | None."""
    if not text:
        return None
    # g4f's own text format: "[Tool call: NAME] (id=...)\nArguments: {...}"
    m = re.search(r"\[\s*Tool\s*call\s*:\s*([^\]]+?)\s*\][^\n]*\n\s*Arguments\s*:\s*(\{.*?\})",
                  text, re.I | re.S)
    if m:
        return {"name": m.group(1).strip(), "arguments": _parse_arguments(m.group(2))}
    # JSON payload (possibly fenced / embedded in prose)
    cleaned = re.sub(r"```(?:json)?", "", text)
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            payload = json.loads(cleaned[start:end + 1])
        except Exception:
            payload = None
        if isinstance(payload, dict):
            fn = payload.get("function") if isinstance(payload.get("function"), dict) else {}
            name = payload.get("name") or fn.get("name")
            if name:
                args = payload.get("arguments", fn.get("arguments", payload.get("args", {})))
                return {"name": str(name), "arguments": _parse_arguments(args)}
    # Function-call syntax: get_weather("Paris") / get_weather(city="Paris")
    m = re.search(rf"\b{re.escape(expected)}\s*\(\s*(.*?)\)", text, re.I | re.S)
    if m:
        inner = m.group(1).strip().strip("\"'")
        city = re.search(r"paris", inner, re.I)
        return {"name": expected,
                "arguments": {"city": "Paris"} if city else (inner or {})}
    if re.search(rf"\b{re.escape(expected)}\b", text, re.I):
        return {"name": expected, "arguments": None}
    return None


def probe_tool_calling(model_name: str, client_factory=None) -> dict:
    """Full tool-calling check for one chat model. Never raises."""
    if client_factory is None:
        def client_factory():
            import g4f
            return g4f.Client()
    try:
        client = client_factory()
    except Exception as exc:
        return _tool_result(error=_clean(f"{type(exc).__name__}: {exc}", 300))

    create = client.chat.completions.create
    messages = [{"role": "user", "content": TOOL_PROMPT}]
    forced = {"type": "function", "function": {"name": TOOL_NAME}}
    attempts = [
        {"tools": TOOL_DEFS, "tool_choice": forced},
        {"tools": TOOL_DEFS, "tool_choice": "auto"},
    ]
    response = None
    last_exc: Exception | None = None
    latency = None
    for kwargs in attempts:
        t0 = time.monotonic()
        try:
            response = create(messages=messages, model=model_name,
                              max_tokens=64, **kwargs)
            latency = round(time.monotonic() - t0, 3)
            break
        except Exception as exc:
            last_exc = exc
            response = None
    if response is None:
        return _tool_result(
            level="none",
            error=_clean(f"{type(last_exc).__name__}: {last_exc}", 300) if last_exc else "no response",
        )

    text = _extract_text(response)
    native_calls = _extract_tool_calls(response)
    mode = "native" if native_calls else "none"
    call = native_calls[0] if native_calls else None
    if call is None:
        parsed = _parse_text_tool_call(text)
        if parsed:
            mode = "text"
            call = {"id": "call_1", **parsed}
    if call is None:
        return _tool_result(level="none", mode="none", latency_s=latency,
                            error="Model answered without calling any tool")

    called_tool = call.get("name")
    arguments = _parse_arguments(call.get("arguments"))
    tool_name_ok = called_tool == TOOL_NAME
    arguments_ok = _args_contain(arguments)
    args_wire = arguments if isinstance(arguments, str) else json.dumps(arguments or {}, ensure_ascii=False)

    # ---- Stage 3: tool-result round-trip ----------------------------------
    followup_ok = False
    followup_latency = None
    followup_error = None
    final_text = ""
    try:
        if mode == "native":
            follow_messages = [
                {"role": "user", "content": TOOL_PROMPT},
                {"role": "assistant", "content": text or None, "tool_calls": [{
                    "id": call.get("id") or "call_1", "type": "function",
                    "function": {"name": called_tool, "arguments": args_wire},
                }]},
                {"role": "tool", "tool_call_id": call.get("id") or "call_1",
                 "name": called_tool, "content": TOOL_RESULT},
            ]
        else:
            follow_messages = [
                {"role": "user", "content": TOOL_PROMPT},
                {"role": "assistant", "content": text},
                {"role": "user", "content":
                 f"The {TOOL_NAME} tool returned: {TOOL_RESULT}. "
                 "Now answer the original question briefly using this result."},
            ]
        t0 = time.monotonic()
        follow_response = create(messages=follow_messages, model=model_name, max_tokens=64)
        followup_latency = round(time.monotonic() - t0, 3)
        final_text = _extract_text(follow_response)
        followup_ok = TOOL_EXPECTED_MARKER in final_text
        if not followup_ok:
            followup_error = "Follow-up answer did not use the tool result (no '21')"
    except Exception as exc:
        followup_error = _clean(f"{type(exc).__name__}: {exc}", 200)

    if mode == "native" and tool_name_ok and arguments_ok and followup_ok:
        level = "full"
    elif mode == "native":
        level = "partial"
    else:
        level = "text_only"

    error_parts = [p for p in (
        None if tool_name_ok else f"Called {called_tool!r}, expected {TOOL_NAME!r}",
        None if arguments_ok else "Arguments did not contain city=Paris",
        followup_error,
    ) if p]
    return _tool_result(
        level=level, mode=mode, supported=(mode == "native"),
        called_tool=called_tool,
        arguments=_clean(args_wire, 300) if isinstance(args_wire, str) else args_wire,
        tool_name_ok=tool_name_ok, arguments_ok=arguments_ok,
        followup_ok=followup_ok, latency_s=latency,
        followup_latency_s=followup_latency,
        error="; ".join(error_parts) or None,
    )


def _attach_tool_calling(result: dict, tool_calling: dict) -> dict:
    result["tool_calling"] = tool_calling
    result["tool_calling_level"] = tool_calling.get("level", "unknown")
    result["supports_tool_calling"] = bool(tool_calling.get("supported"))
    return result


def ping_model(model, retries: int = 0, tool_check: bool = True) -> dict:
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
            if not tool_check:
                tc = _tool_result(error="tool check disabled (--no-tool-check)")
            elif primary not in ("text", "vision"):
                tc = _tool_result(error=f"tool check not applicable for {primary} models")
            else:
                tc = probe_tool_calling(name)
            return _attach_tool_calling(result, tc)
        last_exc = ValueError("Empty response from provider")
        break

    if last_exc is not None:
        result["error_type"] = classify_error(last_exc)
        result["error"] = _clean(f"{type(last_exc).__name__}: {last_exc}", 300)
    return _attach_tool_calling(
        result, _tool_result(error="skipped: primary probe failed"))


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
        "tool_calling": _tool_result(error=reason),
        "tool_calling_level": "unknown",
        "supports_tool_calling": False,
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
    tool_check: bool = True,
    on_result: Optional[Callable[[dict, int, int], None]] = None,
) -> List[dict]:
    """Check every model, enforcing a per-model timeout. Returns raw results.

    With tool_check on, a chat model makes up to 3 sequential requests
    (primary probe + tool stage 1 + follow-up), so its time budget is
    doubled — a timeout then really means "hung", not "was just slow".
    """
    try:
        accepts_tool_check = "tool_check" in inspect.signature(pinger).parameters
    except (TypeError, ValueError):
        accepts_tool_check = False

    def _run(model, retries):
        if accepts_tool_check:
            return pinger(model, retries, tool_check=tool_check)
        return pinger(model, retries)

    pool = _DaemonPool(workers)
    futures = {}
    try:
        for model in models:
            futures[pool.submit(_run, model, retries)] = model
        results: List[dict] = []
        total = len(futures)
        for done, (future, model) in enumerate(futures.items(), start=1):
            budget = timeout * (retries + 1) * (2 if tool_check else 1) + 2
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
