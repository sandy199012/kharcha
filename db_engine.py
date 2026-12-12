"""Kharcha database layer.

Works with two backends:
  * PostgreSQL (Supabase) when the DATABASE_URL environment variable is set  -> used on Render
  * SQLite file (data/kharcha_local.db) otherwise                             -> used for local runs

Backups are stored inside the database itself (table app_backups), so they survive
Render restarts/deploys (Render free plan has no persistent disk).
"""
from __future__ import annotations
import os
import re
import json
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
else:
    os.makedirs(DATA_DIR, exist_ok=True)


def now() -> datetime:
    return datetime.now(TZ).replace(tzinfo=None)


# ---------------------------------------------------------------------------
# Connection wrapper: same API (conn.execute(sql, params).fetchone()/fetchall())
# for SQLite and PostgreSQL. SQL is written in SQLite dialect with "?" params
# and translated for PostgreSQL.
# ---------------------------------------------------------------------------
_CONFLICT_KEYS = {
    "app_settings": "key",
    "expense_categories": "name",
    "payment_modes": "name",
    "kitchen_items": "name",
    "daily_items": "name",
}


def _to_pg(sql: str) -> str:
    s = sql
    m = re.match(r"\s*INSERT\s+OR\s+(IGNORE|REPLACE)\s+INTO\s+(\w+)\s*\(([^)]*)\)", s, re.I)
    if m:
        mode, table, cols = m.group(1).upper(), m.group(2), [c.strip() for c in m.group(3).split(",")]
        key = _CONFLICT_KEYS[table]
        s = re.sub(r"INSERT\s+OR\s+(IGNORE|REPLACE)\s+INTO", "INSERT INTO", s, count=1, flags=re.I)
        if mode == "IGNORE":
            s += f" ON CONFLICT ({key}) DO NOTHING"
        else:
            upd = ", ".join(f"{c}=EXCLUDED.{c}" for c in cols if c != key) or f"{key}=EXCLUDED.{key}"
            s += f" ON CONFLICT ({key}) DO UPDATE SET {upd}"
    return s.replace("?", "%s")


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
TABLES = ["app_settings", "expense_categories", "payment_modes", "kitchen_items", "daily_items",
          "expense_log", "daily_kharcha", "grocery_list", "len_den", "app_backups"]


def _schema_sql() -> list[str]:
    pk = "BIGSERIAL PRIMARY KEY" if USE_PG else "INTEGER PRIMARY KEY AUTOINCREMENT"
    real = "DOUBLE PRECISION" if USE_PG else "REAL"
    return [
        "CREATE TABLE IF NOT EXISTS app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
        f"CREATE TABLE IF NOT EXISTS expense_categories (id {pk}, name TEXT UNIQUE NOT NULL, budget_limit {real} DEFAULT 0, sort_order INTEGER DEFAULT 0)",
        f"CREATE TABLE IF NOT EXISTS payment_modes (id {pk}, name TEXT UNIQUE NOT NULL)",
        f"CREATE TABLE IF NOT EXISTS kitchen_items (id {pk}, name TEXT UNIQUE NOT NULL, category TEXT NOT NULL, unit TEXT NOT NULL)",
        f"CREATE TABLE IF NOT EXISTS daily_items (id {pk}, name TEXT UNIQUE NOT NULL, category TEXT NOT NULL)",
        f"CREATE TABLE IF NOT EXISTS expense_log (id {pk}, date TEXT NOT NULL, category TEXT NOT NULL, description TEXT DEFAULT '', payment_mode TEXT DEFAULT 'UPI', amount {real})",
        f"CREATE TABLE IF NOT EXISTS daily_kharcha (id {pk}, date TEXT NOT NULL, item_name TEXT NOT NULL, category TEXT NOT NULL, description TEXT DEFAULT '', payment_mode TEXT DEFAULT 'UPI', amount {real} NOT NULL)",
        f"CREATE TABLE IF NOT EXISTS grocery_list (id {pk}, date TEXT NOT NULL, item_name TEXT NOT NULL, quantity {real} NOT NULL, unit TEXT DEFAULT '', total_price {real} NOT NULL, category TEXT DEFAULT 'Other', notes TEXT DEFAULT '')",
        f"CREATE TABLE IF NOT EXISTS len_den (id {pk}, date TEXT NOT NULL, person_name TEXT NOT NULL, type TEXT NOT NULL, amount {real} NOT NULL, payment_mode TEXT DEFAULT 'UPI', expected_return_date TEXT DEFAULT '', notes TEXT DEFAULT '')",
        f"CREATE TABLE IF NOT EXISTS app_backups (id {pk}, filename TEXT UNIQUE NOT NULL, mode TEXT NOT NULL, created_at TEXT NOT NULL, payload TEXT NOT NULL)",
    ]


def init_db():
    with get_conn() as conn:
        for stmt in _schema_sql():
            conn.execute(stmt)
        if USE_PG:
            # Supabase exposes the public schema over its REST API; keep these tables private.
            for t in TABLES:
                conn.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
        cat_count = _first(conn.execute("SELECT COUNT(*) FROM expense_categories").fetchone())
        if cat_count == 0 and os.path.exists(SEED_FILE):
            with open(SEED_FILE, "r", encoding="utf-8") as f:
                _populate_from_dict(conn, json.load(f))


def check_db_integrity() -> tuple[bool, str]:
    try:
        with get_conn() as conn:
            if USE_PG:
                rows = conn.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = current_schema()").fetchall()
                tables = {r["table_name"] for r in rows}
                res = "ok"
            else:
                res = _first(conn.execute("PRAGMA integrity_check;").fetchone())
                tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        required = {"app_settings", "expense_categories", "expense_log", "daily_kharcha", "grocery_list", "len_den"}
        if str(res).lower() == "ok" and required.issubset(tables):
            return True, "OK"
        return False, f"Integrity check failed: {res}"
    except Exception as e:
        return False, str(e)


def _populate_from_dict(conn, data: dict):
    settings = data.get("settings", {})
    conn.execute("INSERT OR REPLACE INTO app_settings (key, value) VALUES (?, ?)", ("monthly_salary", str(settings.get("monthly_salary", 40000))))
    conn.execute("INSERT OR REPLACE INTO app_settings (key, value) VALUES (?, ?)", ("monthly_budget_limit", str(settings.get("monthly_budget_limit", 25000))))

    for idx, c in enumerate(data.get("expense_categories", [])):
        if isinstance(c, dict):
            conn.execute("INSERT OR IGNORE INTO expense_categories (name, budget_limit, sort_order) VALUES (?, ?, ?)", (c["name"], float(c.get("budget_limit") or 0), idx))
        else:
            conn.execute("INSERT OR IGNORE INTO expense_categories (name, budget_limit, sort_order) VALUES (?, ?, ?)", (str(c), 0.0, idx))

    for pm in data.get("payment_modes", ["UPI", "Cash", "Credit Card", "Debit Card", "Bank Transfer", "Wallet"]):
        conn.execute("INSERT OR IGNORE INTO payment_modes (name) VALUES (?)", (pm,))

    kit_map = {}
    for it in data.get("kitchen_items", []):
        kit_map[it["name"]] = (it.get("category", "Other"), it.get("unit", "Piece"))
        conn.execute("INSERT OR IGNORE INTO kitchen_items (name, category, unit) VALUES (?, ?, ?)", (it["name"], it.get("category", "Other"), it.get("unit", "Piece")))

    for it in data.get("daily_items", []):
        conn.execute("INSERT OR IGNORE INTO daily_items (name, category) VALUES (?, ?)", (it["name"], it.get("category", "Other Expenses")))

    for row in data.get("expense_log", []):
        amt = row.get("amount")
        amt_val = float(amt) if amt is not None and str(amt).strip() != "" else None
        conn.execute(
            "INSERT INTO expense_log (date, category, description, payment_mode, amount) VALUES (?, ?, ?, ?, ?)",
            (row.get("date", ""), row.get("category", ""), row.get("description", ""), row.get("payment_mode", "UPI"), amt_val))

    for row in data.get("daily_kharcha", []):
        conn.execute(
            "INSERT INTO daily_kharcha (date, item_name, category, description, payment_mode, amount) VALUES (?, ?, ?, ?, ?, ?)",
            (row.get("date", ""), row.get("item_name", ""), row.get("category", "Other Expenses"), row.get("description", ""), row.get("payment_mode", "UPI"), float(row.get("amount") or 0)))

    for row in data.get("grocery_list", []):
        cat, unit = kit_map.get(row.get("item_name", ""), (row.get("category", "Other"), row.get("unit", "Piece")))
        if row.get("category"):
            cat = row["category"]
        if row.get("unit"):
            unit = row["unit"]
        conn.execute(
            "INSERT INTO grocery_list (date, item_name, quantity, unit, total_price, category, notes) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (row.get("date", ""), row.get("item_name", ""), float(row.get("quantity") or 0), unit, float(row.get("total_price") or 0), cat, row.get("notes", "")))

    for row in data.get("len_den", []):
        conn.execute(
            "INSERT INTO len_den (date, person_name, type, amount, payment_mode, expected_return_date, notes) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (row.get("date", ""), row.get("person_name", ""), row.get("type", "Diya (Given)"), float(row.get("amount") or 0), row.get("payment_mode", "UPI"), row.get("expected_return_date", ""), row.get("notes", "")))


def month_label(date_str: str) -> str:
    if not date_str:
        return ""
    try:
        return datetime.strptime(str(date_str)[:10], "%Y-%m-%d").strftime("%b-%Y")
    except Exception:
        return ""


def _rows(conn, sql):
    return [dict(r) for r in conn.execute(sql).fetchall()]


def _read_tables(conn) -> dict:
    settings = {r["key"]: r["value"] for r in _rows(conn, "SELECT key, value FROM app_settings")}
    return {
        "settings": {
            "monthly_salary": float(settings.get("monthly_salary", 40000)),
            "monthly_budget_limit": float(settings.get("monthly_budget_limit", 25000)),
        },
        "expense_categories": _rows(conn, "SELECT id, name, budget_limit, sort_order FROM expense_categories ORDER BY sort_order ASC, id ASC"),
        "payment_modes": [r["name"] for r in _rows(conn, "SELECT name FROM payment_modes ORDER BY id ASC")],
        "kitchen_items": _rows(conn, "SELECT id, name, category, unit FROM kitchen_items ORDER BY id ASC"),
        "daily_items": _rows(conn, "SELECT id, name, category FROM daily_items ORDER BY id ASC"),
        "expense_log": _rows(conn, "SELECT id, date, category, description, payment_mode, amount FROM expense_log ORDER BY date ASC, id ASC"),
        "daily_kharcha": _rows(conn, "SELECT id, date, item_name, category, description, payment_mode, amount FROM daily_kharcha ORDER BY date ASC, id ASC"),
        "grocery_list": _rows(conn, "SELECT id, date, item_name, quantity, unit, total_price, category, notes FROM grocery_list ORDER BY date ASC, id ASC"),
        "len_den": _rows(conn, "SELECT id, date, person_name, type, amount, payment_mode, expected_return_date, notes FROM len_den ORDER BY date ASC, id ASC"),
    }


def get_full_state() -> dict:
    with get_conn() as conn:
        state = _read_tables(conn)
        backups = _list_backups(conn)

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


def create_backup(mode: str = "auto") -> dict:
    prefix = {"manual": "manual_backup", "startup": "startup_backup", "pre_restore": "pre_restore_backup"}.get(mode, "auto_backup")
    with get_conn() as conn:
        payload = _backup_payload(_read_tables(conn), mode)
        ts = now().strftime("%Y-%m-%d_%H-%M-%S-%f")[:-3]
        fname = f"{prefix}_{ts}.json"
        text = json.dumps(payload, ensure_ascii=False)
        conn.execute("INSERT INTO app_backups (filename, mode, created_at, payload) VALUES (?, ?, ?, ?)",
                     (fname, mode, payload["backup_meta"]["created_at"], text))
        # prune old automatic backups
        conn.execute(
            "DELETE FROM app_backups WHERE mode IN ('auto', 'startup', 'pre_restore') AND id NOT IN "
            "(SELECT id FROM (SELECT id FROM app_backups WHERE mode IN ('auto', 'startup', 'pre_restore') ORDER BY id DESC LIMIT ?) keep)",
            (MAX_AUTO_BACKUPS,))
    return {"filename": fname, "meta": payload["backup_meta"], "json": text}


def _list_backups(conn) -> list:
    out = []
    for r in _rows(conn, "SELECT filename, mode, created_at, payload FROM app_backups ORDER BY id DESC LIMIT 40"):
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


def list_backups() -> list:
    with get_conn() as conn:
        return _list_backups(conn)


def restore_from_json_dict(data: dict) -> dict:
    if not isinstance(data, dict) or ("expense_log" not in data and "grocery_list" not in data and "len_den" not in data):
        raise ValueError("Invalid backup JSON format: missing expense/grocery/lenden tables.")
    try:
        create_backup(mode="pre_restore")
    except Exception:
        pass
    with get_conn() as conn:
        for tbl in ["expense_log", "daily_kharcha", "grocery_list", "len_den", "expense_categories", "payment_modes", "kitchen_items", "daily_items"]:
            conn.execute(f"DELETE FROM {tbl}")
        _populate_from_dict(conn, data)
    return {"status": "restored", "records": {
        "expense_log": len(data.get("expense_log", [])),
        "daily_kharcha": len(data.get("daily_kharcha", [])),
        "grocery_list": len(data.get("grocery_list", [])),
        "len_den": len(data.get("len_den", [])),
    }}


def restore_from_backup_file(filename: str) -> dict:
    with get_conn() as conn:
        row = conn.execute("SELECT payload FROM app_backups WHERE filename = ?", (os.path.basename(filename),)).fetchone()
    if row is None:
        raise FileNotFoundError(f"Backup not found: {filename}")
    payload = row["payload"] if isinstance(row, dict) else row[0]
    res = restore_from_json_dict(json.loads(payload))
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
        tables = _read_tables(_SqliteOnly(src))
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
