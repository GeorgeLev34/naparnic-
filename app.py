"""Напарник — MVP: анкеты для поиска пары на учебный проект, очередь организатора, метрики, Telegram."""
import os, json, ssl, sqlite3, statistics, urllib.request, urllib.error, uuid
from datetime import datetime, timezone
from flask import Flask, request, jsonify, render_template, g, abort

DB_PATH = os.environ.get("DB_PATH", "naparnik.db")
DATABASE_URL = os.environ.get("DATABASE_URL", "")   # если задан, используется Postgres (для хостинга)
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "change-me")
TG_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")      # хранить только в переменных окружения
TG_CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")
CATEGORIES = ["Курсовая", "Хакатон", "Стартап-проект", "Изучение языка", "Другое"]

app = Flask(__name__)

SCHEMA = [
"""CREATE TABLE IF NOT EXISTS requests(
  id {PK},
  number TEXT UNIQUE NOT NULL,
  idem_key TEXT UNIQUE NOT NULL,
  author TEXT NOT NULL, category TEXT NOT NULL, description TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'new',
  is_demo INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL, taken_at TEXT, done_at TEXT)""",
"""CREATE TABLE IF NOT EXISTS events(
  id {PK}, ts TEXT NOT NULL, type TEXT NOT NULL,
  request_number TEXT, details TEXT)""",
"""CREATE TABLE IF NOT EXISTS notifications(
  request_number TEXT PRIMARY KEY, status TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0, last_error TEXT, message_id TEXT, updated_at TEXT NOT NULL)""",
]
# status: new (ждёт) | in_progress (подбираем) | done (пара найдена); is_demo=1 — учебная запись
_inited = set()

class DB:
    """Единый интерфейс к SQLite (локально) и Postgres (на хостинге)."""
    def __init__(self):
        self.pg = bool(DATABASE_URL)
        if self.pg:
            import psycopg
            from psycopg.rows import dict_row
            self.conn = psycopg.connect(DATABASE_URL, row_factory=dict_row)
            self.errors = (psycopg.Error,)
        else:
            self.conn = sqlite3.connect(DB_PATH); self.conn.row_factory = sqlite3.Row
            self.errors = (sqlite3.Error,)
        key = DATABASE_URL or DB_PATH
        if key not in _inited:
            pk = "SERIAL PRIMARY KEY" if self.pg else "INTEGER PRIMARY KEY AUTOINCREMENT"
            for stmt in SCHEMA: self.conn.execute(stmt.replace("{PK}", pk))
            self.conn.commit(); _inited.add(key)
    def execute(self, sql, params=()):
        if self.pg: sql = sql.replace("?", "%s")
        return self.conn.execute(sql, params)
    def commit(self): self.conn.commit()
    def rollback(self): self.conn.rollback()
    def close(self): self.conn.close()


def now(): return datetime.now(timezone.utc).isoformat(timespec="seconds")

def db():
    if "db" not in g:
        g.db = DB()
    return g.db

@app.teardown_appcontext
def close_db(_):
    d = g.pop("db", None)
    if d: d.close()

def log_event(type_, number=None, details=""):
    db().execute("INSERT INTO events(ts,type,request_number,details) VALUES(?,?,?,?)",
                 (now(), type_, number, details)); db().commit()

def is_admin():
    return request.headers.get("X-Admin-Token") == ADMIN_TOKEN or request.args.get("token") == ADMIN_TOKEN

# ---------- Telegram-интеграция: 3 шага = сохранить -> отправить -> записать статус ----------
def send_telegram(text):
    """Возвращает message_id. Бросает исключение при ошибке. Переопределяется в тестах."""
    url = f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage"
    data = json.dumps({"chat_id": TG_CHAT, "text": text}).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        import certifi  # свежий набор сертификатов (решает ошибку на macOS)
        ctx = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=10, context=ctx) as r:
        body = json.load(r)
    if not body.get("ok"): raise RuntimeError(str(body))
    return str(body["result"]["message_id"])

def notify(number):
    """Идемпотентно: если уже 'sent', второе сообщение не отправляется."""
    d = db()
    row = d.execute("SELECT * FROM notifications WHERE request_number=?", (number,)).fetchone()
    if row and row["status"] == "sent":
        log_event("notify_duplicate_skipped", number); return "sent"
    req = d.execute("SELECT * FROM requests WHERE number=?", (number,)).fetchone()
    attempts = (row["attempts"] if row else 0) + 1
    if not (TG_TOKEN and TG_CHAT):
        status, err, mid = "skipped_no_config", "TELEGRAM_TOKEN/CHAT_ID не заданы", None
    elif not (TG_TOKEN.isascii() and TG_CHAT.isascii()) or " " in TG_TOKEN + TG_CHAT:
        status, err, mid = "failed", "TELEGRAM_TOKEN или CHAT_ID содержат русские буквы, «умные» кавычки или пробелы: вставьте настоящие значения", None
    else:
        try:
            mid = send_telegram(f"Новая анкета {number}: {req['category']}\n{req['description'][:200]}")
            status, err = "sent", None
        except Exception as e:  # сеть, неверный токен и т.д.
            status, err, mid = "failed", str(e)[:300], None
    d.execute("""INSERT INTO notifications(request_number,status,attempts,last_error,message_id,updated_at)
                 VALUES(?,?,?,?,?,?) ON CONFLICT(request_number) DO UPDATE SET
                 status=excluded.status,attempts=excluded.attempts,last_error=excluded.last_error,
                 message_id=excluded.message_id,updated_at=excluded.updated_at""",
              (number, status, attempts, err, mid, now()))
    d.commit(); log_event(f"notify_{status}", number, err or f"message_id={mid}")
    return status

# ---------- Заявки ----------
def validate(p):
    errs = {}
    author = (p.get("author") or "").strip()
    desc = (p.get("description") or "").strip()
    if not 2 <= len(author) <= 60: errs["author"] = "Укажите имя (2–60 символов)."
    if p.get("category") not in CATEGORIES: errs["category"] = "Выберите тип проекта из списка."
    if not 10 <= len(desc) <= 1000: errs["description"] = "Опишите навыки и кого ищете, добавьте контакт (10–1000 символов)."
    return errs

@app.post("/api/requests")
def create_request():
    p = request.get_json(silent=True) or request.form.to_dict()
    errs = validate(p)
    if errs: return jsonify(ok=False, errors=errs), 400
    key = p.get("idem_key") or str(uuid.uuid4())
    d = db()
    existing = d.execute("SELECT number FROM requests WHERE idem_key=?", (key,)).fetchone()
    if existing:  # повтор того же действия -> та же заявка
        log_event("request_duplicate", existing["number"])
        return jsonify(ok=True, number=existing["number"], duplicate=True), 200
    number = f"Н-{d.execute('SELECT COUNT(*) AS c FROM requests').fetchone()['c'] + 1:04d}"
    try:
        d.execute("""INSERT INTO requests(number,idem_key,author,category,description,is_demo,created_at)
                     VALUES(?,?,?,?,?,?,?)""",
                  (number, key, p["author"].strip(), p["category"], p["description"].strip(),
                   1 if str(p.get("is_demo")) in ("1", "true", "True", "on") else 0, now()))
        d.commit()
    except d.errors as e:
        d.rollback()
        again = d.execute("SELECT number FROM requests WHERE idem_key=?", (key,)).fetchone()
        if again:  # одновременный двойной клик: вторая попытка вставки упёрлась в уникальный ключ
            return jsonify(ok=True, number=again["number"], duplicate=True), 200
        log_event("save_failed", None, str(e)[:200])
        return jsonify(ok=False, errors={"_": "Не удалось сохранить анкету. Попробуйте ещё раз."}), 500
    log_event("request_created", number)
    status = notify(number)
    return jsonify(ok=True, number=number, notification=status), 201

@app.get("/api/requests/<number>")
def get_request(number):
    r = db().execute("SELECT number,category,status,created_at FROM requests WHERE number=?", (number,)).fetchone()
    if not r: abort(404)
    return jsonify(dict(r))

@app.get("/queue")
def queue():
    if not is_admin(): abort(403)
    rows = db().execute("SELECT * FROM requests ORDER BY id DESC").fetchall()
    return render_template("queue.html", rows=rows, token=request.args.get("token", ""))

@app.post("/api/requests/<number>/status")
def set_status(number):
    if not is_admin(): abort(403)
    new = (request.get_json(silent=True) or request.form).get("status")
    if new not in ("in_progress", "done"): return jsonify(ok=False, error="bad status"), 400
    col = "taken_at" if new == "in_progress" else "done_at"
    cur = db().execute(f"UPDATE requests SET status=?, {col}=COALESCE({col},?) WHERE number=?", (new, now(), number))
    db().commit()
    if cur.rowcount == 0: abort(404)
    log_event(f"status_{new}", number)
    return jsonify(ok=True)

@app.post("/api/notifications/<number>/retry")
def retry(number):
    if not is_admin(): abort(403)
    return jsonify(ok=True, status=notify(number))

# ---------- Метрики (считаются по исходным записям; учебные записи исключены) ----------
def compute_metrics():
    d = db()
    real = d.execute("SELECT * FROM requests WHERE is_demo=0").fetchall()
    total = len(real)
    done = sum(1 for r in real if r["status"] == "done")
    waits = [(datetime.fromisoformat(r["taken_at"]) - datetime.fromisoformat(r["created_at"])).total_seconds() / 60
             for r in real if r["taken_at"]]
    n_ok = d.execute("""SELECT COUNT(*) AS c FROM notifications n JOIN requests r ON r.number=n.request_number
                        WHERE r.is_demo=0 AND n.status='sent'""").fetchone()["c"]
    return {
        "requests_total": total,
        "done_share_pct": round(100 * done / total, 1) if total else None,
        "median_minutes_to_take": round(statistics.median(waits), 1) if waits else None,
        "notification_success_pct": round(100 * n_ok / total, 1) if total else None,
        "demo_records_excluded": d.execute("SELECT COUNT(*) AS c FROM requests WHERE is_demo=1").fetchone()["c"],
    }

@app.get("/api/metrics")
def metrics_api():
    if not is_admin(): abort(403)
    return jsonify(compute_metrics())

@app.get("/metrics")
def metrics_page():
    if not is_admin(): abort(403)
    ev = db().execute("SELECT * FROM events ORDER BY id DESC LIMIT 50").fetchall()
    return render_template("metrics.html", m=compute_metrics(), events=ev)

@app.get("/")
def index():
    return render_template("index.html", categories=CATEGORIES)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
