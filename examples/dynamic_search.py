#!/usr/bin/env python3
"""Динамический пример №3: поиск по живому каталогу моделей.

Скачивает свежий каталог из ветки output в рантайме и ищет по нему:
подстрока в имени/провайдере, категория, «только рабочие», пороги скорости.

Примеры:
    python examples/dynamic_search.py gemini
    python examples/dynamic_search.py --category vision --only-working
    python examples/dynamic_search.py flux --json
    python examples/dynamic_search.py --max-seconds 5 --min-tps 10 --limit 10

Нужен только интернет (g4f не требуется): каталог уже посчитан проверяльщиком.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _catalogue import load_category, sort_models, source_note  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", nargs="?", default="",
                        help="Подстрока для поиска в имени модели или провайдере")
    parser.add_argument("--category", choices=["all", "text", "vision", "image", "audio", "video", "tools"],
                        default="all", help="Категория каталога (по умолчанию: all)")
    parser.add_argument("--only-working", action="store_true", help="Только модели со статусом working")
    parser.add_argument("--max-seconds", type=float, default=None, help="Не медленнее, чем N секунд")
    parser.add_argument("--min-tps", type=float, default=None, help="Не меньше, чем N ток/с")
    parser.add_argument("--limit", type=int, default=20, help="Максимум строк в выводе")
    parser.add_argument("--json", action="store_true", help="Вывод в JSON вместо таблицы")
    parser.add_argument("--refresh", action="store_true", help="Скачать каталог заново, игнорируя кэш")
    args = parser.parse_args(argv)

    try:
        data = load_category(args.category, refresh=args.refresh)
    except RuntimeError as exc:
        print(f"❌ {exc}", file=sys.stderr)
        return 2

    results = list(data.get("results", []))
    if args.only_working:
        results = [r for r in results if r.get("status") == "working"]
    if args.max_seconds is not None:
        results = [r for r in results if (r.get("latency_s") or float("inf")) <= args.max_seconds]
    if args.min_tps is not None:
        results = [r for r in results if (r.get("est_tokens_per_sec") or 0) >= args.min_tps]
    if args.query:
        q = args.query.lower()
        results = [r for r in results if q in (r.get("name") or "").lower()
                   or q in " ".join(r.get("providers") or []).lower()
                   or q in (r.get("base_provider") or "").lower()]
    results = sort_models(results)
    shown = results[: max(0, args.limit)]

    if args.json:
        print(json.dumps({
            "query": args.query, "category": args.category,
            "generated_at": data.get("generated_at"), "source": data.get("_source"),
            "total_found": len(results), "results": shown,
        }, ensure_ascii=False, indent=2))
        return 0

    print(f"🔎 «{args.query or 'все'}» · категория {args.category} · "
          f"найдено {len(results)} ({source_note(data)})")
    if not shown:
        print("😕 Ничего не нашлось. Попробуй другой запрос или убери фильтры.")
        return 1
    for r in shown:
        mark = "✅" if r.get("status") == "working" else "❌"
        latency = f"{r['latency_s']:>6.2f} c" if r.get("latency_s") is not None else "     — "
        tps = f"~{r['est_tokens_per_sec']} ток/с" if r.get("est_tokens_per_sec") else "—"
        cats = ",".join(r.get("categories") or [])
        providers = ", ".join(r.get("providers") or []) or r.get("base_provider") or "—"
        tool = r.get("tool_calling_level")
        tool_s = f" · 🔧{tool}" if tool in ("full", "partial", "text_only") else ""
        print(f"{mark} {r['name']:<28} [{cats:<22}] {latency} · {tps:<12} · {providers}{tool_s}")
    if len(results) > len(shown):
        print(f"… и ещё {len(results) - len(shown)} (увеличь --limit или добавь --json для полного списка)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
