"""User accounts: passwords, login sessions, profiles and the admin's view of everyone.

The first account (db_engine.OWNER_ID) is the admin. Until it sets its own password in the
app, it logs in with the APP_PASSWORD environment variable.
"""
from __future__ import annotations
import base64
import hashlib
import hmac
import re
import secrets
import time

import db_engine
from db_engine import OWNER_ID, get_conn

SESSION_DAYS = 180
MIN_PASSWORD = 6
MAX_PENDING = 30          # open signup requests, so strangers cannot fill the database
MAX_FAILED_LOGINS = 10
LOCK_SECONDS = 300
THEMES = ("hara", "neela", "jamuni", "raat")
USERNAME_RE = re.compile(r"[a-z0-9][a-z0-9._-]{2,29}")

_USER_COLS = "id, username, name, role, status, theme"


class AccountError(ValueError):
    """A problem the person can fix; the message is shown to them."""


# ---- passwords ----
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(dk).decode()


def _hash_matches(password: str, stored: str) -> bool:
    _, salt, dk = stored.split("$")
    got = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=2**14, r=8, p=1)
    return hmac.compare_digest(got, base64.b64decode(dk))


_DUMMY_HASH = hash_password("x")


def _password_ok(user: dict, password: str, app_password: str) -> bool:
    if user["password_hash"]:
        return _hash_matches(password, user["password_hash"])
    return user["id"] == OWNER_ID and bool(app_password) and hmac.compare_digest(password.encode(), app_password.encode())


def _check_new_password(password) -> str:
    password = str(password or "")
    if len(password) < MIN_PASSWORD:
        raise AccountError(f"Password kam se kam {MIN_PASSWORD} akshar ka rakhein.")
    if len(password) > 200:
        raise AccountError("Password bahut lamba hai.")
    return password


def _clean_username(username) -> str:
    username = str(username or "").strip().lower()
    if not USERNAME_RE.fullmatch(username):
        raise AccountError("Username 3 se 30 akshar ka ho: chhote a-z, 0-9, dot, dash ya underscore.")
    return username


def _clean_name(name) -> str:
    name = " ".join(str(name or "").split())
    if not 1 <= len(name) <= 40:
        raise AccountError("Naam likhein (40 akshar tak).")
    return name


def _get(conn, uid: int) -> dict | None:
    row = conn.execute(f"SELECT {_USER_COLS}, password_hash FROM users WHERE id = ?", (uid,)).fetchone()
    return dict(row) if row else None


def owner() -> dict:
    with get_conn() as conn:
        return _get(conn, OWNER_ID)


# ---- login sessions (the cookie holds a random token; the database only its hash) ----
def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def login(username: str, password: str, app_password: str) -> str:
    """Return a new session token, or raise AccountError."""
    wrong = AccountError("Username ya password galat hai.")
    username = username.strip().lower()
    if not USERNAME_RE.fullmatch(username):
        raise wrong
    with get_conn() as conn:
        row = conn.execute(f"SELECT {_USER_COLS}, password_hash, failed_logins, locked_until FROM users WHERE username = ?", (username,)).fetchone()
        user = dict(row) if row else None
        if user and user["locked_until"] > time.time():
            raise AccountError("Bahut baar galat password dala gaya. 5 minute baad dobara try karein.")
        if not user:
            _hash_matches(password, _DUMMY_HASH)  # same time as a real check
            raise wrong
        ok = _password_ok(user, password, app_password)
        if ok and user["status"] == "active":
            token = secrets.token_urlsafe(32)
            conn.execute("UPDATE users SET failed_logins = 0, locked_until = 0 WHERE id = ?", (user["id"],))
            conn.execute("DELETE FROM user_sessions WHERE expires_at < ?", (int(time.time()),))
            conn.execute("INSERT INTO user_sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
                         (_token_hash(token), user["id"], int(time.time()) + SESSION_DAYS * 86400))
            return token
        if not ok:
            # Counted in SQL so parallel guesses are all counted; the lock starts on every 10th miss.
            conn.execute("UPDATE users SET failed_logins = failed_logins + 1, "
                         "locked_until = CASE WHEN (failed_logins + 1) % ? = 0 THEN ? ELSE locked_until END WHERE id = ?",
                         (MAX_FAILED_LOGINS, int(time.time()) + LOCK_SECONDS, user["id"]))
    if not ok:
        raise wrong
    if user["status"] == "pending":
        raise AccountError("Aapka account abhi admin ne approve nahi kiya hai.")
    raise AccountError("Yeh account band hai. Admin se baat karein.")


def user_for_token(token: str) -> dict | None:
    if not token:
        return None
    with get_conn() as conn:
        row = conn.execute(
            "SELECT u.id, u.username, u.name, u.role, u.status, u.theme FROM user_sessions s JOIN users u ON u.id = s.user_id "
            "WHERE s.token_hash = ? AND s.expires_at > ? AND u.status = 'active'",
            (_token_hash(token), int(time.time()))).fetchone()
    return dict(row) if row else None


def logout(token: str):
    if token:
        with get_conn() as conn:
            conn.execute("DELETE FROM user_sessions WHERE token_hash = ?", (_token_hash(token),))


# ---- creating accounts ----
def create_user(name, username, password, status: str) -> int:
    name, username, password = _clean_name(name), _clean_username(username), _check_new_password(password)
    hashed = hash_password(password)
    with get_conn() as conn:
        if status == "pending":
            waiting = db_engine._first(conn.execute("SELECT COUNT(*) FROM users WHERE status = 'pending'").fetchone())
            if waiting >= MAX_PENDING:
                raise AccountError("Abhi bahut saari requests baaki hain. Admin se baat karein.")
        row = conn.execute("INSERT INTO users (username, name, password_hash, status, created_at) VALUES (?, ?, ?, ?, ?) "
                           "ON CONFLICT (username) DO NOTHING RETURNING id",
                           (username, name, hashed, status, db_engine.now().strftime("%Y-%m-%d %H:%M:%S"))).fetchone()
        if row is None:
            raise AccountError("Yeh username pehle se kisi ka hai. Doosra chunein.")
        uid = db_engine._first(row)
        if status == "active":
            db_engine.seed_lists(conn, uid)
    return uid


# ---- own profile ----
def update_profile(uid: int, name, theme):
    if theme not in THEMES:
        raise AccountError("Yeh theme nahi hai.")
    with get_conn() as conn:
        conn.execute("UPDATE users SET name = ?, theme = ? WHERE id = ?", (_clean_name(name), theme, uid))


def change_password(uid: int, current: str, new: str, app_password: str, keep_token: str):
    new = _check_new_password(new)
    with get_conn() as conn:
        if not _password_ok(_get(conn, uid), str(current or ""), app_password):
            raise AccountError("Abhi wala password galat hai.")
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(new), uid))
        conn.execute("DELETE FROM user_sessions WHERE user_id = ? AND token_hash <> ?", (uid, _token_hash(keep_token)))


# ---- admin ----
def admin_action(uid: int, action: str, password=None):
    if uid == OWNER_ID:
        raise AccountError("Admin ka account yahan se nahi badla ja sakta.")
    with get_conn() as conn:
        user = _get(conn, uid)
        if not user:
            raise AccountError("Yeh user nahi mila.")
        pending = user["status"] == "pending"
        if action == "approve" and pending:
            conn.execute("UPDATE users SET status = 'active' WHERE id = ?", (uid,))
            db_engine.seed_lists(conn, uid)
        elif action == "reject" and pending:  # a pending account has no data yet
            conn.execute("DELETE FROM users WHERE id = ? AND status = 'pending'", (uid,))
        elif action == "block" and not pending:
            conn.execute("UPDATE users SET status = 'blocked' WHERE id = ?", (uid,))
            conn.execute("DELETE FROM user_sessions WHERE user_id = ?", (uid,))
        elif action == "unblock" and user["status"] == "blocked":
            conn.execute("UPDATE users SET status = 'active' WHERE id = ?", (uid,))
        elif action == "reset_password" and not pending:
            conn.execute("UPDATE users SET password_hash = ?, failed_logins = 0, locked_until = 0 WHERE id = ?",
                         (hash_password(_check_new_password(password)), uid))
            conn.execute("DELETE FROM user_sessions WHERE user_id = ?", (uid,))
        else:
            raise AccountError("Yeh kaam is account par nahi ho sakta.")


def get_user(uid: int) -> dict | None:
    with get_conn() as conn:
        user = _get(conn, uid)
    if user:
        user.pop("password_hash")
    return user


def overview() -> list[dict]:
    """Every account with its spend per month, number of entries and latest entry date."""
    with get_conn() as conn:
        users = [dict(r) for r in conn.execute(f"SELECT {_USER_COLS}, created_at FROM users ORDER BY id").fetchall()]
        by_id = {u["id"]: u for u in users}
        for u in users:
            u.update(spend={}, total=0.0, entries=0, last_entry="")
        for table, amount in (("expense_log", "amount"), ("daily_kharcha", "amount"), ("grocery_list", "total_price"), ("len_den", "0")):
            rows = conn.execute(f"SELECT user_id, substr(date, 1, 7) AS ym, COUNT(*) AS cnt, COALESCE(SUM({amount}), 0) AS amt, MAX(date) AS last "
                                f"FROM {table} GROUP BY user_id, substr(date, 1, 7)").fetchall()
            for r in map(dict, rows):
                u = by_id.get(r["user_id"])
                if not u:
                    continue
                month = db_engine.month_label(r["ym"] + "-01")
                u["spend"][month] = u["spend"].get(month, 0) + float(r["amt"])
                u["total"] += float(r["amt"])
                u["entries"] += r["cnt"]
                u["last_entry"] = max(u["last_entry"], r["last"] or "")
    return users
