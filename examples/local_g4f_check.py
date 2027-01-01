#!/usr/bin/env python3
"""Проверить одну-две модели прямо сейчас, через сам g4f (без нашего CLI).

Запуск:  pip install g4f && python examples/local_g4f_check.py

Идея та же, что внутри Floop: короткий запрос "Reply with exactly: OK",
замер времени, проверка что ответ не пустой.
"""

import time

import g4f


def check(model_name: str, vision: bool = False) -> None:
    if vision:
        messages = [{"role": "user", "content": [
            {"type": "text", "text": "Look at this image. Reply with exactly: OK"},
            {"type": "image_url", "image_url": {"url":
                "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII="}},
        ]}]
    else:
        messages = [{"role": "user", "content": "Reply with exactly: OK"}]

    start = time.monotonic()
    try:
        response = g4f.Client().chat.completions.create(
            model=model_name, messages=messages, max_tokens=16)
        elapsed = time.monotonic() - start
        text = (response.choices[0].message.content or "").strip()
        print(f"{'✅' if text else '❌'} {model_name:<24} {elapsed:5.2f} c · ответ: {text[:60]!r}")
    except Exception as exc:
        print(f"❌ {model_name:<24} {type(exc).__name__}: {str(exc)[:120]}")


if __name__ == "__main__":
    check("gpt-4o-mini")
    check("gpt-4o", vision=True)
    print("\nХочешь проверить всё и сразу — запусти:  python -m floop --category vision")
