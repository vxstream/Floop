#!/usr/bin/env python3
"""Динамический пример №1: скачал каталог → выбрал модель → сразу спросил её.

Ни одного названия модели в коде: скрипт в рантайме скачивает свежий
`categories/<категория>.json` из ветки output, берёт самую быструю
рабочую модель под задачу и тут же вызывает её через g4f.

Примеры:
    python examples/dynamic_pick_and_use.py --need text --prompt "Придумай haiku про осень"
    python examples/dynamic_pick_and_use.py --need vision --prompt "Что на картинке?"
    python examples/dynamic_pick_and_use.py --need image --prompt "a red fox in snow"
    python examples/dynamic_pick_and_use.py --need text --max-seconds 5 --refresh

Нужны: интернет (или кэш ~/.cache/floop) и пакет g4f:  pip install g4f
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _catalogue import describe, load_category, pick_best, source_note  # noqa: E402

TINY_PNG = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII="
)


def _image_to_url(image: str | None) -> str:
    """URL/data:-строку оставляем как есть, локальный файл превращаем в data URI."""
    if not image:
        return TINY_PNG
    if image.startswith(("http://", "https://", "data:")):
        return image
    path = Path(image).expanduser()
    if path.exists():
        import base64
        import mimetypes

        mime = mimetypes.guess_type(path.name)[0] or "image/png"
        encoded = base64.b64encode(path.read_bytes()).decode()
        return f"data:{mime};base64,{encoded}"
    return image  # вдруг это всё-таки URL без схемы — провайдер разберётся


def ask_g4f(model_name: str, need: str, prompt: str, image: str | None,
            max_tokens: int) -> str:
    """Один вызов g4f выбранной динамически моделью. Бросает при ошибке."""
    import g4f

    client = g4f.Client()
    if need == "image":
        response = client.images.generate(prompt=prompt, model=model_name)
        data = getattr(response, "data", None) or []
        if not data:
            raise RuntimeError("Провайдер вернул пустой список картинок")
        first = data[0]
        return getattr(first, "url", None) or "(картинка сгенерирована, URL провайдер не отдал)"

    if need == "vision":
        content = [{"type": "text", "text": prompt},
                   {"type": "image_url", "image_url": {"url": image or TINY_PNG}}]
    else:
        content = prompt
    response = client.chat.completions.create(
        model=model_name,
        messages=[{"role": "user", "content": content}],
        max_tokens=max_tokens,
    )
    text = (response.choices[0].message.content or "").strip()
    if not text:
        raise RuntimeError("Модель вернула пустой ответ")
    return text


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--need", choices=["text", "vision", "image", "audio", "video", "tools"],
                        default="text", help="Категория задачи (tools — лучшая по tool calling)")
    parser.add_argument("--prompt", default="Reply with exactly: OK", help="Что спросить у модели")
    parser.add_argument("--image", default=None,
                        help="Картинка для vision: URL, путь или data:... (по умолчанию 1x1 PNG)")
    parser.add_argument("--model", default=None,
                        help="Не выбирать автоматически, а взять конкретную модель по имени")
    parser.add_argument("--max-seconds", type=float, default=None, help="Не медленнее, чем N секунд")
    parser.add_argument("--min-tps", type=float, default=None, help="Не меньше, чем N ток/с")
    parser.add_argument("--max-tokens", type=int, default=256)
    parser.add_argument("--refresh", action="store_true", help="Скачать каталог заново, игнорируя кэш")
    args = parser.parse_args(argv)

    try:
        data = load_category(args.need, refresh=args.refresh)
    except RuntimeError as exc:
        print(f"❌ {exc}", file=sys.stderr)
        return 2
    print(f"📥 Каталог «{args.need}» ({source_note(data)})")

    if args.model:
        match = next((r for r in data.get("results", []) if r.get("name") == args.model), None)
        if match is None:
            print(f"❌ Модели {args.model!r} нет в каталоге категории {args.need}", file=sys.stderr)
            return 1
        model = match
    else:
        model = pick_best(data, max_seconds=args.max_seconds, min_tps=args.min_tps)
        if model is None:
            print("😕 Рабочих моделей под такие условия не нашлось. Ослабь фильтры "
                  "(--max-seconds/--min-tps) или попробуй другую категорию.")
            return 1

    print(f"🎯 Выбрана динамически: {describe(model)}")
    if model.get("tool_calling_level") not in (None, "unknown"):
        print(f"   🔧 Tool calling: {model['tool_calling_level']}")
    print(f"💬 Вопрос: {args.prompt!r}")

    try:
        import g4f  # noqa: F401
    except ImportError:
        print("❌ Не установлен g4f. Поставь его:  pip install g4f", file=sys.stderr)
        return 3

    started = time.monotonic()
    try:
        answer = ask_g4f(model["name"], args.need, args.prompt, args.image, args.max_tokens)
    except Exception as exc:  # провайдеры падают красиво и не очень
        print(f"❌ {model['name']} не ответила: {type(exc).__name__}: {str(exc)[:300]}")
        print("   Совет: попробуй dynamic_fallback.py — он переберёт следующие модели сам.")
        return 1
    elapsed = time.monotonic() - started
    print(f"✅ {model['name']} ответила за {elapsed:.2f} c:\n{answer[:1000]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
