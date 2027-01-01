<p align="center">
  <img src="assets/logo.svg" alt="Floop" width="150" height="150">
</p>

<h1 align="center">Floop — проверяльщик моделей g4f</h1>

<p align="center">
  <b>Живой каталог моделей <a href="https://pypi.org/project/g4f/">g4f</a>:</b> кто работает прямо сейчас,<br>
  какая модель самая быстрая и что умеет — текст, картинки (vision), генерация изображений, аудио и видео.
</p>

<p align="center">
  <a href="https://github.com/vxstream/Floop/actions/workflows/check-models.yml"><img src="https://github.com/vxstream/Floop/actions/workflows/check-models.yml/badge.svg" alt="Check g4f models"></a>
  <a href="https://github.com/vxstream/Floop/actions/workflows/ci.yml"><img src="https://github.com/vxstream/Floop/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/vxstream/Floop/tree/output"><img src="https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fvxstream%2FFloop%2Foutput%2Fsummary.json" alt="Моделей работает"></a>
  <img src="https://img.shields.io/badge/%D0%BE%D0%B1%D0%BD%D0%BE%D0%B2%D0%BB%D0%B5%D0%BD%D0%B8%D0%B5-каждые%2012%20%D1%87%D0%B0%D1%81%D0%BE%D0%B2-06B6D4" alt="Обновление каждые 12 часов">
</p>
<p align="center">
  <img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="Python 3.10+">
  <a href="https://pypi.org/project/g4f/"><img src="https://img.shields.io/pypi/v/g4f?label=g4f&color=7C3AED" alt="g4f на PyPI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="Лицензия MIT"></a>
</p>

---

## 🏆 Быстрые ссылки на свежие результаты

Каждые **12 часов** GitHub Actions прогоняет все модели и публикует итоги в ветку
**[`output`](https://github.com/vxstream/Floop/tree/output)** — рабочие модели сверху,
**отсортированы по скорости** (самая быстрая — первая):

| Категория | Что это | Ссылка |
|---|---|---|
| **Все модели** | полный список | [📄 all.md](https://github.com/vxstream/Floop/blob/output/categories/all.md) · [JSON](https://github.com/vxstream/Floop/blob/output/categories/all.json) |
| **💬 Текст** | обычный чат без картинок | [📄 text.md](https://github.com/vxstream/Floop/blob/output/categories/text.md) · [JSON](https://github.com/vxstream/Floop/blob/output/categories/text.json) |
| **👁 Vision** | понимают картинки | [📄 vision.md](https://github.com/vxstream/Floop/blob/output/categories/vision.md) · [JSON](https://github.com/vxstream/Floop/blob/output/categories/vision.json) |
| **🎨 Изображения** | генерация картинок | [📄 image.md](https://github.com/vxstream/Floop/blob/output/categories/image.md) · [JSON](https://github.com/vxstream/Floop/blob/output/categories/image.json) |
| **🔊 Аудио** | TTS / речь | [📄 audio.md](https://github.com/vxstream/Floop/blob/output/categories/audio.md) · [JSON](https://github.com/vxstream/Floop/blob/output/categories/audio.json) |
| **🎬 Видео** | генерация видео | [📄 video.md](https://github.com/vxstream/Floop/blob/output/categories/video.md) · [JSON](https://github.com/vxstream/Floop/blob/output/categories/video.json) |
| **🔧 Tool calling** | вызовы функций для агентов (проверяется вживую, в 3 этапа) | [📄 tools.md](https://github.com/vxstream/Floop/blob/output/categories/tools.md) · [JSON](https://github.com/vxstream/Floop/blob/output/categories/tools.json) |

Машиночитаемые файлы: [`results.json`](https://github.com/vxstream/Floop/blob/output/results.json) ·
[`summary.json`](https://github.com/vxstream/Floop/blob/output/summary.json) ·
[`history.jsonl`](https://github.com/vxstream/Floop/blob/output/history.jsonl)

## 🚀 Как пользоваться

### 1. Готовые результаты (ничего устанавливать не надо)

Самая быстрая vision-модель одной командой:

```bash
curl -s https://raw.githubusercontent.com/vxstream/Floop/output/categories/vision.json \
  | python3 -c "import json,sys; d=json.load(sys.stdin); r=d['results'][0]; print(r['name'], r['latency_s'], 'секунд')"
```

Или через `jq`:

```bash
curl -s https://raw.githubusercontent.com/vxstream/Floop/output/categories/all.json \
  | jq -r '[.results[] | select(.status=="working")][:5][] | "\(.name)\t\(.latency_s) c"'
```

### 2. Подобрать модель под задачу из Python

```python
import json, urllib.request

# категории уже отсортированы: сначала самые быстрые рабочие модели
url = "https://raw.githubusercontent.com/vxstream/Floop/output/categories/vision.json"
data = json.load(urllib.request.urlopen(url))

fastest = data["results"][0]
print(f"Бери {fastest['name']}: {fastest['latency_s']:.2f} c, "
      f"провайдеры: {', '.join(fastest['providers'])}")
```

Готовые скрипты в [`examples/`](examples/):

```bash
python examples/fastest_model.py vision        # 🏆 топ-1 (или --top 5)
python examples/pick_for_task.py --need image --max-seconds 10
python examples/local_g4f_check.py             # проверить модель вживую через сам g4f
```

### 3. Динамические примеры: скачал каталог → выбрал → спросил

Эти скрипты **не содержат названий моделей**: в рантайме скачивают свежий
каталог из ветки `output` (кэш — в `~/.cache/floop/`, TTL 1 час, `--refresh` — заново),
выбирают самую быструю рабочую под задачу и **сразу вызывают её через g4f**:

```bash
# 1) скачать каталог → выбрать топ-модель → спросить её
python examples/dynamic_pick_and_use.py --need vision --prompt "Что на картинке? Одним словом"
python examples/dynamic_pick_and_use.py --need text --prompt "Придумай haiku про осень" --max-seconds 5

# 2) топ-1 отвалилась? автоматически пробует следующую рабочую
python examples/dynamic_fallback.py --need text --prompt "Напиши короткий стих про осень" --limit 3

# агент с инструментами? динамически выбрать лучшую по tool calling:
python examples/dynamic_pick_and_use.py --need tools --prompt "Какая погода в Париже? Используй инструменты."

# 3) поиск по живому каталогу (g4f даже не нужен)
python examples/dynamic_search.py gemini --only-working
python examples/dynamic_search.py --category vision --max-seconds 10 --json
```

Общий загрузчик с кэшем — [`examples/_catalogue.py`](examples/_catalogue.py): его
можно импортировать в свой код (`load_category("vision")`, `pick_best(data)`) —
или просто скопировать три функции `load_json`/`working_models`/`pick_best` в свой скрипт.

### 4. Проверить модели самому, локально

```bash
pip install -r requirements.txt          # нужен только g4f

python -m floop --list                   # просто каталог, без запросов
python -m floop --category vision        # только vision-модели
python -m floop --models gpt-4o-mini,flux --timeout 15
python -m floop --no-live --out ./output # офлайн-каталог в output/
```

| Флаг | Что делает |
|---|---|
| `--category text\|vision\|image\|audio\|video\|tools\|all` | проверять только одну категорию (`tools` — чат-модели с проверкой вызовов функций) |
| `--models a,b,c` | конкретные модели через запятую |
| `--timeout 25` | таймаут одного запроса, сек |
| `--workers 6` | сколько проверок параллельно |
| `--retries 1` | повторные попытки при ошибке |
| `--sort latency\|tps\|name` | сортировка: по скорости, ток/с или имени |
| `--no-tool-check` | не проверять tool calling (быстрее; по умолчанию включено для text/vision) |
| `--list` / `--no-live` | каталог без живых запросов |

## 🧭 Как это устроено

```
g4f (PyPI)
  └─ discovery.py   достаёт каталог моделей из реестра g4f (адаптивно к версиям)
       └─ categories.py   разносит по корзинам: text / vision / image / audio / video
            └─ checker.py   живой пинг: крошечный запрос + замер времени (с таймаутом)
                 └─ report.py   сортировка по скорости → JSON + Markdown
                      └─ GitHub Actions каждые 12 ч → ветка output
```

- **Категории** — по классам g4f (`VisionModel`, `ImageModel`…) с фолбэком на имена моделей.
  Vision-модели также считаются текстовыми, а «первичная» категория решает, как их проверять вживую.
- **Проверка** — минимальный запрос (`Reply with exactly: OK`; для vision — с картинкой 1×1,
  для image — генерация маленькой картинки). Замеряется время ответа и грубая скорость (~ток/с).
- **🔧 Tool calling проверяется полностью**, а не «по паспорту»: модели даётся инструмент
  `get_weather(city)`, и она должна (1) **вызвать его по API** (`tool_calls`, сначала с форсированным
  `tool_choice`, потом с `auto`; вызов текстом/JSON тоже засчитывается, но отдельно), (2) **передать
  правильный город** в аргументах, (3) **использовать результат инструмента** в финальном ответе.
  Итог по каждой модели: `full` ✅ / `partial` 🟡 (native-вызов есть, но с огрехами) /
  `text_only` 📝 (только текстовый формат) / нет. Отдельная категория
  [tools](https://github.com/vxstream/Floop/blob/output/categories/tools.md) собирает всех, у кого
  признаки tool calling нашлись, — для агентов бери оттуда модели с уровнем `full`.
- **Сортировка** — рабочие модели идут первыми, от самой быстрой; не ответившие — списком ниже
  с причиной (таймаут / сеть / авторизация / нет провайдера…).
- **Дельта** — каждая проверка сравнивается с предыдущей: видно, какие модели «ожили» и «отвалились»
  (поле `delta_vs_previous` в `results.json`, строка в `history.jsonl`).

## 🗂 Структура репозитория

```
Floop/
├── floop/                  # сам проверяльщик
│   ├── discovery.py        # каталог моделей из g4f (любые версии)
│   ├── categories.py       # text / vision / image / audio / video
│   ├── checker.py          # живые проверки с таймаутами и параллельностью
│   ├── report.py           # JSON + Markdown, сортировка по скорости
│   └── cli.py              # python -m floop
├── examples/               # готовые рецепты для пользователей
├── tests/                  # тесты (офлайн, провайдеры замоканы)
├── scripts/check_models.py # та же проверка одним файлом
├── .github/workflows/
│   ├── check-models.yml    # ⏰ каждые 12 часов → ветка output
│   └── ci.yml              # тесты на каждый push в main
└── assets/logo.svg
```

Ветки: код — в **`main`**, результаты проверок — в **`output`**
(на каждый запуск — свежий коммит-снапшот, история собирается в `history.jsonl`).

Запустить проверку вручную: вкладка **Actions → Check g4f models → Run workflow**
(можно выбрать категорию, конкретные модели, таймаут и число воркеров).

## 🛠 Разработка

```bash
pip install -r requirements-dev.txt
python -m pytest -q                       # тесты без сети
python -m floop --no-live --out /tmp/out  # смоук-прогон каталога
```

## ⚠️ Дисклеймер

Floop ходит в те же бесплатные провайдеры, что и сам g4f, — они нестабильны:
модель может «работать» в 12:00 и отвалиться в 12:05. Скорости замерены
с GitHub-раннеров и у тебя дома будут другими. Актуальность данных —
[`history.jsonl`](https://github.com/vxstream/Floop/blob/output/history.jsonl):
смотри не только «сейчас работает», но и как часто модель работала в прошлых проверках.

## 📄 Лицензия

[MIT](LICENSE) · Сделано с помощью [g4f](https://pypi.org/project/g4f/) — все модели и провайдеры принадлежат их авторам.
