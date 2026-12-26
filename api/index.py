"""Vercel entry point: serves the same Kharcha app (../app.py) as a Vercel Function.

vercel.json sends every request here. Render and the local Windows version still
start the app with `python app.py` and never load this file.
"""
import os
import sys
import threading

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import app as kharcha  # noqa: E402
import db_engine  # noqa: E402

_ready = False
_ready_lock = threading.Lock()


def _ensure_db():
    """Create the tables on a brand-new database, checked once per function instance.

    No startup backup here (unlike app.main): instances start many times a day, and
    those copies would push the real per-change backups out of the last-40 list.
    """
    global _ready
    if _ready:
        return
    with _ready_lock:
        if not _ready:
            ok, _ = db_engine.check_db_integrity()
            if not ok:
                db_engine.init_db()
            _ready = True


class AppHandler(kharcha.KharchaHandler):
    def _guard(self, path: str) -> bool:
        if not super()._guard(path):
            return False
        if path.startswith("/api/"):
            try:
                _ensure_db()
            except Exception as e:
                print(f"Database not reachable: {type(e).__name__}: {e}", flush=True)
                self._send_json({"error": "Database se connection nahi hua. Thodi der baad dobara try karein."}, 503)
                return False
        return True


# Never serve the app without a real database and a login password.
_missing = kharcha.missing_cloud_settings()
if _missing:
    kharcha.SetupHandler.missing = _missing
    kharcha.SetupHandler.where = kharcha.SETUP_WHERE_VERCEL


class handler(kharcha.SetupHandler if _missing else AppHandler):
    pass
