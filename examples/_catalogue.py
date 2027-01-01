"""Общий загрузчик каталога моделей для динамических примеров.

Идея: примеры НЕ содержат жёстко прописанных названий моделей. Каждый
скрипт в рантайме скачивает свежий `categories/<нужная>.json` из ветки
`output` репозитория Floop, выбирает по нему модель — и уже её вызывает.

Скачанное кэшируется в `~/.cache/floop/` (TTL по умолчанию 1 час,
настраивается переменными окружения FLOOP_CACHE_DIR / FLOOP_CACHE_TTL),
так что повторные запуски не дёргают сеть. Если сеть недоступна, а кэш
есть — скрипт продолжит работу на кэше и честно об этом скажет.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE_URL = "https://raw.githubusercontent.com/vxstream/Floop/output"
DEFAULT_TTL_SECONDS = 3600


def cache_dir() -> Path:
    env = os.environ.get("FLOOP_CACHE_DIR")
    if env:
        return Path(env).expanduser()
    return Path.home() / ".cache" / "floop"


def _ttl(ttl: int | None) -> int:
    if ttl is not None:
        return ttl
    return int(os.environ.get("FLOOP_CACHE_TTL", DEFAULT_TTL_SECONDS))


def _cache_path(rel_path: str) -> Path:
    return cache_dir() / rel_path


def _read_cache(rel_path: str) -> tuple[dict, float] | None:
    path = _cache_path(rel_path)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    return data, path.stat().st_mtime


def _write_cache(rel_path: str, data: dict) -> None:
    path = _cache_path(rel_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)  # атомарно: читатели не увидят полузаписанный файл


def load_json(rel_path: str, *, refresh: bool = False, ttl: int | None = None,
              timeout: float = 30) -> dict:
    """Скачать JSON из ветки output (или взять из кэша).

    Возвращает словарь как в файле + служебные поля:
    `_source` — "network" | "cache" | "stale-cache", `_cached_at` — эпоха.
    Бросает RuntimeError, если сети нет и кэша тоже нет.
    """
    cached = _read_cache(rel_path)
    if cached and not refresh and (time.time() - cached[1]) < _ttl(ttl):
        data, mtime = cached
        return {**data, "_source": "cache", "_cached_at": mtime}

    url = f"{BASE_URL}/{rel_path}"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:  # noqa: S310 - fixed trusted URL
            data = json.load(resp)
    except Exception as exc:
        if cached:
            data, mtime = cached
            return {**data, "_source": "stale-cache", "_cached_at": mtime}
        raise RuntimeError(
            f"Не смог скачать {url} ({exc}) и кэша тоже нет. "
            "Проверь интернет или запусти скрипт ещё раз."
        ) from exc

    _write_cache(rel_path, data)
    return {**data, "_source": "network", "_cached_at": time.time()}


def load_category(category: str, **kwargs) -> dict:
    """Загрузить одну категорию: all/text/vision/image/audio/video."""
    return load_json(f"categories/{category}.json", **kwargs)


def sort_models(models: list[dict]) -> list[dict]:
    """Рабочие — сначала, от самой быстрой; остальные — по имени."""
    def key(r: dict):
        working = r.get("status") == "working"
        latency = r.get("latency_s")
        return (0 if working else 1,
                latency if working and latency is not None else float("inf"),
                (r.get("name") or "").lower())
    return sorted(models, key=key)


TOOL_LEVEL_RANK = {"full": 0, "partial": 1, "text_only": 2, "none": 3, "unknown": 4}


def sort_tool_models(models: list[dict]) -> list[dict]:
    """Для категории tools: сначала полная native поддержка, внутри — по скорости вызова."""
    def key(r: dict):
        tc = r.get("tool_calling") or {}
        latency = tc.get("latency_s")
        if latency is None:
            latency = r.get("latency_s")
        level = r.get("tool_calling_level") or tc.get("level") or "unknown"
        return (TOOL_LEVEL_RANK.get(level, 4),
                latency if latency is not None else float("inf"),
                (r.get("name") or "").lower())
    return sorted(models, key=key)


def working_models(data: dict, *, max_seconds: float | None = None,
                   min_tps: float | None = None,
                   name_contains: str | None = None) -> list[dict]:
    """Отфильтровать каталог до рабочих моделей по условиям, отсортировать по скорости."""
    out = [r for r in data.get("results", []) if r.get("status") == "working"]
    if max_seconds is not None:
        out = [r for r in out if (r.get("latency_s") or float("inf")) <= max_seconds]
    if min_tps is not None:
        out = [r for r in out if (r.get("est_tokens_per_sec") or 0) >= min_tps]
    if name_contains:
        needle = name_contains.lower()
        out = [r for r in out if needle in (r.get("name") or "").lower()]
    if data.get("category") == "tools":
        return sort_tool_models(out)
    return sort_models(out)


def pick_best(data: dict, **filters) -> dict | None:
    """Самая быстрая модель, подходящая под фильтры (или None)."""
    candidates = working_models(data, **filters)
    return candidates[0] if candidates else None


def describe(model: dict) -> str:
    providers = ", ".join(model.get("providers") or []) or model.get("base_provider") or "—"
    latency = model.get("latency_s")
    speed = f"{latency:.2f} c" if latency is not None else "—"
    tps = model.get("est_tokens_per_sec")
    tps_s = f"~{tps} ток/с" if tps else "—"
    return f"{model.get('name')} · {speed} · {tps_s} · {providers}"


def source_note(data: dict) -> str:
    import datetime

    stamp = datetime.datetime.fromtimestamp(
        data.get("_cached_at") or time.time(), datetime.timezone.utc
    ).strftime("%Y-%m-%d %H:%M UTC")
    source = {"network": "скачано только что",
              "cache": "из кэша",
              "stale-cache": "сеть недоступна — взяты данные из кэша"}.get(
                  data.get("_source", "?"), data.get("_source", "?"))
    return f"проверка: {data.get('generated_at')} · источник: {source} ({stamp})"
