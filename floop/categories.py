"""Model categories: text / vision / image / audio / video.

Classification is based primarily on the g4f registry class
(``VisionModel``, ``ImageModel`` ... in g4f >= 9) with a name-pattern
fallback for older/plain ``Model`` entries. A model may belong to
several categories (vision models also do text); ``primary_category``
is the most specific one and decides how the model is probed live.
"""

from __future__ import annotations

import re
from typing import Iterable, List, Tuple

CATEGORIES: Tuple[str, ...] = ("text", "vision", "image", "audio", "video")

CATEGORY_TITLES = {
    "all": "Все модели",
    "text": "Текстовые (чат)",
    "vision": "Vision (понимают картинки)",
    "image": "Генерация изображений",
    "audio": "Аудио / TTS",
    "video": "Видео",
    # Не категория реестра, а проверенная пробой способность (см. checker.probe_tool_calling).
    "tools": "🔧 Tool calling (вызовы функций)",
}
# Most specific first: wins when several categories apply.
PRIMARY_PRIORITY: Tuple[str, ...] = ("video", "image", "audio", "vision", "text")

# Strong name patterns used only as a fallback / additional signal.
_PATTERNS = {
    "vision": re.compile(
        r"(vision|llava|-vl\b|_vl\b|vl-|multimodal|moondream|pixtral|"
        r"gemini|gpt-4o|gpt-5|gpt-6|claude|qwen.*vl|internvl|mina)", re.I
    ),
    "image": re.compile(
        r"(flux|dall[-_ ]?e|sd[-_]?xl|sdxl|stable[-_ ]?diffusion|imagen|"
        r"midjourney|seedream|recraft|ideogram|kolors|hidream|z[-_ ]?image|"
        r"gpt-image|nano-banana)", re.I
    ),
    "audio": re.compile(r"(tts|whisper|speech|audio|voice|bark|orpheus|kokoro)", re.I),
    "video": re.compile(
        r"(veo|sora|kling|pika|runway|luma|seedance|hailuo|minimax.*video|"
        r"wan[-_]?video|video)", re.I
    ),
}

_CLASS_TO_CATEGORY = {
    "VisionModel": "vision",
    "ImageModel": "image",
    "AudioModel": "audio",
    "VideoModel": "video",
}


def classify(model: object, name: str = "") -> Tuple[List[str], str]:
    """Return ``(categories, primary_category)`` for a g4f model object/name."""
    model_name = name or getattr(model, "name", "") or ""
    cats = set()

    cls_name = type(model).__name__ if model is not None else ""
    if cls_name in _CLASS_TO_CATEGORY:
        cats.add(_CLASS_TO_CATEGORY[cls_name])

    # Older g4f versions exposed capability flags on Model itself.
    for attr, cat in (("vision", "vision"), ("image", "image"),
                      ("audio", "audio"), ("video", "video")):
        if getattr(model, attr, False):
            cats.add(cat)

    for cat, pattern in _PATTERNS.items():
        if cat != "vision" and pattern.search(model_name):
            # Image/audio/video signals in the name are quite reliable.
            cats.add(cat)
        elif cat == "vision" and cls_name == "Model" and pattern.search(model_name):
            # For plain Model entries only strong vision hints upgrade it.
            if re.search(r"(vision|llava|-vl\b|_vl\b|vl-|multimodal|moondream|pixtral)", model_name, re.I):
                cats.add("vision")

    # Media-generation models are not chat models.
    if not (cats & {"image", "audio", "video"}):
        cats.add("text")
    if "vision" in cats:
        cats.add("text")  # vision models answer in text too

    ordered = [c for c in CATEGORIES if c in cats]
    primary = next((c for c in PRIMARY_PRIORITY if c in cats), "text")
    return ordered, primary


def filter_by_category(names: Iterable[str], category: str, classified: dict) -> List[str]:
    if category == "all":
        return list(names)
    return [n for n in names if category in classified.get(n, ([], ""))[0]]
