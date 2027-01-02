# Генерация изображений

🕒 Проверка: `2027-01-02T18:06:02Z` · g4f `9.3.4` · работает **3** из **7**

## ⚡ Рабочие модели (сначала самые быстрые)

| # | Модель | Провайдер | Скорость, с | ~ток/с | Ответ |
|---|--------|-----------|-------------|--------|-------|
| 🥇 | `gpt-image` | PollinationsImage | **2.31** | 1.3 | image generated |
| 🥈 | `sdxl-turbo` | HuggingFaceMedia, PollinationsImage | **6.55** | 0.5 | image generated |
| 🥉 | `flux` | HuggingFaceMedia, PollinationsImage, Together, HuggingSpace | **23.79** | 0.1 | image generated |

## ❌ Не ответили

| Модель | Статус | Причина |
|--------|--------|---------|
| `dall-e-3` | failed | MissingAuthError: OpenaiAccount: browser login failed: Failed to start shared Chrome on port 51625: [2460:2513:0102/180007.428062:ERROR:dbus |
| `flux-kontext` | failed | RateLimitError: Response 429: HTML content |
| `flux-pro` | failed | MissingAuthError: Add a "api_key" |
| `sd-3.5-large` | failed | ClientResponseError: 503, message='Service Unavailable', url='https://stabilityai-stable-diffusion-3-5-large.hf.space/gradio_api/call/infer' |

---
Сгенерировано [Floop](https://github.com/vxstream/Floop) · [все результаты](https://github.com/vxstream/Floop/tree/output) · обновление каждые 12 часов
