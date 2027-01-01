#!/usr/bin/env python3
"""Самая быстрая рабочая модель из готовой проверки в ветке `output`.

Примеры:
    python examples/fastest_model.py                # самая быстрая среди всех
    python examples/fastest_model.py vision         # только vision-модели
    python examples/fastest_model.py image          # только генерация картинок
    python examples/fastest_model.py --top 5 text   # топ-5 текстовых

Нужен только интернет: результаты уже посчитаны и лежат в ветке output.
"""

import argparse
import json
import urllib.request

BASE = "https://raw.githubusercontent.com/vxstream/Floop/output/categories"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("category", nargs="?", default="all",
                        choices=["all", "text", "vision", "image", "audio", "video", "tools"],
                        help="Категория (по умолчанию: all)")
    parser.add_argument("--top", type=int, default=1, help="Сколько моделей показать")
    args = parser.parse_args()

    url = f"{BASE}/{args.category}.json"
    with urllib.request.urlopen(url, timeout=30) as resp:  # noqa: S310 - fixed URL above
        data = json.load(resp)

    working = [r for r in data["results"] if r["status"] == "working"]
    if not working:
        print(f"😕 В категории {args.category} рабочих моделей не нашлось "
              f"(проверка от {data['generated_at']}).")
        return 1
    print(f"🏆 Топ-{min(args.top, len(working))} · категория: {args.category} · "
          f"проверка: {data['generated_at']}")
    for i, r in enumerate(working[: args.top], 1):
        providers = ", ".join(r.get("providers") or [])
        print(f"{i:>2}. {r['name']:<28} {r['latency_s']:>6.2f} c · "
              f"~{r['est_tokens_per_sec']} ток/с · {providers}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
