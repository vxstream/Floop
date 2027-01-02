# 🔧 Tool calling (вызовы функций)

🕒 Проверка: `2027-01-02T18:06:02Z` · g4f `9.3.4` · native tool_calls: **1** · показывают вызов текстом: **7** · всего с признаками tool calling: **8**

Проверка полная, в три этапа: модель должна **вызвать инструмент** `get_weather` по настоящему API (или текстом/JSON), **передать правильный город** в аргументах, а после ответа инструмента — **использовать его результат** в финальном ответе.

| # | Модель | Уровень | Инструмент | Аргументы | Tool-вызов, с | Полный цикл |
|---|--------|---------|------------|-----------|---------------|-------------|
| 1 | `gpt-oss-120b` | 🟡 native, но с огрехами | `get_weather` | {"city": "Paris"} | 1.22 | ❌ |
| 2 | `llama-4-scout` | 📝 только текстом/JSON | `get_weather` | {} | 8.41 | ✅ |
| 3 | `llama-3-8b` | 📝 только текстом/JSON | `get_weather` | {} | 8.60 | ✅ |
| 4 | `qwen-2.5-coder-32b` | 📝 только текстом/JSON | `get_weather` | {} | 9.07 | ✅ |
| 5 | `llama-3.2-1b` | 📝 только текстом/JSON | `get_weather` | {} | 9.58 | ✅ |
| 6 | `llama-2-7b` | 📝 только текстом/JSON | `get_weather` | {} | 9.76 | ✅ |
| 7 | `llama-3.2-3b` | 📝 только текстом/JSON | `get_weather` | {} | 10.58 | ✅ |
| 8 | `llama-3.3-70b` | 📝 только текстом/JSON | `get_weather` | {} | 14.82 | ✅ |

## ⚠️ Детали по моделям с огрехами

- `gpt-oss-120b` (🟡 native, но с огрехами): Follow-up answer did not use the tool result (no '21')
- `llama-4-scout` (📝 только текстом/JSON): Arguments did not contain city=Paris
- `llama-3-8b` (📝 только текстом/JSON): Arguments did not contain city=Paris
- `qwen-2.5-coder-32b` (📝 только текстом/JSON): Arguments did not contain city=Paris
- `llama-3.2-1b` (📝 только текстом/JSON): Arguments did not contain city=Paris
- `llama-2-7b` (📝 только текстом/JSON): Arguments did not contain city=Paris
- `llama-3.2-3b` (📝 только текстом/JSON): Arguments did not contain city=Paris
- `llama-3.3-70b` (📝 только текстом/JSON): Arguments did not contain city=Paris

---
Сгенерировано [Floop](https://github.com/vxstream/Floop) · [все результаты](https://github.com/vxstream/Floop/tree/output) · обновление каждые 12 часов
