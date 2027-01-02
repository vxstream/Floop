# 📊 Floop — результаты проверки моделей g4f

🕒 Последняя проверка: **2027-01-02T18:06:02Z** · g4f `9.3.4` · работает **32** из **80**

🔁 С прошлой проверки: работали 30 → 32, ожили: gpt-oss-120b, mistral-small-3.1-24b, qwen-2.5-coder-32b, отвалились: flux-pro

## 🏆 Самая быстрая модель в каждой категории

| Категория | Работает | Самая быстрая | Скорость, с |
|-----------|----------|---------------|-------------|
| [Все модели](categories/all.md) | 32/80 | `gemini-3.5-flash-lite` | **1.42** |
| [Текстовые (чат)](categories/text.md) | 29/72 | `gemini-3.5-flash-lite` | **1.42** |
| [Vision (понимают картинки)](categories/vision.md) | 2/6 | `gpt-6.2-sol` | **3.38** |
| [Генерация изображений](categories/image.md) | 3/7 | `gpt-image` | **2.31** |
| [Аудио / TTS](categories/audio.md) | 0/1 | — | — |
| [Видео](categories/video.md) | 0/0 | — | — |
| [🔧 Tool calling (вызовы функций)](categories/tools.md) | 1/8 | `gpt-oss-120b` | **1.22** |

## 📁 Файлы

- [`results.json`](results.json) — все модели одним файлом (машиночитаемый)
- [`summary.json`](summary.json) — счётчики и бейджи
- [`history.jsonl`](history.jsonl) — одна строка на проверку
- `categories/<категория>.md` / `.json` — отдельно: [`all`](categories/all.md), [`text`](categories/text.md), [`vision`](categories/vision.md), [`image`](categories/image.md), [`audio`](categories/audio.md), [`video`](categories/video.md), [`tools`](categories/tools.md)

## 🚀 Использование

```python
import json, urllib.request

url = 'https://raw.githubusercontent.com/vxstream/Floop/output/categories/vision.json'
data = json.load(urllib.request.urlopen(url))
fastest = data['results'][0]          # уже отсортировано по скорости
print(fastest['name'], fastest['latency_s'], 'секунд')
```

---
Код проверяльщика: [vxstream/Floop](https://github.com/vxstream/Floop) (`main`) · эта ветка `output` обновляется автоматически каждые 12 часов через GitHub Actions.
