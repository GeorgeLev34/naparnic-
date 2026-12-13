# Напарник — запуск за 10 минут

1. `pip install -r requirements.txt`
2. Задайте переменные окружения (см. `.env.example`): `ADMIN_TOKEN`, а для Telegram — `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID`.
3. `python app.py` → http://localhost:5000
   - форма анкеты: `/`
   - очередь организатора: `/queue?token=ВАШ_ADMIN_TOKEN`
   - метрики и журнал событий: `/metrics?token=ВАШ_ADMIN_TOKEN`
4. Автотесты: `python tests/test_app.py` (8 проверок: ввод, повтор, сбой Telegram, права, метрики, сохранение).

## Telegram за 5 минут
1. В Telegram найдите @BotFather → `/newbot` → получите токен.
2. Создайте группу/чат, добавьте бота, напишите в чат любое сообщение.
3. Откройте `https://api.telegram.org/bot<ТОКЕН>/getUpdates` и найдите `chat.id`.
4. Задайте `TELEGRAM_TOKEN` и `TELEGRAM_CHAT_ID` в настройках хостинга. Токен не коммитьте в репозиторий.

## Публикация (нужна ссылка для сдачи)
Render / Railway / PythonAnywhere: загрузите репозиторий, команда запуска `gunicorn app:app` (добавьте gunicorn в requirements),
переменные окружения — в настройках сервиса. Для постоянного хранения подключите диск (volume) под файл БД.
Если хостинг сбрасывает файловую систему, замените SQLite на Postgres/Supabase.

## Замеры для ДЗ №3
Заполняйте `trials.csv` реальными минутами, затем `python analyze_trials.py`.
