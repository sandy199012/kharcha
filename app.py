from __future__ import annotations
import os
import sys
import html
import json
import time
import socket
import base64
import threading
import webbrowser
import mimetypes
from datetime import datetime
from urllib.parse import parse_qsl
from urllib.parse import urlparse, parse_qs
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

import accounts
import db_engine
import excel_exporter

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
IS_CLOUD = bool(os.environ.get("PORT")) or db_engine.USE_PG

# ---- Login (enabled when APP_PASSWORD is set; without it the app is single-user on this PC) ----
APP_PASSWORD = os.environ.get("APP_PASSWORD", "")
COOKIE_NAME = "batua_session"

AUTH_HTML = """<!DOCTYPE html><html lang="en-IN"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#0B6B53"><link rel="manifest" href="/manifest.webmanifest">
<link rel="icon" href="/static/icons/icon-192.png?v=2">
<link rel="apple-touch-icon" href="/static/icons/apple-touch-icon.png?v=2">
<title>Batua: __TITLE__</title>
<style>@font-face{font-family:"Anek Latin";src:url("/static/fonts/anek-latin.woff2") format("woff2");font-weight:100 800;font-display:swap}
*{box-sizing:border-box}body{margin:0;min-height:100dvh;display:flex;align-items:center;justify-content:center;padding:20px;background:#EDF4F0;font:400 17px/1.45 "Anek Latin","Segoe UI",system-ui,-apple-system,Roboto,sans-serif;color:#14231E}
main{position:relative;width:min(420px,100%);background:#0B6B53;color:#fff;border-radius:30px;padding:36px 32px 32px}
main::before{content:"";position:absolute;inset:9px;border:2px dashed rgba(255,201,92,.55);border-radius:22px;pointer-events:none}
form{position:relative}img{display:block;width:76px;height:76px;margin:0 0 10px -8px}
h1{font-size:42px;font-weight:750;line-height:1.05;margin:0 0 4px}p{margin:0 0 20px;color:#D6EBE3}
label{display:block;font-weight:600;margin-bottom:5px}
input,button{width:100%;min-height:52px;font:inherit;border:0;border-radius:13px}
input{padding:0 16px;background:#fff;color:#14231E;margin-bottom:14px}
button{font-weight:700;background:#FFC03D;color:#2B1B00;cursor:pointer;margin-top:4px}
a{color:#fff;font-weight:650}
input:focus-visible,button:focus-visible,a:focus-visible{outline:3px solid #fff;outline-offset:2px}
.alt{margin:18px 0 0;text-align:center}.note{font-size:15px;margin:0 0 14px}
.err,.ok{font-weight:600;border-radius:11px;padding:10px 14px;margin-bottom:14px}
.err{background:#FCE5E2;color:#8F1B14}.ok{background:#DDF3E6;color:#0A4D3D}</style></head>
<body><main><form method="post" action="__ACTION__"><img src="/static/batua.svg" alt="">__BODY__</form></main></body></html>"""

LOGIN_BODY = """<h1>Batua</h1><p>Apna kharcha, apna hisaab</p>__MSG__
<label for="un">Username</label>
<input id="un" name="username" value="__USERNAME__" autofocus required autocomplete="username" autocapitalize="none" spellcheck="false">
<label for="pw">Password</label>
<input type="password" id="pw" name="password" required autocomplete="current-password">
<button type="submit">Login</button>
<p class="alt">Naye hain? <a href="/signup">Apna batua banayein</a></p>"""

SIGNUP_BODY = """<h1>Naya batua</h1><p>Admin ke approve karte hi aap login kar payenge.</p>__MSG__
<label for="nm">Aapka naam</label>
<input id="nm" name="name" value="__NAME__" maxlength="40" autofocus required autocomplete="name">
<label for="un">Username</label>
<input id="un" name="username" value="__USERNAME__" maxlength="30" required autocomplete="username" autocapitalize="none" spellcheck="false" placeholder="jaise: rahul123">
<label for="pw">Password</label>
<input type="password" id="pw" name="password" minlength="6" required autocomplete="new-password" placeholder="Kam se kam 6 akshar">
<p class="note">Aapka data doosre users ko nahi dikhega. Sirf admin use dekh sakta hai.</p>
<button type="submit">Request bhejein</button>
<p class="alt"><a href="/login">Login par wapas</a></p>"""


def find_free_port(preferred=5050):
    for port in range(preferred, preferred + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return 0


def parse_xlsx_upload(raw_bytes: bytes) -> dict:
    """Import user data directly from an uploaded Personal_Expense_Udhar_Dashboard .xlsx file."""
    import io
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True)
    wb_f = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=False)

    def fmt_dt(v):
        if isinstance(v, (datetime,)):
            return v.strftime("%Y-%m-%d")
        if hasattr(v, "strftime"):
            return v.strftime("%Y-%m-%d")
        return "" if v is None else str(v).strip()[:10]

    data = {
        "settings": {},
        "expense_categories": [],
        "payment_modes": ["UPI", "Cash", "Credit Card", "Debit Card", "Bank Transfer", "Wallet"],
        "kitchen_items": [],
        "daily_items": [],
        "expense_log": [],
        "daily_kharcha": [],
        "grocery_list": [],
        "len_den": [],
    }

    if "Lists" in wb.sheetnames:
        ws_l = wb["Lists"]
        for r in range(2, ws_l.max_row + 1):
            c_name = ws_l.cell(r, 1).value
            if c_name:
                data["expense_categories"].append({"name": str(c_name).strip(), "budget_limit": 0})
            pm = ws_l.cell(r, 2).value
            if pm and str(pm).strip() not in data["payment_modes"]:
                data["payment_modes"].append(str(pm).strip())
            ki = ws_l.cell(r, 8).value
            if ki:
                data["kitchen_items"].append({
                    "name": str(ki).strip(),
                    "category": str(ws_l.cell(r, 9).value or "Other").strip(),
                    "unit": str(ws_l.cell(r, 10).value or "Piece").strip(),
                })
            di = ws_l.cell(r, 12).value
            if di:
                data["daily_items"].append({
                    "name": str(di).strip(),
                    "category": str(ws_l.cell(r, 13).value or "Other Expenses").strip(),
                })

    if "Monthly Budget" in wb.sheetnames:
        ws_b = wb["Monthly Budget"]
        sal = ws_b["A5"].value
        lim = ws_b["C5"].value
        if isinstance(sal, (int, float)):
            data["settings"]["monthly_salary"] = float(sal)
        if isinstance(lim, (int, float)):
            data["settings"]["monthly_budget_limit"] = float(lim)
        cat_map = {c["name"]: c for c in data["expense_categories"]}
        for r in range(9, 40):
            cname = ws_b.cell(r, 1).value
            clim = ws_b.cell(r, 2).value
            if cname and str(cname).strip() in cat_map and isinstance(clim, (int, float)):
                cat_map[str(cname).strip()]["budget_limit"] = float(clim)

    if "Expense Log" in wb.sheetnames:
        ws_e = wb["Expense Log"]
        for r in range(2, ws_e.max_row + 1):
            dt = ws_e.cell(r, 1).value
            cat = ws_e.cell(r, 3).value
            desc = ws_e.cell(r, 4).value
            mode = ws_e.cell(r, 5).value
            amt = ws_e.cell(r, 6).value
            if any(x is not None for x in (dt, cat, desc, mode, amt)):
                data["expense_log"].append({
                    "date": fmt_dt(dt),
                    "category": str(cat or "Other Expenses").strip(),
                    "description": str(desc or "").strip(),
                    "payment_mode": str(mode or "UPI").strip(),
                    "amount": float(amt) if isinstance(amt, (int, float)) else None,
                })

    if "Daily Kharcha" in wb.sheetnames:
        ws_d = wb["Daily Kharcha"]
        for r in range(10, ws_d.max_row + 1):
            dt = ws_d.cell(r, 1).value
            it = ws_d.cell(r, 3).value
            cat = ws_d.cell(r, 4).value
            desc = ws_d.cell(r, 5).value
            mode = ws_d.cell(r, 6).value
            amt = ws_d.cell(r, 7).value
            if any(x is not None for x in (dt, it, desc, amt)) and isinstance(amt, (int, float)):
                data["daily_kharcha"].append({
                    "date": fmt_dt(dt),
                    "item_name": str(it or desc or "Daily Expense").strip(),
                    "category": str(cat or "Other Expenses").strip(),
                    "description": str(desc or "").strip(),
                    "payment_mode": str(mode or "UPI").strip(),
                    "amount": float(amt),
                })

    if "Grocery List" in wb.sheetnames:
        ws_g = wb["Grocery List"]
        for r in range(10, ws_g.max_row + 1):
            dt = ws_g.cell(r, 1).value
            it = ws_g.cell(r, 3).value
            qty = ws_g.cell(r, 4).value
            unit = ws_g.cell(r, 5).value
            price = ws_g.cell(r, 6).value
            cat = ws_g.cell(r, 8).value
            notes = ws_g.cell(r, 9).value
            if any(x is not None for x in (dt, it, qty, price)) and it:
                data["grocery_list"].append({
                    "date": fmt_dt(dt),
                    "item_name": str(it).strip(),
                    "quantity": float(qty) if isinstance(qty, (int, float)) else 0.0,
                    "unit": str(unit or "").strip(),
                    "total_price": float(price) if isinstance(price, (int, float)) else 0.0,
                    "category": str(cat or "Other").strip(),
                    "notes": str(notes or "").strip(),
                })

    if "Len-Den" in wb.sheetnames:
        ws_ld = wb["Len-Den"]
        for r in range(2, ws_ld.max_row + 1):
            dt = ws_ld.cell(r, 1).value
            person = ws_ld.cell(r, 2).value
            typ = ws_ld.cell(r, 3).value
            amt = ws_ld.cell(r, 4).value
            mode = ws_ld.cell(r, 5).value
            ret = ws_ld.cell(r, 6).value
            notes = ws_ld.cell(r, 7).value
            if person and isinstance(amt, (int, float)):
                data["len_den"].append({
                    "date": fmt_dt(dt),
                    "person_name": str(person).strip(),
                    "type": str(typ or "Diya (Given)").strip(),
                    "amount": float(amt),
                    "payment_mode": str(mode or "UPI").strip(),
                    "expected_return_date": fmt_dt(ret),
                    "notes": str(notes or "").strip(),
                })

    return data


def no_formulas(state: dict) -> dict:
    """Excel runs text that starts with "=" as a formula, so text typed by users gets a space in front."""
    def clean(v):
        if isinstance(v, str) and v.startswith("="):
            return " " + v
        if isinstance(v, dict):
            return {k: clean(x) for k, x in v.items()}
        return [clean(x) for x in v] if isinstance(v, list) else v
    return clean(state)


class KharchaHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # Keep console clean

    def _send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, data: bytes, content_type: str, filename: str = None):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _token(self) -> str:
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == COOKIE_NAME:
                return v
        return ""

    def _load_user(self) -> bool:
        """Set self.user to the logged-in account (None if nobody is logged in)."""
        self.user = accounts.user_for_token(self._token()) if APP_PASSWORD else accounts.owner()
        return self.user is not None

    def _prepare_db(self):
        """Hook for hosts that open the database on the first request (see api/index.py)."""

    def _db_ok(self, path: str) -> bool:
        try:
            self._prepare_db()
            return True
        except Exception as e:
            print(f"Database not reachable: {type(e).__name__}: {e}", flush=True)
            msg = "Database se connection nahi hua. Thodi der baad dobara try karein."
            if path.startswith("/api/"):
                self._send_json({"error": msg}, 503)
            else:
                self._send_html(f'<!DOCTYPE html><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><p style="font-family:sans-serif;padding:40px 20px;text-align:center">{msg}</p>', 503)
            return False

    def _guard(self, path: str) -> bool:
        """Return True if request may continue; otherwise sends 401/redirect."""
        if not self._db_ok(path):
            return False
        if self._load_user():
            return True
        if path.startswith("/api/"):
            self._send_json({"error": "Login required", "login": True}, 401)
        else:
            self._redirect("/login")
        return False

    def _redirect(self, to: str, cookie: str = None):
        self.send_response(302)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Location", to)
        self.end_headers()

    def _send_html(self, page: str, status=200):
        body = page.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_auth(self, page: str, error: str = "", ok: str = "", status=200, name="", username=""):
        title, tpl = ("Login", LOGIN_BODY) if page == "/login" else ("Naya account", SIGNUP_BODY)
        msg = f'<div class="err" role="alert">{html.escape(error)}</div>' if error else (f'<div class="ok" role="status">{html.escape(ok)}</div>' if ok else "")
        body = tpl.replace("__MSG__", msg).replace("__NAME__", html.escape(name)).replace("__USERNAME__", html.escape(username))
        self._send_html(AUTH_HTML.replace("__TITLE__", title).replace("__ACTION__", page).replace("__BODY__", body), status)

    def _handle_auth_post(self, path: str):
        length = int(self.headers.get("Content-Length", 0))
        if length > 10_000:
            self._send_json({"error": "Too large"}, 413)
            return
        if not self._db_ok(path):
            return
        form = dict(parse_qsl(self.rfile.read(length).decode("utf-8", "replace"))) if length > 0 else {}
        username, password = form.get("username", ""), form.get("password", "")
        try:
            if path == "/signup":
                accounts.create_user(form.get("name"), username, password, "pending")
                self._send_auth("/login", ok="Request bhej di. Admin approve kar de, phir yahan se login karein.", username=username.strip().lower())
                return
            token = accounts.login(username, password, APP_PASSWORD)
        except accounts.AccountError as e:
            time.sleep(1.0)
            self._send_auth(path, str(e), status=400 if path == "/signup" else 401, name=form.get("name", ""), username=username)
            return
        secure = "; Secure" if self.headers.get("X-Forwarded-Proto", "") == "https" else ""
        self._redirect("/", f"{COOKIE_NAME}={token}; Max-Age={accounts.SESSION_DAYS*86400}; Path=/; HttpOnly; SameSite=Lax{secure}")

    def _state(self, user: dict = None) -> dict:
        """App data for the logged-in person, or for `user` when the admin is looking at them."""
        state = db_engine.get_full_state((user or self.user)["id"])
        state["me"] = {k: self.user[k] for k in ("id", "username", "name", "role", "theme")}
        state["login_on"] = bool(APP_PASSWORD)
        state["viewing"] = {"id": user["id"], "name": user["name"]} if user else None
        return state

    def _is_admin(self) -> bool:
        return self.user["role"] == "admin"

    def _viewed_user(self, query: str):
        """The account named by ?user=ID (admin only), or None for one's own data."""
        wanted = parse_qs(query).get("user", [""])[0]
        if not wanted or wanted == str(self.user["id"]):
            return None
        if not self._is_admin():
            raise PermissionError("Sirf admin doosron ka data dekh sakta hai.")
        user = accounts.get_user(int(wanted)) if wanted.isdigit() else None
        if not user:
            raise ValueError("Yeh user nahi mila.")
        return user

    def _serve_static(self, path: str):
        rel = path.lstrip("/")
        if path == "/manifest.webmanifest":
            rel = "static/manifest.webmanifest"
        elif path == "/sw.js":
            rel = "static/sw.js"
        elif path == "/favicon.ico":
            rel = "static/icons/icon-192.png"
        full = os.path.realpath(os.path.join(BASE_DIR, rel))
        if not full.startswith(os.path.realpath(STATIC_DIR) + os.sep) or not os.path.isfile(full):
            self._send_json({"error": "Not found"}, 404)
            return
        ctype = "application/manifest+json" if full.endswith(".webmanifest") else (mimetypes.guess_type(full)[0] or "application/octet-stream")
        with open(full, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache" if path == "/sw.js" else "public, max-age=86400")
        if path == "/sw.js":
            self.send_header("Service-Worker-Allowed", "/")
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/healthz":
            self._send_json({"ok": True})
            return
        if path in ("/manifest.webmanifest", "/sw.js", "/favicon.ico") or path.startswith("/static/"):
            self._serve_static(path)
            return
        if path in ("/login", "/signup"):
            if not self._db_ok(path):
                return
            if self._load_user():
                self._redirect("/")
            else:
                self._send_auth(path)
            return
        if path == "/logout":
            if APP_PASSWORD and self._db_ok(path):
                accounts.logout(self._token())
            self._redirect("/login", f"{COOKIE_NAME}=; Max-Age=0; Path=/")
            return
        if not self._guard(path):
            return

        if path == "/" or path == "/index.html":
            idx_file = os.path.join(STATIC_DIR, "index.html")
            with open(idx_file, "rb") as f:
                self._send_bytes(f.read(), "text/html; charset=utf-8")
            return

        if path == "/api/state":
            try:
                self._send_json(self._state(self._viewed_user(parsed.query)))
            except PermissionError as e:
                self._send_json({"error": str(e)}, 403)
            except Exception as e:
                self._send_json({"error": str(e)}, 500)
            return

        if path == "/api/export/excel":
            try:
                user = self._viewed_user(parsed.query)
                state = db_engine.get_full_state((user or self.user)["id"])
                xlsx_bytes, fname, ctype = excel_exporter.generate_excel_bytes(no_formulas(state))
                if user:
                    fname = f"{user['username']}_{fname}"
                self._send_bytes(xlsx_bytes, ctype, fname)
            except PermissionError as e:
                self._send_json({"error": str(e)}, 403)
            except Exception as e:
                self._send_json({"error": str(e)}, 500)
            return

        if path == "/api/admin/users":
            if not self._is_admin():
                self._send_json({"error": "Yeh sirf admin ke liye hai."}, 403)
                return
            try:
                self._send_json({"users": accounts.overview()})
            except Exception as e:
                self._send_json({"error": str(e)}, 500)
            return

        if path == "/api/export/json":
            try:
                info = db_engine.create_backup(self.user["id"], "manual")
                self._send_bytes(info["json"].encode("utf-8"), "application/json; charset=utf-8", info["filename"])
            except Exception as e:
                self._send_json({"error": str(e)}, 500)
            return

        self._send_json({"error": "Not found"}, 404)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path in ("/login", "/signup"):
            self._handle_auth_post(path)
            return
        if not self._guard(path):
            return
        try:
            body = self._read_json()
            uid = self.user["id"]

            if path == "/api/profile":
                accounts.update_profile(uid, body.get("name"), body.get("theme"))
                self._load_user()
                self._send_json({"ok": True, "state": self._state()})
                return

            if path == "/api/password":
                accounts.change_password(uid, body.get("current"), body.get("new"), APP_PASSWORD, self._token())
                self._send_json({"ok": True})
                return

            if path == "/api/admin/users" or path.startswith("/api/admin/users/"):
                if not self._is_admin():
                    self._send_json({"error": "Yeh sirf admin ke liye hai."}, 403)
                    return
                target = path[len("/api/admin/users"):].strip("/")
                if target:
                    accounts.admin_action(int(target), body.get("action"), body.get("password"))
                else:
                    accounts.create_user(body.get("name"), body.get("username"), body.get("password"), "active")
                self._send_json({"ok": True, "users": accounts.overview()})
                return

            if path == "/api/expense":
                amt = body.get("amount")
                amt_val = db_engine.number(amt) if amt is not None and str(amt).strip() != "" else None
                with db_engine.get_conn() as conn:
                    conn.execute(
                        "INSERT INTO expense_log (user_id, date, category, description, payment_mode, amount) VALUES (?, ?, ?, ?, ?, ?)",
                        (uid, body["date"], body["category"], body.get("description", ""), body.get("payment_mode", "UPI"), amt_val)
                    )
                db_engine.create_backup(self.user["id"], "auto")
                self._send_json({"ok": True, "state": self._state()})
                return

            if path == "/api/daily":
                with db_engine.get_conn() as conn:
                    conn.execute(
                        "INSERT INTO daily_kharcha (user_id, date, item_name, category, description, payment_mode, amount) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (uid, body["date"], body["item_name"], body.get("category", "Other Expenses"), body.get("description", ""), body.get("payment_mode", "UPI"), db_engine.number(body["amount"]))
                    )
                db_engine.create_backup(self.user["id"], "auto")
                self._send_json({"ok": True, "state": self._state()})
                return

            if path == "/api/grocery":
                with db_engine.get_conn() as conn:
                    conn.execute(
                        "INSERT INTO grocery_list (user_id, date, item_name, quantity, unit, total_price, category, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (uid, body["date"], body["item_name"], db_engine.number(body["quantity"]), body.get("unit", "kg"), db_engine.number(body["total_price"]), body.get("category", "Other"), body.get("notes", ""))
                    )
                db_engine.create_backup(self.user["id"], "auto")
                self._send_json({"ok": True, "state": self._state()})
                return

            if path == "/api/lenden":
                with db_engine.get_conn() as conn:
                    conn.execute(
                        "INSERT INTO len_den (user_id, date, person_name, type, amount, payment_mode, expected_return_date, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (uid, body["date"], body["person_name"].strip(), body["type"], db_engine.number(body["amount"]), body.get("payment_mode", "UPI"), body.get("expected_return_date", ""), body.get("notes", ""))
                    )
                db_engine.create_backup(self.user["id"], "auto")
                self._send_json({"ok": True, "state": self._state()})
                return

            if path == "/api/budget":
                with db_engine.get_conn() as conn:
                    if "monthly_salary" in body:
                        conn.execute("INSERT OR REPLACE INTO user_settings (user_id, key, value) VALUES (?, 'monthly_salary', ?)", (uid, str(db_engine.number(body["monthly_salary"])),))
                    if "monthly_budget_limit" in body:
                        conn.execute("INSERT OR REPLACE INTO user_settings (user_id, key, value) VALUES (?, 'monthly_budget_limit', ?)", (uid, str(db_engine.number(body["monthly_budget_limit"])),))
                    for item in body.get("category_limits", []):
                        conn.execute("UPDATE user_categories SET budget_limit = ? WHERE id = ? AND user_id = ?", (db_engine.number(item["budget_limit"]), int(item["id"]), uid))
                db_engine.create_backup(self.user["id"], "auto")
                self._send_json({"ok": True, "state": self._state()})
                return

            if path == "/api/lists":
                kind = body.get("kind")
                with db_engine.get_conn() as conn:
                    if kind == "category":
                        name = body["name"].strip()
                        lim = db_engine.number(body.get("budget_limit", 0))
                        max_ord = db_engine._first(conn.execute("SELECT COALESCE(MAX(sort_order), 0) FROM user_categories WHERE user_id = ?", (uid,)).fetchone()) or 0
                        conn.execute("INSERT OR IGNORE INTO user_categories (user_id, name, budget_limit, sort_order) VALUES (?, ?, ?, ?)", (uid, name, lim, max_ord + 1))
                    elif kind == "kitchen":
                        conn.execute(
                            "INSERT OR REPLACE INTO user_kitchen_items (user_id, name, category, unit) VALUES (?, ?, ?, ?)",
                            (uid, body["name"].strip(), body["category"].strip(), body["unit"].strip())
                        )
                    elif kind == "daily":
                        conn.execute(
                            "INSERT OR REPLACE INTO user_daily_items (user_id, name, category) VALUES (?, ?, ?)",
                            (uid, body["name"].strip(), body["category"].strip())
                        )
                db_engine.create_backup(self.user["id"], "auto")
                self._send_json({"ok": True, "state": self._state()})
                return

            if path == "/api/backup":
                info = db_engine.create_backup(self.user["id"], "manual")
                self._send_json({"ok": True, "backup": info, "state": self._state()})
                return

            if path == "/api/restore":
                if "filename" in body:
                    res = db_engine.restore_from_backup_file(uid, body["filename"])
                    self._send_json({"ok": True, "result": res, "state": self._state()})
                    return
                elif "file_b64" in body:
                    fname = body.get("upload_name", "upload.json").lower()
                    raw = base64.b64decode(body["file_b64"])
                    if fname.endswith(".xlsx"):
                        parsed_data = parse_xlsx_upload(raw)
                        res = db_engine.restore_from_json_dict(uid, parsed_data)
                    elif fname.endswith(".db"):
                        res = db_engine.restore_from_json_dict(uid, db_engine.sqlite_bytes_to_dict(raw))
                    else:
                        parsed_data = json.loads(raw.decode("utf-8"))
                        res = db_engine.restore_from_json_dict(uid, parsed_data)
                    self._send_json({"ok": True, "result": res, "state": self._state()})
                    return

            if path == "/api/shutdown":
                if IS_CLOUD:
                    self._send_json({"error": "Cloud app band nahi kiya ja sakta"}, 400)
                    return
                self._send_json({"ok": True, "message": "Server shutting down..."})
                threading.Thread(target=lambda: (time.sleep(0.5), os._exit(0)), daemon=True).start()
                return

            self._send_json({"error": "Unknown endpoint"}, 404)
        except Exception as e:
            self._send_json({"error": str(e)}, 400)

    def do_PUT(self):
        parsed = urlparse(self.path)
        if not self._guard(parsed.path):
            return
        parts = [p for p in parsed.path.split("/") if p]
        # Expect /api/<resource>/<id>
        if len(parts) != 3 or parts[0] != "api":
            self._send_json({"error": "Invalid PUT path"}, 400)
            return
        res_name, rec_id = parts[1], int(parts[2])
        try:
            body = self._read_json()
            with db_engine.get_conn() as conn:
                if res_name == "expense":
                    amt = body.get("amount")
                    amt_val = db_engine.number(amt) if amt is not None and str(amt).strip() != "" else None
                    conn.execute(
                        "UPDATE expense_log SET date=?, category=?, description=?, payment_mode=?, amount=? WHERE id=? AND user_id=?",
                        (body["date"], body["category"], body.get("description", ""), body.get("payment_mode", "UPI"), amt_val, rec_id, self.user["id"])
                    )
                elif res_name == "daily":
                    conn.execute(
                        "UPDATE daily_kharcha SET date=?, item_name=?, category=?, description=?, payment_mode=?, amount=? WHERE id=? AND user_id=?",
                        (body["date"], body["item_name"], body.get("category", "Other Expenses"), body.get("description", ""), body.get("payment_mode", "UPI"), db_engine.number(body["amount"]), rec_id, self.user["id"])
                    )
                elif res_name == "grocery":
                    conn.execute(
                        "UPDATE grocery_list SET date=?, item_name=?, quantity=?, unit=?, total_price=?, category=?, notes=? WHERE id=? AND user_id=?",
                        (body["date"], body["item_name"], db_engine.number(body["quantity"]), body.get("unit", "kg"), db_engine.number(body["total_price"]), body.get("category", "Other"), body.get("notes", ""), rec_id, self.user["id"])
                    )
                elif res_name == "lenden":
                    conn.execute(
                        "UPDATE len_den SET date=?, person_name=?, type=?, amount=?, payment_mode=?, expected_return_date=?, notes=? WHERE id=? AND user_id=?",
                        (body["date"], body["person_name"].strip(), body["type"], db_engine.number(body["amount"]), body.get("payment_mode", "UPI"), body.get("expected_return_date", ""), body.get("notes", ""), rec_id, self.user["id"])
                    )
                else:
                    self._send_json({"error": "Unknown resource"}, 404)
                    return
            db_engine.create_backup(self.user["id"], "auto")
            self._send_json({"ok": True, "state": self._state()})
        except Exception as e:
            self._send_json({"error": str(e)}, 400)

    def do_DELETE(self):
        parsed = urlparse(self.path)
        if not self._guard(parsed.path):
            return
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) != 3 or parts[0] != "api":
            self._send_json({"error": "Invalid DELETE path"}, 400)
            return
        res_name, rec_id = parts[1], int(parts[2])
        table_map = {
            "expense": "expense_log",
            "daily": "daily_kharcha",
            "grocery": "grocery_list",
            "lenden": "len_den",
        }
        tbl = table_map.get(res_name)
        if not tbl:
            self._send_json({"error": "Unknown resource"}, 404)
            return
        try:
            with db_engine.get_conn() as conn:
                conn.execute(f"DELETE FROM {tbl} WHERE id = ? AND user_id = ?", (rec_id, self.user["id"]))
            db_engine.create_backup(self.user["id"], "auto")
            self._send_json({"ok": True, "state": self._state()})
        except Exception as e:
            self._send_json({"error": str(e)}, 400)


def open_browser_url(url: str):
    try:
        if os.name == "nt":
            os.startfile(url)
            return
    except Exception:
        pass
    try:
        webbrowser.open(url)
    except Exception:
        pass


SETUP_HTML = """<!DOCTYPE html><html><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>Batua setup</title></head>
<body style="font-family:system-ui,sans-serif;background:#F4F5F2;color:#14231E;padding:40px 20px;text-align:center">
<h2>Batua setup baaki hai</h2><p>__WHERE__</p>
<p><code>__MISSING__</code></p><p>__AFTER__</p></body></html>"""


SETUP_WHERE_RENDER = (
    "Render dashboard &rarr; is service ka <b>Environment</b> tab kholein aur yeh set karein:",
    "Save karte hi app apne aap restart hoke chalu ho jayega.",
)
SETUP_WHERE_VERCEL = (
    "Vercel dashboard &rarr; is project ki <b>Settings &rarr; Environment Variables</b> kholein aur yeh set karein:",
    "Save karne ke baad <b>Deployments</b> mein jaakar sabse upar wale ko <b>Redeploy</b> karein.",
)


def missing_cloud_settings() -> list[str]:
    """Settings a cloud deployment must have before the real app may be served."""
    return [k for k, ok in (("DATABASE_URL", db_engine.USE_PG), ("APP_PASSWORD", bool(APP_PASSWORD))) if not ok]


class SetupHandler(BaseHTTPRequestHandler):
    missing = []
    where = SETUP_WHERE_RENDER

    def log_message(self, format, *args):
        pass

    def _page(self) -> str:
        where, after = self.where
        return SETUP_HTML.replace("__WHERE__", where).replace("__AFTER__", after).replace("__MISSING__", ", ".join(self.missing))

    def _reply(self):
        if self.path == "/healthz":
            body, ctype = b'{"ok": true, "setup": true}', "application/json"
        else:
            body, ctype = self._page().encode("utf-8"), "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = do_PUT = do_DELETE = _reply


def main():
    if os.environ.get("PORT"):
        missing = missing_cloud_settings()
        if missing:
            # Never run in the cloud without a real database and a login password.
            SetupHandler.missing = missing
            port = int(os.environ["PORT"])
            print(f"Setup pending, missing env vars: {missing}", flush=True)
            ThreadingHTTPServer(("0.0.0.0", port), SetupHandler).serve_forever()
            return
    db_engine.init_db()
    try:
        db_engine.create_backup(db_engine.OWNER_ID, "startup")
    except Exception as e:
        print("Startup backup note:", e)

    if IS_CLOUD:
        port = int(os.environ.get("PORT", "10000"))
        server = ThreadingHTTPServer(("0.0.0.0", port), KharchaHandler)
        print(f"Batua cloud server running on port {port} | DB: {'PostgreSQL' if db_engine.USE_PG else 'SQLite'} | Login: {'ON' if APP_PASSWORD else 'OFF'}", flush=True)
        server.serve_forever()
        return

    port = find_free_port(5050)
    server = ThreadingHTTPServer(("127.0.0.1", port), KharchaHandler)
    url = f"http://127.0.0.1:{port}"
    print("\n============================================================")
    print("  BATUA SOFTWARE IS RUNNING!")
    print(f"  Browser URL  : {url}")
    print(f"  Database     : {db_engine.DB_PATH}")
    print("============================================================\n")
    threading.Timer(0.8, lambda: open_browser_url(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()


if __name__ == "__main__":
    main()
