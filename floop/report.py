"""Render check results into the files published to the `output` branch.

Layout written to the output directory::

    README.md                  index: stats, links, fastest per category
    results.json               everything, machine-readable
    summary.json               counts + shields.io endpoint badge fields
    history.jsonl              one JSON line per run (appended)
    categories/all.md|.json    working models first, fastest first
    categories/text.md|.json
    categories/vision.md|.json
    categories/image.md|.json
    categories/audio.md|.json
    categories/video.md|.json
    categories/tools.md|.json   (по живой пробе tool calling: full/partial/text_only)
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from .categories import CATEGORIES, CATEGORY_TITLES

CATEGORY_FILES = ("all",) + CATEGORIES + ("tools",)

TOOL_LEVEL_RANK = {"full": 0, "partial": 1, "text_only": 2, "none": 3, "unknown": 4}
TOOL_LEVEL_TITLES = {
    "full": "✅ полная поддержка",
    "partial": "🟡 native, но с огрехами",
    "text_only": "📝 только текстом/JSON",
    "none": "❌ нет",
    "unknown": "❔ не проверялась",
}
_STATUS_RANK = {"working": 0, "timeout": 1, "failed": 2, "skipped": 3}
_MEDALS = ["🥇", "🥈", "🥉"]


def sort_results(results: List[dict], sort: str = "latency") -> List[dict]:
    """Working models first (fastest first), the rest alphabetically."""

    def key(r: dict):
        rank = _STATUS_RANK.get(r.get("status"), 9)
        latency = r.get("latency_s")
        tps = r.get("est_tokens_per_sec") or 0
        if sort == "tps":
            speed = -tps
        elif sort == "name":
            speed = 0
        else:  # latency
            speed = latency if latency is not None else float("inf")
        # For working models speed decides; for the rest sort by name.
        speed_part = speed if rank == 0 and sort != "name" else 0
        return (rank, speed_part, r.get("name", "").lower())

    return sorted(results, key=key)


def tool_level(result: dict) -> str:
    level = result.get("tool_calling_level") or (result.get("tool_calling") or {}).get("level")
    return level if level in TOOL_LEVEL_RANK else "unknown"


def sort_tool_results(results: List[dict]) -> List[dict]:
    """full → partial → text_only; внутри уровня — по скорости tool-вызова."""
    def key(r: dict):
        tc = r.get("tool_calling") or {}
        latency = tc.get("latency_s")
        if latency is None:
            latency = r.get("latency_s")
        return (TOOL_LEVEL_RANK.get(tool_level(r), 4),
                latency if latency is not None else float("inf"),
                r.get("name", "").lower())
    return sorted(results, key=key)


def category_results(results: List[dict], category: str, sort: str = "latency") -> List[dict]:
    if category == "all":
        items = list(results)
    elif category == "tools":
        # Только модели, где проба реально нашла вызов инструмента
        # (native или текстом). Не проверялось/нет — не сюда.
        return sort_tool_results(
            [r for r in results if tool_level(r) in ("full", "partial", "text_only")])
    else:
        items = [r for r in results if category in (r.get("categories") or [])]
    return sort_results(items, sort=sort)


def _fastest(items: List[dict]) -> Optional[dict]:
    working = [r for r in items if r.get("status") == "working" and r.get("latency_s") is not None]
    return min(working, key=lambda r: r["latency_s"]) if working else None


def _delta(results: List[dict], previous: Optional[dict]) -> Optional[dict]:
    if not previous or not isinstance(previous.get("results"), list):
        return None
    before = {r["name"]: r.get("status") for r in previous["results"]}
    now = {r["name"]: r.get("status") for r in results}
    return {
        "previous_generated_at": previous.get("generated_at"),
        "newly_working": sorted(n for n, s in now.items() if s == "working" and before.get(n) != "working"),
        "newly_broken": sorted(n for n, s in now.items() if s not in ("working", "skipped") and before.get(n) == "working"),
        "working_before": sum(1 for s in before.values() if s == "working"),
        "working_after": sum(1 for s in now.values() if s == "working"),
    }


def build_payload(
    results: List[dict],
    g4f_version: str,
    sort: str = "latency",
    previous: Optional[dict] = None,
    category_filter: str = "all",
    models_filter: str = "",
) -> dict:
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    working = [r for r in results if r.get("status") == "working"]
    by_category = {}
    for cat in CATEGORY_FILES:
        items = category_results(results, cat, sort=sort)
        if cat == "tools":
            native = [r for r in items if tool_level(r) in ("full", "partial")]

            def _tool_latency(r):
                tc = r.get("tool_calling") or {}
                return tc.get("latency_s") if tc.get("latency_s") is not None else r.get("latency_s")

            with_latency = [r for r in native if _tool_latency(r) is not None]
            fastest_tool = min(with_latency, key=_tool_latency) if with_latency else None
            by_category[cat] = {
                "total": len(items),
                "working": len(native),  # native tool_calls работают
                "fastest": (
                    {"name": fastest_tool["name"], "latency_s": _tool_latency(fastest_tool)}
                    if fastest_tool else None
                ),
                "levels": {lvl: sum(1 for r in items if tool_level(r) == lvl)
                           for lvl in ("full", "partial", "text_only")},
            }
            continue
        fastest = _fastest(items)
        by_category[cat] = {
            "total": len(items),
            "working": sum(1 for r in items if r.get("status") == "working"),
            "fastest": (
                {"name": fastest["name"], "latency_s": fastest["latency_s"]}
                if fastest else None
            ),
        }
    payload = {
        "generated_at": generated_at,
        "g4f_version": g4f_version,
        "sort": sort,
        "category_filter": category_filter,
        "models_filter": models_filter,
        "total": len(results),
        "working": len(working),
        "failed": sum(1 for r in results if r.get("status") in ("failed", "timeout")),
        "skipped": sum(1 for r in results if r.get("status") == "skipped"),
        "by_category": by_category,
        "delta_vs_previous": _delta(results, previous),
        "results": sort_results(results, sort=sort),
    }
    return payload


def build_summary(payload: dict) -> dict:
    """Counts + shields.io *endpoint badge* fields (schemaVersion/label/message/color)."""
    total, working = payload["total"], payload["working"]
    return {
        "schemaVersion": 1,
        "label": "моделей работает",
        "message": f"{working}/{total}",
        "color": "brightgreen" if working else "red",
        "generated_at": payload["generated_at"],
        "g4f_version": payload["g4f_version"],
        "working": working,
        "total": total,
        "failed": payload["failed"],
        "skipped": payload["skipped"],
        "by_category": payload["by_category"],
    }


# ---------------------------------------------------------------------------
# Markdown rendering
# ---------------------------------------------------------------------------

def _fmt_latency(r: dict) -> str:
    return f"{r['latency_s']:.2f}" if r.get("latency_s") is not None else "—"


def _fmt_tps(r: dict) -> str:
    return f"{r['est_tokens_per_sec']:.1f}" if r.get("est_tokens_per_sec") else "—"


def _render_tools_md(items: List[dict], payload: dict) -> str:
    native = [r for r in items if tool_level(r) in ("full", "partial")]
    lines = [
        f"# {CATEGORY_TITLES['tools']}",
        "",
        f"🕒 Проверка: `{payload['generated_at']}` · g4f `{payload['g4f_version']}` · "
        f"native tool_calls: **{len(native)}** · показывают вызов текстом: "
        f"**{len(items) - len(native)}** · всего с признаками tool calling: **{len(items)}**",
        "",
        "Проверка полная, в три этапа: модель должна **вызвать инструмент** `get_weather` "
        "по настоящему API (или текстом/JSON), **передать правильный город** в аргументах, "
        "а после ответа инструмента — **использовать его результат** в финальном ответе.",
        "",
        "| # | Модель | Уровень | Инструмент | Аргументы | Tool-вызов, с | Полный цикл |",
        "|---|--------|---------|------------|-----------|---------------|-------------|",
    ]
    for i, r in enumerate(items):
        tc = r.get("tool_calling") or {}
        level = tool_level(r)
        medal = _MEDALS[i] if i < len(_MEDALS) and level == "full" else str(i + 1)
        args = tc.get("arguments")
        args_s = json.dumps(args, ensure_ascii=False) if not isinstance(args, str) else args
        args_s = (args_s or "—").replace("|", "\\|")[:80]
        latency = tc.get("latency_s")
        follow = "✅" if tc.get("followup_ok") else ("❌" if tc.get("followup_ok") is False else "—")
        lines.append(
            f"| {medal} | `{r['name']}` | {TOOL_LEVEL_TITLES.get(level, level)} | "
            f"`{tc.get('called_tool') or '—'}` | {args_s} | "
            f"{latency:.2f} | {follow} |" if latency is not None else
            f"| {medal} | `{r['name']}` | {TOOL_LEVEL_TITLES.get(level, level)} | "
            f"`{tc.get('called_tool') or '—'}` | {args_s} | — | {follow} |"
        )
    if not items:
        lines.append("_Пока ни одна модель не показала вызов инструмента._")
    problems = [r for r in items if (r.get("tool_calling") or {}).get("error")]
    if problems:
        lines += ["", "## ⚠️ Детали по моделям с огрехами", ""]
        for r in problems:
            lines.append(f"- `{r['name']}` ({TOOL_LEVEL_TITLES.get(tool_level(r), tool_level(r))}): "
                         f"{(r.get('tool_calling') or {}).get('error')}")
    lines += [
        "",
        "---",
        "Сгенерировано [Floop](https://github.com/vxstream/Floop) · "
        "[все результаты](https://github.com/vxstream/Floop/tree/output) · "
        "обновление каждые 12 часов",
        "",
    ]
    return "\n".join(lines)


def render_category_md(category: str, items: List[dict], payload: dict) -> str:
    if category == "tools":
        return _render_tools_md(items, payload)
    title = CATEGORY_TITLES.get(category, category)
    working = [r for r in items if r.get("status") == "working"]
    broken = [r for r in items if r.get("status") != "working"]
    lines = [
        f"# {title}",
        "",
        f"🕒 Проверка: `{payload['generated_at']}` · g4f `{payload['g4f_version']}` · "
        f"работает **{len(working)}** из **{len(items)}**",
        "",
        "## ⚡ Рабочие модели (сначала самые быстрые)",
        "",
    ]
    if working:
        lines += [
            "| # | Модель | Провайдер | Скорость, с | ~ток/с | Ответ |",
            "|---|--------|-----------|-------------|--------|-------|",
        ]
        for i, r in enumerate(working):
            medal = _MEDALS[i] if i < len(_MEDALS) else str(i + 1)
            providers = ", ".join(r.get("providers") or []) or r.get("base_provider") or "—"
            preview = (r.get("response_preview") or "").replace("|", "\\|")
            lines.append(
                f"| {medal} | `{r['name']}` | {providers} | **{_fmt_latency(r)}** | {_fmt_tps(r)} | {preview} |"
            )
    else:
        lines.append("_Ни одна модель не ответила за отведённое время._")
    lines += ["", "## ❌ Не ответили", ""]
    if broken:
        lines += ["| Модель | Статус | Причина |", "|--------|--------|---------|"]
        for r in sorted(broken, key=lambda x: x.get("name", "")):
            reason = (r.get("error") or r.get("status") or "").replace("|", "\\|")[:140]
            lines.append(f"| `{r['name']}` | {r.get('status')} | {reason} |")
    else:
        lines.append("_Таких нет — всё работает 🎉_")
    lines += [
        "",
        "---",
        "Сгенерировано [Floop](https://github.com/vxstream/Floop) · "
        "[все результаты](https://github.com/vxstream/Floop/tree/output) · "
        "обновление каждые 12 часов",
        "",
    ]
    return "\n".join(lines)


def render_index_md(payload: dict) -> str:
    by_cat = payload["by_category"]
    lines = [
        "# 📊 Floop — результаты проверки моделей g4f",
        "",
        f"🕒 Последняя проверка: **{payload['generated_at']}** · "
        f"g4f `{payload['g4f_version']}` · работает **{payload['working']}** из **{payload['total']}**",
        "",
    ]
    delta = payload.get("delta_vs_previous")
    if delta:
        lines.append(
            f"🔁 С прошлой проверки: работали {delta['working_before']} → {delta['working_after']}"
            + (f", ожили: {', '.join(delta['newly_working'][:10]) or '—'}" if delta["newly_working"] else "")
            + (f", отвалились: {', '.join(delta['newly_broken'][:10]) or '—'}" if delta["newly_broken"] else "")
        )
        lines.append("")
    lines += [
        "## 🏆 Самая быстрая модель в каждой категории",
        "",
        "| Категория | Работает | Самая быстрая | Скорость, с |",
        "|-----------|----------|---------------|-------------|",
    ]
    for cat in CATEGORY_FILES:
        info = by_cat[cat]
        fastest = info.get("fastest")
        title = CATEGORY_TITLES[cat]
        cell = f"`{fastest['name']}`" if fastest else "—"
        speed = f"**{fastest['latency_s']:.2f}**" if fastest else "—"
        lines.append(f"| [{title}](categories/{cat}.md) | {info['working']}/{info['total']} | {cell} | {speed} |")
    lines += [
        "",
        "## 📁 Файлы",
        "",
        "- [`results.json`](results.json) — все модели одним файлом (машиночитаемый)",
        "- [`summary.json`](summary.json) — счётчики и бейджи",
        "- [`history.jsonl`](history.jsonl) — одна строка на проверку",
        "- `categories/<категория>.md` / `.json` — отдельно: "
        + ", ".join(f"[`{c}`](categories/{c}.md)" for c in CATEGORY_FILES),
        "",
        "## 🚀 Использование",
        "",
        "```python",
        "import json, urllib.request",
        "",
        "url = 'https://raw.githubusercontent.com/vxstream/Floop/output/categories/vision.json'",
        "data = json.load(urllib.request.urlopen(url))",
        "fastest = data['results'][0]          # уже отсортировано по скорости",
        "print(fastest['name'], fastest['latency_s'], 'секунд')",
        "```",
        "",
        "---",
        "Код проверяльщика: [vxstream/Floop](https://github.com/vxstream/Floop) (`main`) · "
        "эта ветка `output` обновляется автоматически каждые 12 часов через GitHub Actions.",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------

def write_outputs(
    out_dir,
    payload: dict,
    sort: str = "latency",
    history_lines: Optional[List[str]] = None,
) -> Dict[str, str]:
    out = Path(out_dir)
    cats_dir = out / "categories"
    cats_dir.mkdir(parents=True, exist_ok=True)
    written: Dict[str, str] = {}

    def _write(name: str, text: str) -> str:
        path = out / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    written["results"] = _write("results.json", json.dumps(payload, ensure_ascii=False, indent=2))
    written["summary"] = _write(
        "summary.json", json.dumps(build_summary(payload), ensure_ascii=False, indent=2))
    written["readme"] = _write("README.md", render_index_md(payload))

    for cat in CATEGORY_FILES:
        items = category_results(payload["results"], cat, sort=sort)
        cat_payload = {
            "category": cat,
            "generated_at": payload["generated_at"],
            "g4f_version": payload["g4f_version"],
            "total": len(items),
            "working": (payload["by_category"].get("tools", {}).get("working")
                        if cat == "tools" else
                        sum(1 for r in items if r.get("status") == "working")),
            "results": items,
        }
        if cat == "tools":
            cat_payload["tool_levels"] = payload["by_category"].get("tools", {}).get("levels")
        (cats_dir / f"{cat}.json").write_text(
            json.dumps(cat_payload, ensure_ascii=False, indent=2), encoding="utf-8")
        (cats_dir / f"{cat}.md").write_text(
            render_category_md(cat, items, payload), encoding="utf-8")
        written[f"category:{cat}"] = str(cats_dir / f"{cat}.md")

    history_path = out / "history.jsonl"
    entry = json.dumps({
        "generated_at": payload["generated_at"],
        "g4f_version": payload["g4f_version"],
        "total": payload["total"],
        "working": payload["working"],
        "failed": payload["failed"],
        "skipped": payload["skipped"],
        "by_category": {
            c: {"working": i["working"], "total": i["total"],
                "fastest": i["fastest"]["name"] if i["fastest"] else None}
            for c, i in payload["by_category"].items()
        },
    }, ensure_ascii=False)
    lines = list(history_lines or [])
    if history_path.exists():
        lines = history_path.read_text(encoding="utf-8").splitlines() + lines
    lines.append(entry)
    history_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    written["history"] = str(history_path)
    return written
