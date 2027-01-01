#!/usr/bin/env python3
"""Подобрать модель под задачу по свежим результатам из ветки `output`.

Примеры:
    python examples/pick_for_task.py --need vision
    python examples/pick_for_task.py --need image --max-seconds 10
    python examples/pick_for_task.py --need text --min-tps 20
"""

import argparse
import json
import urllib.request

BASE = "https://raw.githubusercontent.com/vxstream/Floop/output/categories"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--need", choices=["text", "vision", "image", "audio", "video", "tools"],
                        default="text", help="Что должна уметь модель (tools — tool calling)")
    parser.add_argument("--max-seconds", type=float, default=None,
                        help="Не медленнее, чем N секунд на ответ")
    parser.add_argument("--min-tps", type=float, default=None,
                        help="Не меньше, чем N оценочных токенов в секунду")
    args = parser.parse_args()

    url = f"{BASE}/{args.need}.json"
    with urllib.request.urlopen(url, timeout=30) as resp:  # noqa: S310 - fixed URL above
        data = json.load(resp)

    candidates = [r for r in data["results"] if r["status"] == "working"]
    if args.max_seconds is not None:
        candidates = [r for r in candidates if (r["latency_s"] or 1e9) <= args.max_seconds]
    if args.min_tps is not None:
        candidates = [r for r in candidates if (r["est_tokens_per_sec"] or 0) >= args.min_tps]

    if not candidates:
        print("😕 Под эти условия ничего не подходит. Попробуй ослабить фильтры.")
        return 1
    best = candidates[0]  # категории уже отсортированы: сначала самые быстрые
    print(f"✅ Для задачи '{args.need}' бери: {best['name']}")
    print(f"   ⏱  {best['latency_s']:.2f} c · ~{best['est_tokens_per_sec']} ток/с · "
          f"провайдеры: {', '.join(best.get('providers') or []) or '—'}")
    print("   Дальше в списке (запасные варианты): "
          + ", ".join(r["name"] for r in candidates[1:4]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
