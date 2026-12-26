"""Logins, data separation and the upgrade from the single-user version.

Run:  python -m unittest discover tests
Uses a temporary SQLite file, or an EMPTY PostgreSQL database if TEST_DATABASE_URL is set.
"""
import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.parse import urlencode

os.environ["APP_PASSWORD"] = "owner-pass"
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import app  # noqa: E402
import db_engine  # noqa: E402

app.time.sleep = lambda s: None

OLD_LIST_TABLES = [
    "CREATE TABLE app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    "CREATE TABLE expense_categories (id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, budget_limit REAL DEFAULT 0, sort_order INTEGER DEFAULT 0)",
    "CREATE TABLE payment_modes (id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL)",
    "CREATE TABLE kitchen_items (id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, category TEXT NOT NULL, unit TEXT NOT NULL)",
    "CREATE TABLE daily_items (id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, category TEXT NOT NULL)",
]


class Client:
    def __init__(self, port):
        self.port, self.cookie = port, ""

    def call(self, method, path, body=None, form=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        data = urlencode(form) if form is not None else (json.dumps(body) if body is not None else None)
        c.request(method, path, data, {"Cookie": self.cookie})
        r = c.getresponse()
        raw = r.read()
        if r.getheader("Set-Cookie"):
            self.cookie = r.getheader("Set-Cookie").split(";")[0]
        c.close()
        try:
            return r.status, json.loads(raw)
        except ValueError:
            return r.status, raw

    def login(self, username, password):
        return self.call("POST", "/login", form={"username": username, "password": password})[0] == 302


class ProfilesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db_engine.DATA_DIR = tempfile.mkdtemp()
        db_engine.DB_PATH = os.path.join(db_engine.DATA_DIR, "t.db")
        # A database as the single-user version left it: old tables, no user_id anywhere
        with db_engine.get_conn() as conn:
            for stmt in OLD_LIST_TABLES + [s for s in db_engine._schema_sql() if "user" not in s]:
                conn.execute(stmt)
            conn.execute("INSERT INTO app_settings VALUES ('monthly_salary', '12345')")
            conn.execute("INSERT INTO expense_categories VALUES (1, 'Old Category', 777, 0)")
            conn.execute("INSERT INTO payment_modes VALUES (1, 'UPI')")
            conn.execute("INSERT INTO expense_log (date, category, amount) VALUES ('2026-12-01', 'Old Category', 500)")
            conn.execute("INSERT INTO app_backups (filename, mode, created_at, payload) VALUES ('old.json', 'manual', '2026-12-01', '{}')")
        starts = [threading.Thread(target=db_engine.init_db) for _ in range(4)]
        [t.start() for t in starts]
        [t.join() for t in starts]
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), app.KharchaHandler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.admin = cls.client()
        assert cls.admin.login("Sandy ", "owner-pass")

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    @classmethod
    def client(cls):
        return Client(cls.server.server_port)

    def member(self, username):
        status, res = self.admin.call("POST", "/api/admin/users", {"name": username.title(), "username": username, "password": "secret1"})
        self.assertEqual(status, 200, res)
        c = self.client()
        self.assertTrue(c.login(username, "secret1"))
        c.id = next(u["id"] for u in res["users"] if u["username"] == username)
        return c

    def test_old_data_belongs_to_owner(self):
        _, st = self.admin.call("GET", "/api/state")
        self.assertEqual(st["settings"]["monthly_salary"], 12345)
        self.assertEqual([(c["name"], c["budget_limit"]) for c in st["expense_categories"]], [("Old Category", 777)])
        self.assertEqual([r["amount"] for r in st["expense_log"]], [500])
        self.assertIn("old.json", [b["filename"] for b in st["backups"]])

    def test_users_cannot_touch_each_other(self):
        a, b = self.member("asha"), self.member("bala")
        rows = {
            "expense": ("expense_log", {"date": "2026-12-02", "category": "Room Rent", "amount": 10}),
            "daily": ("daily_kharcha", {"date": "2026-12-02", "item_name": "Chai", "amount": 11}),
            "grocery": ("grocery_list", {"date": "2026-12-02", "item_name": "Atta", "quantity": 1, "total_price": 12}),
            "lenden": ("len_den", {"date": "2026-12-02", "person_name": "Ravi", "type": "Diya (Given)", "amount": 13}),
        }
        for kind, (table, body) in rows.items():
            _, res = a.call("POST", f"/api/{kind}", body)
            row = res["state"][table][0]
            for other in (b, self.admin):
                other.call("PUT", f"/api/{kind}/{row['id']}", {**body, "amount": 999, "total_price": 999})
                other.call("DELETE", f"/api/{kind}/{row['id']}")
            self.assertEqual(a.call("GET", "/api/state")[1][table], [row])
            self.assertEqual(b.call("GET", "/api/state")[1][table], [])

        _, st = a.call("GET", "/api/state")
        cat = st["expense_categories"][0]
        b.call("POST", "/api/budget", {"monthly_salary": 5, "category_limits": [{"id": cat["id"], "budget_limit": 999}]})
        b.call("POST", "/api/lists", {"kind": "category", "name": "Only B"})
        after = a.call("GET", "/api/state")[1]
        self.assertEqual((after["settings"], after["expense_categories"]), (st["settings"], st["expense_categories"]))

        # Restoring (which clears the lists first) only affects the person doing it
        self.assertEqual(b.call("POST", "/api/restore", {"filename": st["backups"][0]["filename"]})[0], 400)
        mine = b.call("GET", "/api/state")[1]["backups"][0]["filename"]
        self.assertEqual(b.call("POST", "/api/restore", {"filename": mine})[0], 200)
        self.assertEqual(a.call("GET", "/api/state")[1]["grocery_list"], st["grocery_list"])

        self.assertEqual(b.call("GET", f"/api/state?user={a.id}")[0], 403)
        self.assertEqual(b.call("GET", f"/api/export/excel?user={a.id}")[0], 403)
        self.assertEqual(b.call("GET", "/api/admin/users")[0], 403)
        self.assertEqual(b.call("POST", f"/api/admin/users/{a.id}", {"action": "block"})[0], 403)

        _, seen = self.admin.call("GET", f"/api/state?user={a.id}")
        self.assertEqual((seen["viewing"]["name"], seen["grocery_list"]), ("Asha", st["grocery_list"]))
        self.assertEqual(self.admin.call("GET", f"/api/export/excel?user={a.id}")[0], 200)
        asha = next(u for u in self.admin.call("GET", "/api/admin/users")[1]["users"] if u["id"] == a.id)
        self.assertEqual((asha["spend"]["Dec-2026"], asha["entries"]), (33, 4))

    def test_signup_needs_approval(self):
        c = self.client()
        form = {"name": "<b>Chand</b>", "username": "chand", "password": "secret1"}
        self.assertEqual(c.call("POST", "/signup", form=form)[0], 200)
        self.assertEqual(c.call("POST", "/signup", form=form)[0], 400)
        self.assertFalse(c.login("chand", "secret1"))
        users = self.admin.call("GET", "/api/admin/users")[1]["users"]
        uid = next(u["id"] for u in users if u["username"] == "chand")
        self.admin.call("POST", f"/api/admin/users/{uid}", {"action": "approve"})
        self.assertTrue(c.login("chand", "secret1"))
        self.assertTrue(c.call("GET", "/api/state")[1]["expense_categories"])
        self.admin.call("POST", f"/api/admin/users/{uid}", {"action": "block"})
        self.assertEqual(c.call("GET", "/api/state")[0], 401)
        self.assertFalse(c.login("chand", "secret1"))

    def test_passwords(self):
        c = self.member("deepa")
        phone = self.client()
        self.assertTrue(phone.login("deepa", "secret1"))
        self.assertEqual(c.call("POST", "/api/password", {"current": "nope", "new": "secret2"})[0], 400)
        self.assertEqual(c.call("POST", "/api/password", {"current": "secret1", "new": "secret2"})[0], 200)
        self.assertEqual(c.call("GET", "/api/state")[0], 200)
        self.assertEqual(phone.call("GET", "/api/state")[0], 401)
        self.assertFalse(phone.login("deepa", "owner-pass"))  # APP_PASSWORD is only for the owner
        for _ in range(9):
            phone.login("deepa", "wrong")
        self.assertFalse(phone.login("deepa", "secret2"), "locked after 10 wrong passwords")
        self.admin.call("POST", f"/api/admin/users/{c.id}", {"action": "reset_password", "password": "secret3"})
        self.assertTrue(phone.login("deepa", "secret3"))
        old = phone.cookie
        phone.call("GET", "/logout")
        phone.cookie = old
        self.assertEqual(phone.call("GET", "/api/state")[0], 401)

    def test_not_logged_in(self):
        c = self.client()
        for path in ("/api/state", "/api/export/json", "/api/export/excel", "/api/admin/users"):
            self.assertEqual(c.call("GET", path)[0], 401)
        self.assertEqual(c.call("GET", "/")[0], 302)
        self.assertEqual(c.call("POST", "/api/expense", {})[0], 401)
        self.assertEqual(c.call("DELETE", "/api/expense/1")[0], 401)


if __name__ == "__main__":
    unittest.main()
