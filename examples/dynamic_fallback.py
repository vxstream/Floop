#!/usr/bin/env python3
"""Динамический пример №2: скачал топ моделей → пробует по очереди, пока не ответит хоть одна.

Сценарий: самая быстрая модель из каталога в прошлую проверку работала,
но прямо сейчас провайдер лёг. Скрипт идёт по списку сверху вниз —
первая же успешная модель побеждает.

Примеры:
    python examples/dynamic_fallback.py --need text --prompt "Напиши короткий стих про осень"
    python examples/dynamic_fallback.py --need vision --limit 3 --prompt "Что на картинке?"
    python examples/dynamic_fallback.py --need image --prompt "a lighthouse at sunset" --limit 3

Нужны: интернет (или кэш ~/.cache/floop) и пакет g4f:  pip install g4f
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _catalogue import load_category, source_note, working_models  # noqa: E402
from dynamic_pick_and_use import ask_g4f  # noqa: E402  (тот же вызов, без дублирования)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--need", choices=["text", "vision", "image", "audio", "video", "tools"],
                        default="text", help="Категория задачи (tools — цепочка по уровню tool calling)")
    parser.add_argument("--prompt", default="Reply with exactly: OK", help="Что спросить у моделей")
    parser.add_argument("--image", default=None, help="Картинка для vision: URL/путь/data:...")
    parser.add_argument("--limit", type=int, default=3,
                        help="Сколько моделей из топа попробовать (по умолчанию: 3)")
    parser.add_argument("--max-seconds", type=float, default=None)
    parser.add_argument("--min-tps", type=float, default=None)
    parser.add_argument("--max-tokens", type=int, default=256)
    parser.add_argument("--refresh", action="store_true", help="Скачать каталог заново, игнорируя кэш")
    args = parser.parse_args(argv)

    try:
        data = load_category(args.need, refresh=args.refresh)
    except RuntimeError as exc:
        print(f"❌ {exc}", file=sys.stderr)
        return 2
    print(f"📥 Каталог «{args.need}» ({source_note(data)})")

    candidates = working_models(data, max_seconds=args.max_seconds, min_tps=args.min_tps)
    if not candidates:
        print("😕 В каталоге нет рабочих моделей под эти условия.")
        return 1
    tried_pool = candidates[: max(1, args.limit)]
    print(f"🔁 Цепочка запасных: {' → '.join(r['name'] for r in tried_pool)}")

    try:
        import g4f  # noqa: F401
    except ImportError:
        print("❌ Не установлен g4f. Поставь его:  pip install g4f", file=sys.stderr)
        return 3

    failures = []
    for i, model in enumerate(tried_pool, 1):
        started = time.monotonic()
        try:
            answer = ask_g4f(model["name"], args.need, args.prompt, args.image, args.max_tokens)
        except Exception as exc:
            failures.append(model["name"])
            print(f"  [{i}/{len(tried_pool)}] ❌ {model['name']}: "
                  f"{type(exc).__name__}: {str(exc)[:160]}")
            continue
        elapsed = time.monotonic() - started
        print(f"  [{i}/{len(tried_pool)}] ✅ {model['name']} ответила за {elapsed:.2f} c "
              f"(в каталоге была {model.get('latency_s')} c)")
        print(f"\n💬 Ответ:\n{answer[:1000]}")
        return 0

    print(f"\n😕 Ни одна из {len(tried_pool)} моделей не ответила: {', '.join(failures)}")
    print("   Попробуй позже (каталог обновляется каждые 12 часов) или увеличь --limit.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
