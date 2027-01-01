"""Floop command line: check g4f models and write reports."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .categories import CATEGORY_TITLES, CATEGORIES
from .checker import check_models, skipped_result


def _g4f_version() -> str:
    try:
        from importlib.metadata import version

        return version("g4f")
    except Exception:
        pass
    try:
        import g4f

        value = getattr(g4f, "__version__", None)
        return value if isinstance(value, str) and value else "unknown"
    except Exception:
        return "unknown"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="floop",
        description="Проверяльщик моделей g4f: скорость, доступность, категории.",
    )
    p.add_argument("--out", default="output", help="Куда писать результаты (по умолчанию: output/)")
    p.add_argument("--category", choices=["all", *CATEGORIES, "tools"], default="all",
                   help="Проверять только одну категорию (по умолчанию: все модели). "
                        "tools — только чат-модели, с полной проверкой tool calling")
    p.add_argument("--models", default="",
                   help="Список моделей через запятую (например: gpt-4o-mini,flux). "
                        "Имеет приоритет над --category.")
    p.add_argument("--timeout", type=float, default=25.0,
                   help="Таймаут одного запроса, секунд (по умолчанию: 25)")
    p.add_argument("--workers", type=int, default=6,
                   help="Параллельных проверок (по умолчанию: 6)")
    p.add_argument("--retries", type=int, default=0,
                   help="Повторных попыток при ошибке (по умолчанию: 0)")
    p.add_argument("--limit", type=int, default=0,
                   help="Проверить не больше N моделей (0 = без лимита)")
    p.add_argument("--sort", choices=["latency", "tps", "name"], default="latency",
                   help="Сортировка рабочих моделей: по времени ответа, токам/с или имени")
    p.add_argument("--no-tool-check", dest="tool_check", action="store_false",
                   help="Не проверять tool calling (быстрее; по умолчанию проверка включена "
                        "для текстовых и vision-моделей)")
    p.add_argument("--no-live", action="store_true",
                   help="Только каталог моделей, без живых запросов (быстро, офлайн)")
    p.add_argument("--list", action="store_true",
                   help="Показать каталог моделей и выйти, ничего не проверяя")
    p.add_argument("--previous", default="",
                   help="Прошлый results.json — посчитать дельту (ожили/отвалились)")
    p.add_argument("--history-file", default="",
                   help="Существующий history.jsonl — дописать строку новой проверки")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    try:
        from .discovery import discover_models
        catalogue = discover_models()
    except ImportError:
        print("❌ Пакет g4f не установлен. Поставь его:  pip install g4f", file=sys.stderr)
        return 2
    if not catalogue:
        print("❌ Не нашёл ни одной модели в установленном g4f.", file=sys.stderr)
        return 2

    by_name = {m.name: m for m in catalogue}

    if args.list:
        print(f"📚 В g4f {len(catalogue)} моделей:")
        for m in catalogue:
            cats = ",".join(m.categories)
            print(f"  {m.name:<32} [{cats}]  {', '.join(m.providers) or m.base_provider}")
        return 0

    if args.models:
        wanted = [s.strip() for s in args.models.split(",") if s.strip()]
        missing = [n for n in wanted if n not in by_name]
        if missing:
            print(f"⚠️  Не нашёл в каталоге g4f: {', '.join(missing)} (проверяю как есть)")
        selected = [by_name.get(n) or n for n in wanted]
    elif args.category == "tools":
        # Tool calling есть смысл проверять только у чат-моделей;
        # генераторы картинок/аудио его по API не умеют в принципе.
        selected = [m for m in catalogue if m.primary_category in ("text", "vision")]
    elif args.category != "all":
        selected = [m for m in catalogue if args.category in m.categories]
    else:
        selected = list(catalogue)

    if args.limit:
        selected = selected[: args.limit]
    if not selected:
        print("❌ После фильтров список моделей пуст.", file=sys.stderr)
        return 2

    print(f"🔎 Проверяю {len(selected)} моделей "
          f"(таймаут {args.timeout:g}с, воркеров {args.workers})…")

    if args.no_live:
        results = [skipped_result(m, "live check disabled (--no-live)") for m in selected]
    else:
        def _progress(result, done, total):
            mark = {"working": "✅", "timeout": "⏱️ ", "failed": "❌", "skipped": "⏭️ "}.get(
                result.get("status"), "?")
            extra = f" {result['latency_s']:.2f}с" if result.get("latency_s") is not None else ""
            tool_mark = {"full": " 🔧full", "partial": " 🔧partial",
                         "text_only": " 🔧text"}.get(result.get("tool_calling_level"), "")
            print(f"  [{done}/{total}] {mark} {result['name']}{extra}{tool_mark}", flush=True)

        results = check_models(selected, timeout=args.timeout, workers=args.workers,
                               retries=args.retries, tool_check=args.tool_check,
                               on_result=_progress)

    previous = None
    if args.previous and Path(args.previous).exists():
        try:
            previous = json.loads(Path(args.previous).read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"⚠️  Не смог прочитать --previous: {exc}")

    history_lines = []
    if args.history_file and Path(args.history_file).exists():
        history_lines = Path(args.history_file).read_text(encoding="utf-8").splitlines()

    from .report import build_payload, write_outputs
    payload = build_payload(
        results,
        g4f_version=_g4f_version(),
        sort=args.sort,
        previous=previous,
        category_filter=args.category,
        models_filter=args.models,
    )
    written = write_outputs(args.out, payload, sort=args.sort, history_lines=history_lines)

    working = payload["working"]
    print(f"\n🎉 Готово: работает {working}/{payload['total']} "
          f"(упало {payload['failed']}, пропущено {payload['skipped']})")
    for cat in ("all",) + CATEGORIES + ("tools",):
        info = payload["by_category"][cat]
        fastest = info["fastest"]
        title = CATEGORY_TITLES[cat]
        note = f"⚡ {fastest['name']} — {fastest['latency_s']:.2f}с" if fastest else "нет рабочих"
        print(f"   {title}: {info['working']}/{info['total']} · {note}")
    print(f"📁 Результаты: {args.out}/ (главное: {written['readme']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
