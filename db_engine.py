"""Batua database layer.

Works with two backends:
  * PostgreSQL (Supabase) when the DATABASE_URL environment variable is set  -> used on Render
  * SQLite file (data/kharcha_local.db) otherwise                             -> used for local runs

Every person has their own row in "users", and every data table carries a user_id.
All reads and writes here take the user id (uid), so one person never sees another's data.

Backups are stored inside the database itself (table app_backups), so they survive
Render restarts/deploys (Render free plan has no persistent disk).
"""
from __future__ import annotations
import os
import re
import json
import math
import sqlite3
import tempfile
from datetime import datetime
from contextlib import contextmanager
from zoneinfo import ZoneInfo

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
SEED_FILE = os.path.join(BASE_DIR, "seed_data.json")
DB_PATH = os.path.join(DATA_DIR, "kharcha_local.db")
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
USE_PG = DATABASE_URL.startswith(("postgres://", "postgresql://"))
TZ = ZoneInfo(os.environ.get("APP_TIMEZONE", "Asia/Kolkata"))

MAX_AUTO_BACKUPS = int(os.environ.get("MAX_AUTO_BACKUPS", "40"))

if USE_PG:
    import psycopg
    from psycopg.rows import dict_row


def now() -> datetime:
    return datetime.now(TZ).replace(tzinfo=None)


# ---------------------------------------------------------------------------
# Connection wrapper: same API (conn.execute(sql, params).fetchone()/fetchall())
# for SQLite and PostgreSQL. SQL is written in SQLite dialect with "?" params
# and translated for PostgreSQL.
# ---------------------------------------------------------------------------
_CONFLICT_KEYS = {
    "user_settings": ("user_id", "key"),
    "user_categories": ("user_id", "name"),
    "user_payment_modes": ("user_id", "name"),
    "user_kitchen_items": ("user_id", "name"),
    "user_daily_items": ("user_id", "name"),
}


def _to_pg(sql: str) -> str:
    s = sql
    m = re.match(r"\s*INSERT\s+OR\s+(IGNORE|REPLACE)\s+INTO\s+(\w+)\s*\(([^)]*)\)", s, re.I)
    if m:
        mode, table, cols = m.group(1).upper(), m.group(2), [c.strip() for c in m.group(3).split(",")]
        keys = _CONFLICT_KEYS[table]
        target = ", ".join(keys)
        s = re.sub(r"INSERT\s+OR\s+(IGNORE|REPLACE)\s+INTO", "INSERT INTO", s, count=1, flags=re.I)
        if mode == "IGNORE":
            s += f" ON CONFLICT ({target}) DO NOTHING"
        else:
            upd = ", ".join(f"{c}=EXCLUDED.{c}" for c in cols if c not in keys)
            s += f" ON CONFLICT ({target}) DO UPDATE SET {upd}"
    return s.replace("%", "%%").replace("?", "%s")


class _Conn:
    def __init__(self, raw):
        self.raw = raw

    def execute(self, sql, params=()):
        if USE_PG:
            cur = self.raw.cursor()
            cur.execute(_to_pg(sql), params)
            return cur
        return self.raw.execute(sql, params)


def _pg_connect():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row, prepare_threshold=None, connect_timeout=15)


@contextmanager
def get_conn():
    if USE_PG:
        raw = _pg_connect()
    else:
        os.makedirs(DATA_DIR, exist_ok=True)
        raw = sqlite3.connect(DB_PATH, timeout=15.0)
        raw.row_factory = sqlite3.Row
        raw.execute("PRAGMA journal_mode=WAL;")
        raw.execute("PRAGMA foreign_keys=ON;")
    try:
        yield _Conn(raw)
        raw.commit()
    except Exception:
        raw.rollback()
        raise
    finally:
        raw.close()


def _first(row):
    """First column of a row (works for sqlite Row and psycopg dict rows)."""
    if row is None:
        return None
    if isinstance(row, dict):
        return next(iter(row.values()))
    return row[0]


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------
OWNER_ID = 1  # the first account: the admin, who also owns all data from before profiles existed
OWNER_USERNAME = os.environ.get("OWNER_USERNAME", "sandy").strip().lower()
OWNER_NAME = os.environ.get("OWNER_NAME", "Sandy").strip()

LOG_TABLES = ["expense_log", "daily_kharcha", "grocery_list", "len_den"]
LIST_TABLES = ["user_categories", "user_payment_modes", "user_kitchen_items", "user_daily_items"]
TABLES = ["users", "user_sessions", "user_settings", *LIST_TABLES, *LOG_TABLES, "app_backups"]


def _schema_sql() -> list[str]:
    pk = "BIGSERIAL PRIMARY KEY" if USE_PG else "INTEGER PRIMARY KEY AUTOINCREMENT"
    real = "DOUBLE PRECISION" if USE_PG else "REAL"
    uid = "user_id BIGINT NOT NULL"
    return [
        f"CREATE TABLE IF NOT EXISTS users (id {pk}, username TEXT UNIQUE NOT NULL, name TEXT NOT NULL, password_hash TEXT NOT NULL DEFAULT '', role TEXT NOT NULL DEFAULT 'user', status TEXT NOT NULL DEFAULT 'active', theme TEXT NOT NULL DEFAULT 'hara', failed_logins INTEGER NOT NULL DEFAULT 0, locked_until BIGINT NOT NULL DEFAULT 0, created_at TEXT NOT NULL)",
        f"CREATE TABLE IF NOT EXISTS user_sessions (token_hash TEXT PRIMARY KEY, {uid}, expires_at BIGINT NOT NULL)",
        f"CREATE TABLE IF NOT EXISTS user_settings ({uid}, key TEXT NOT NULL, value TEXT NOT NULL, PRIMARY KEY (user_id, key))",
        f"CREATE TABLE IF NOT EXISTS user_categories (id {pk}, {uid}, name TEXT NOT NULL, budget_limit {real} DEFAULT 0, sort_order INTEGER DEFAULT 0, UNIQUE (user_id, name))",
        f"CREATE TABLE IF NOT EXISTS user_payment_modes (id {pk}, {uid}, name TEXT NOT NULL, UNIQUE (user_id, name))",
        f"CREATE TABLE IF NOT EXISTS user_kitchen_items (id {pk}, {uid}, name TEXT NOT NULL, category TEXT NOT NULL, unit TEXT NOT NULL, UNIQUE (user_id, name))",
        f"CREATE TABLE IF NOT EXISTS user_daily_items (id {pk}, {uid}, name TEXT NOT NULL, category TEXT NOT NULL, UNIQUE (user_id, name))",
        f"CREATE TABLE IF NOT EXISTS expense_log (id {pk}, date TEXT NOT NULL, category TEXT NOT NULL, description TEXT DEFAULT '', payment_mode TEXT DEFAULT 'UPI', amount {real})",
        f"CREATE TABLE IF NOT EXISTS daily_kharcha (id {pk}, date TEXT NOT NULL, item_name TEXT NOT NULL, category TEXT NOT NULL, description TEXT DEFAULT '', payment_mode TEXT DEFAULT 'UPI', amount {real} NOT NULL)",
        f"CREATE TABLE IF NOT EXISTS grocery_list (id {pk}, date TEXT NOT NULL, item_name TEXT NOT NULL, quantity {real} NOT NULL, unit TEXT DEFAULT '', total_price {real} NOT NULL, category TEXT DEFAULT 'Other', notes TEXT DEFAULT '')",
        f"CREATE TABLE IF NOT EXISTS len_den (id {pk}, date TEXT NOT NULL, person_name TEXT NOT NULL, type TEXT NOT NULL, amount {real} NOT NULL, payment_mode TEXT DEFAULT 'UPI', expected_return_date TEXT DEFAULT '', notes TEXT DEFAULT '')",
        f"CREATE TABLE IF NOT EXISTS app_backups (id {pk}, filename TEXT UNIQUE NOT NULL, mode TEXT NOT NULL, created_at TEXT NOT NULL, payload TEXT NOT NULL)",
    ]


def _table_names(conn) -> set:
    if USE_PG:
        return {r["table_name"] for r in conn.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = current_schema()").fetchall()}
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}


def _add_user_column(conn, table: str):
    """Give an older table a user_id. Rows that were already there belong to the owner."""
    if USE_PG:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS user_id BIGINT NOT NULL DEFAULT {OWNER_ID}")
    elif "user_id" not in {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN user_id BIGINT NOT NULL DEFAULT {OWNER_ID}")


def _copy_single_user_lists(conn):
    """Copy settings and lists from the tables used before profiles existed.

    The old tables are left exactly as they were, so the previous version of the
    app can be put back at any time.
    """
    conn.execute("INSERT INTO user_settings (user_id, key, value) SELECT ?, key, value FROM app_settings", (OWNER_ID,))
    conn.execute("INSERT INTO user_categories (user_id, name, budget_limit, sort_order) SELECT ?, name, budget_limit, sort_order FROM expense_categories ORDER BY sort_order, id", (OWNER_ID,))
    conn.execute("INSERT INTO user_payment_modes (user_id, name) SELECT ?, name FROM payment_modes ORDER BY id", (OWNER_ID,))
    conn.execute("INSERT INTO user_kitchen_items (user_id, name, category, unit) SELECT ?, name, category, unit FROM kitchen_items ORDER BY id", (OWNER_ID,))
    conn.execute("INSERT INTO user_daily_items (user_id, name, category) SELECT ?, name, category FROM daily_items ORDER BY id", (OWNER_ID,))


def init_db():
    """Create or upgrade the tables. Runs in one transaction: it finishes fully or changes nothing."""
    with get_conn() as conn:
        # Two servers may start together on Vercel: the second waits here, then finds the work done.
        conn.execute("SELECT pg_advisory_xact_lock(726871)" if USE_PG else "BEGIN IMMEDIATE")
        had = _table_names(conn)
        for stmt in _schema_sql():
            conn.execute(stmt)
        for t in [*LOG_TABLES, "app_backups"]:
            _add_user_column(conn, t)
        if USE_PG:
            # Supabase exposes the public schema over its REST API; keep these tables private.
            for t in TABLES:
                conn.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
        if conn.execute("SELECT id FROM users WHERE id = ?", (OWNER_ID,)).fetchone():
            return
        # The empty password_hash means: the owner logs in with APP_PASSWORD until they set their own.
        conn.execute("INSERT INTO users (id, username, name, role, status, created_at) VALUES (?, ?, ?, 'admin', 'active', ?)",
                     (OWNER_ID, OWNER_USERNAME, OWNER_NAME, now().strftime("%Y-%m-%d %H:%M:%S")))
        if USE_PG:
            conn.execute("SELECT setval(pg_get_serial_sequence('users', 'id'), ?)", (OWNER_ID,))
        old_lists = {"app_settings", "expense_categories", "payment_modes", "kitchen_items", "daily_items"}
        if old_lists <= had and _first(conn.execute("SELECT COUNT(*) FROM expense_categories").fetchone()):
            _copy_single_user_lists(conn)
        else:
            seed_lists(conn, OWNER_ID)


def seed_lists(conn, uid: int):
    """Starter categories and items for a new account."""
    with open(SEED_FILE, "r", encoding="utf-8") as f:
        seed = json.load(f)
    seed["settings"] = {"monthly_salary": 0, "monthly_budget_limit": 0}
    _populate_from_dict(conn, uid, seed)


def check_db_integrity() -> tuple[bool, str]:
    try:
        with get_conn() as conn:
            res = "ok" if USE_PG else _first(conn.execute("PRAGMA integrity_check;").fetchone())
            tables = _table_names(conn)
        if str(res).lower() == "ok" and set(TABLES).issubset(tables):
            return True, "OK"
        return False, f"Integrity check failed: {res}"
    except Exception as e:
        return False, str(e)


def number(v) -> float:
    n = float(v)
    if not math.isfinite(n):
        raise ValueError("Amount sahi number nahi hai")
    return n


def _populate_from_dict(conn, uid: int, data: dict):
    settings = data.get("settings") or {}
    for key in ("monthly_salary", "monthly_budget_limit"):
        if key in settings:
            conn.execute("INSERT OR REPLACE INTO user_settings (user_id, key, value) VALUES (?, ?, ?)", (uid, key, str(number(settings[key] or 0))))

    for idx, c in enumerate(data.get("expense_categories", [])):
        if isinstance(c, dict):
            conn.execute("INSERT OR IGNORE INTO user_categories (user_id, name, budget_limit, sort_order) VALUES (?, ?, ?, ?)", (uid, c["name"], number(c.get("budget_limit") or 0), idx))
        else:
            conn.execute("INSERT OR IGNORE INTO user_categories (user_id, name, budget_limit, sort_order) VALUES (?, ?, ?, ?)", (uid, str(c), 0.0, idx))

    for pm in data.get("payment_modes", ["UPI", "Cash", "Credit Card", "Debit Card", "Bank Transfer", "Wallet"]):
        conn.execute("INSERT OR IGNORE INTO user_payment_modes (user_id, name) VALUES (?, ?)", (uid, pm))

    kit_map = {}
    for it in data.get("kitchen_items", []):
        kit_map[it["name"]] = (it.get("category", "Other"), it.get("unit", "Piece"))
        conn.execute("INSERT OR IGNORE INTO user_kitchen_items (user_id, name, category, unit) VALUES (?, ?, ?, ?)", (uid, it["name"], it.get("category", "Other"), it.get("unit", "Piece")))

    for it in data.get("daily_items", []):
        conn.execute("INSERT OR IGNORE INTO user_daily_items (user_id, name, category) VALUES (?, ?, ?)", (uid, it["name"], it.get("category", "Other Expenses")))

    for row in data.get("expense_log", []):
        amt = row.get("amount")
        amt_val = number(amt) if amt is not None and str(amt).strip() != "" else None
        conn.execute(
            "INSERT INTO expense_log (user_id, date, category, description, payment_mode, amount) VALUES (?, ?, ?, ?, ?, ?)",
            (uid, row.get("date", ""), row.get("category", ""), row.get("description", ""), row.get("payment_mode", "UPI"), amt_val))

    for row in data.get("daily_kharcha", []):
        conn.execute(
            "INSERT INTO daily_kharcha (user_id, date, item_name, category, description, payment_mode, amount) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (uid, row.get("date", ""), row.get("item_name", ""), row.get("category", "Other Expenses"), row.get("description", ""), row.get("payment_mode", "UPI"), number(row.get("amount") or 0)))

    for row in data.get("grocery_list", []):
        cat, unit = kit_map.get(row.get("item_name", ""), (row.get("category", "Other"), row.get("unit", "Piece")))
        if row.get("category"):
            cat = row["category"]
        if row.get("unit"):
            unit = row["unit"]
        conn.execute(
            "INSERT INTO grocery_list (user_id, date, item_name, quantity, unit, total_price, category, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (uid, row.get("date", ""), row.get("item_name", ""), number(row.get("quantity") or 0), unit, number(row.get("total_price") or 0), cat, row.get("notes", "")))

    for row in data.get("len_den", []):
        conn.execute(
            "INSERT INTO len_den (user_id, date, person_name, type, amount, payment_mode, expected_return_date, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (uid, row.get("date", ""), row.get("person_name", ""), row.get("type", "Diya (Given)"), number(row.get("amount") or 0), row.get("payment_mode", "UPI"), row.get("expected_return_date", ""), row.get("notes", "")))


def month_label(date_str: str) -> str:
    if not date_str:
        return ""
    try:
        return datetime.strptime(str(date_str)[:10], "%Y-%m-%d").strftime("%b-%Y")
    except Exception:
        return ""


def _rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def _read_tables(conn, uid: int | None) -> dict:
    """All data of one person. uid=None reads an uploaded .db made before profiles existed."""
    if uid is None:
        prefix, categories, where, args = "", "expense_categories", "", ()
        settings_table = "app_settings"
    else:
        prefix, categories, where, args = "user_", "user_categories", "WHERE user_id = ?", (uid,)
        settings_table = "user_settings"

    def rows(cols, table, order):
        return _rows(conn, f"SELECT {cols} FROM {table} {where} ORDER BY {order}", args)

    settings = {r["key"]: r["value"] for r in rows("key, value", settings_table, "key")}
    return {
        "settings": {
            "monthly_salary": float(settings.get("monthly_salary", 0)),
            "monthly_budget_limit": float(settings.get("monthly_budget_limit", 0)),
        },
        "expense_categories": rows("id, name, budget_limit, sort_order", categories, "sort_order ASC, id ASC"),
        "payment_modes": [r["name"] for r in rows("name", f"{prefix}payment_modes", "id ASC")],
        "kitchen_items": rows("id, name, category, unit", f"{prefix}kitchen_items", "id ASC"),
        "daily_items": rows("id, name, category", f"{prefix}daily_items", "id ASC"),
        "expense_log": rows("id, date, category, description, payment_mode, amount", "expense_log", "date ASC, id ASC"),
        "daily_kharcha": rows("id, date, item_name, category, description, payment_mode, amount", "daily_kharcha", "date ASC, id ASC"),
        "grocery_list": rows("id, date, item_name, quantity, unit, total_price, category, notes", "grocery_list", "date ASC, id ASC"),
        "len_den": rows("id, date, person_name, type, amount, payment_mode, expected_return_date, notes", "len_den", "date ASC, id ASC"),
    }


def get_full_state(uid: int) -> dict:
    with get_conn() as conn:
        state = _read_tables(conn, uid)
        backups = _list_backups(conn, uid)

    for key in ("expense_log", "daily_kharcha", "grocery_list"):
        for r in state[key]:
            r["month"] = month_label(r["date"])
    for r in state["grocery_list"]:
        q = float(r["quantity"] or 0)
        p = float(r["total_price"] or 0)
        r["rate_per_unit"] = round(p / q, 2) if q > 0 else 0.0

    state.update({
        "db_status": {
            "ok": True, "message": "OK",
            "db_path": "PostgreSQL cloud database (Neon)" if USE_PG else DB_PATH,
            "safe_backup_dir": "Database ke andar (app_backups table)",
        },
        "lenden_types": ["Diya (Given)", "Wapas Mila (Received Back)", "Liya (Borrowed)", "Wapas Diya (Paid Back)"],
        "grocery_categories": [
            "Atta, Rice & Dal", "Oil & Ghee", "Dairy & Milk", "Masala & Spices",
            "Tea, Sugar & Breakfast", "Vegetables & Fruits", "Dry Fruits & Snacks",
            "Cleaning & Toiletries", "Other",
        ],
        "grocery_units": ["kg", "Liter", "gram", "ml", "Packet", "Piece", "Dozen", "Bottle"],
        "backups": backups,
    })
    return state


# ---------------------------------------------------------------------------
# Backups (stored in app_backups table)
# ---------------------------------------------------------------------------
def _backup_payload(tables: dict, mode: str) -> dict:
    exp_sum = sum(float(r["amount"] or 0) for r in tables["expense_log"])
    dk_sum = sum(float(r["amount"] or 0) for r in tables["daily_kharcha"])
    gr_sum = sum(float(r["total_price"] or 0) for r in tables["grocery_list"])
    payload = {"backup_meta": {
        "created_at": now().strftime("%Y-%m-%d %H:%M:%S"),
        "mode": mode,
        "total_expense_records": len(tables["expense_log"]),
        "total_daily_records": len(tables["daily_kharcha"]),
        "total_grocery_records": len(tables["grocery_list"]),
        "total_lenden_records": len(tables["len_den"]),
        "grand_total_spend": round(exp_sum + dk_sum + gr_sum, 2),
    }}
    payload.update(tables)
    return payload


def create_backup(uid: int, mode: str = "auto") -> dict:
    prefix = {"manual": "manual_backup", "startup": "startup_backup", "pre_restore": "pre_restore_backup"}.get(mode, "auto_backup")
    with get_conn() as conn:
        payload = _backup_payload(_read_tables(conn, uid), mode)
        ts = now().strftime("%Y-%m-%d_%H-%M-%S-%f")[:-3]
        fname = f"{prefix}_{ts}_u{uid}.json"
        text = json.dumps(payload, ensure_ascii=False)
        conn.execute("INSERT INTO app_backups (user_id, filename, mode, created_at, payload) VALUES (?, ?, ?, ?, ?)",
                     (uid, fname, mode, payload["backup_meta"]["created_at"], text))
        # prune old automatic backups
        conn.execute(
            "DELETE FROM app_backups WHERE user_id = ? AND mode IN ('auto', 'startup', 'pre_restore') AND id NOT IN "
            "(SELECT id FROM (SELECT id FROM app_backups WHERE user_id = ? AND mode IN ('auto', 'startup', 'pre_restore') ORDER BY id DESC LIMIT ?) keep)",
            (uid, uid, MAX_AUTO_BACKUPS))
    return {"filename": fname, "meta": payload["backup_meta"], "json": text}


def _list_backups(conn, uid: int) -> list:
    out = []
    for r in _rows(conn, "SELECT filename, mode, created_at, payload FROM app_backups WHERE user_id = ? ORDER BY id DESC LIMIT 40", (uid,)):
        try:
            meta = json.loads(r["payload"]).get("backup_meta", {})
        except Exception:
            meta = {}
        out.append({
            "filename": r["filename"],
            "size_kb": round(len(r["payload"].encode("utf-8")) / 1024, 1),
            "created_at": r["created_at"],
            "mode": r["mode"],
            "total_expense_records": meta.get("total_expense_records", 0),
            "total_daily_records": meta.get("total_daily_records", 0),
            "total_grocery_records": meta.get("total_grocery_records", 0),
            "total_lenden_records": meta.get("total_lenden_records", 0),
            "grand_total_spend": meta.get("grand_total_spend", 0),
        })
    return out


def restore_from_json_dict(uid: int, data: dict) -> dict:
    if not isinstance(data, dict) or ("expense_log" not in data and "grocery_list" not in data and "len_den" not in data):
        raise ValueError("Invalid backup JSON format: missing expense/grocery/lenden tables.")
    try:
        create_backup(uid, "pre_restore")
    except Exception:
        pass
    with get_conn() as conn:
        for tbl in [*LOG_TABLES, *LIST_TABLES]:
            conn.execute(f"DELETE FROM {tbl} WHERE user_id = ?", (uid,))
        _populate_from_dict(conn, uid, data)
    return {"status": "restored", "records": {
        "expense_log": len(data.get("expense_log", [])),
        "daily_kharcha": len(data.get("daily_kharcha", [])),
        "grocery_list": len(data.get("grocery_list", [])),
        "len_den": len(data.get("len_den", [])),
    }}


def restore_from_backup_file(uid: int, filename: str) -> dict:
    with get_conn() as conn:
        row = conn.execute("SELECT payload FROM app_backups WHERE user_id = ? AND filename = ?", (uid, os.path.basename(filename),)).fetchone()
    if row is None:
        raise FileNotFoundError(f"Backup not found: {filename}")
    payload = row["payload"] if isinstance(row, dict) else row[0]
    res = restore_from_json_dict(uid, json.loads(payload))
    res["file"] = filename
    return res


def sqlite_bytes_to_dict(raw: bytes) -> dict:
    """Read an uploaded SQLite .db (from the old local software) into a backup dict."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        tmp.write(raw)
        path = tmp.name
    try:
        src = sqlite3.connect(path)
        src.row_factory = sqlite3.Row
        ok = src.execute("PRAGMA integrity_check;").fetchone()[0]
        if str(ok).lower() != "ok":
            raise ValueError(f"Uploaded .db file is corrupted: {ok}")
        has_users = src.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'").fetchone()
        tables = _read_tables(_SqliteOnly(src), OWNER_ID if has_users else None)
        src.close()
        return tables
    finally:
        try:
            os.remove(path)
        except Exception:
            pass


class _SqliteOnly:
    def __init__(self, raw):
        self.raw = raw

    def execute(self, sql, params=()):
        return self.raw.execute(sql, params)
