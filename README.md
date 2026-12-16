<<<<<<< HEAD

=======
# Напарник — сервис поиска напарника для учебного проекта

Студент заполняет анкету, организатор подбирает пару в очереди, о новых анкетах приходит уведомление в Telegram.

## Локальный запуск
1. `python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt`
2. `PORT=5001 python app.py` → http://localhost:5001 (на Mac порт 5000 занят AirPlay)
   - форма анкеты: `/`
   - очередь организатора: `/queue?token=ВАШ_ADMIN_TOKEN`
   - метрики и журнал событий: `/metrics?token=ВАШ_ADMIN_TOKEN`
3. Автотесты: `python tests/test_app.py` (8 проверок). На Postgres: `TEST_DATABASE_URL=... python tests/test_app.py`.

Локально данные хранятся в файле SQLite. Если задана переменная `DATABASE_URL`, приложение использует Postgres.

## Переменные окружения (задавать в настройках хостинга, не в коде)
| Переменная | Что это |
|---|---|
| `ADMIN_TOKEN` | пароль для очереди и метрик |
| `TELEGRAM_TOKEN` | токен бота от @BotFather |
| `TELEGRAM_CHAT_ID` | id чата для уведомлений |
| `DATABASE_URL` | адрес Postgres (на хостинге) |
| `PYTHON_VERSION` | `3.12.3` (для Render) |

## Telegram
1. @BotFather → `/newbot` → получить токен.
2. Нажать Start у бота, написать ему сообщение, открыть `https://api.telegram.org/bot<ТОКЕН>/getUpdates` и найти `chat.id`.
3. Токен нельзя хранить в репозитории.

## Деплой на Render
- Web Service: Build `pip install -r requirements.txt`, Start `gunicorn app:app`, тариф Free.
- База: Render Postgres (Free), в Web Service указать `DATABASE_URL` = Internal Database URL.
- Бесплатный Web Service засыпает через 15 минут простоя (первый запрос после этого около минуты), локальные файлы на нём не сохраняются, поэтому используется Postgres.

## Замеры для ДЗ №3
Заполните `trials.csv` реальными минутами, затем `python analyze_trials.py`.
>>>>>>> db55899 (Поддержка Postgres для хостинга)
