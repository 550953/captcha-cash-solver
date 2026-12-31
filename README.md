# CaptchaCash Free Solver

Автоматический решатель капч для сервиса CaptchaCash (captchacash.top) без покупки платных ключей.

## Возможности

- Решает математические примеры, цветовые и фигурные капчи
- Умная обработка ошибки «Слишком быстро»
- Живая статистика в терминале (rich)
- Логирование в файл `solver.log`
- Полностью настраивается через переменные окружения
- Готов к запуску на Render Cron Job

## Быстрый старт

```bash
# 1. Клонировать / распаковать
cd captcha-cash-solver

# 2. Создать виртуальное окружение
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 3. Установить зависимости
pip install -r requirements.txt

# 4. Создать .env из примера
cp .env.example .env
# Отредактировать .env и вставить свой INIT_DATA

# 5. Запустить
python main.py
```

## Переменные окружения

| Переменная           | Описание                              | По умолчанию |
|----------------------|---------------------------------------|--------------|
| `INIT_DATA`          | Telegram WebApp init-data (обязательно) | —           |
| `TARGET_RUB`         | Целевой баланс для ETA                | 6900        |
| `SLEEP_BEFORE_SOLVE` | Пауза перед отправкой ответа (сек)    | 1.3         |
| `TOTAL`              | Количество капч за запуск             | 5000        |
| `MAX_RETRIES`        | Попытки при «Слишком быстро»          | 4           |

## Запуск на Render (Cron Job)

1. Создай **Cron Job**
2. В Environment добавь переменные из `.env.example`
3. Build Command: `pip install -r requirements.txt`
4. Start Command: `python main.py`

## Важно

- `INIT_DATA` — это сессия. Никогда не коммить `.env` в Git.
- Баланс может расти, но вывод средств на таких сервисах часто блокируется.
- Используй на свой страх и риск.
