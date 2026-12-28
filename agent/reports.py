"""Local queue. No phone numbers, audio or full transcripts."""

import hashlib
import secrets
import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

REPORT_STATES = {"pending", "desk", "closed"}
WAIT = 10  # seconds for another process to finish writing


class Reports:
    def __init__(self, db):
        self.path = Path(db)
        self.path.parent.mkdir(exist_ok=True, parents=True)
        self.writing = threading.Lock()  # callers queue here instead of failing on a busy file
        with closing(sqlite3.connect(self.path, timeout=WAIT)) as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS reports(
                session TEXT PRIMARY KEY, code TEXT NOT NULL UNIQUE,
                created TEXT NOT NULL, source TEXT NOT NULL,
                item TEXT NOT NULL, route TEXT NOT NULL, clue TEXT,
                lead TEXT, status TEXT NOT NULL DEFAULT 'pending')""")
            conn.commit()

    def file(self, session, source, item, route, clue, lead):
        """Save once per session and content, and return the reference."""
        created = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self.writing, closing(sqlite3.connect(self.path, timeout=WAIT)) as conn, conn:
            for _ in range(8):
                code = str(secrets.randbelow(90_000_000) + 10_000_000)
                conn.execute(
                    """INSERT OR IGNORE INTO reports
                    (session,code,created,source,item,route,clue,lead) VALUES(?,?,?,?,?,?,?,?)""",
                    (session, code, created, source, item, route, clue, lead),
                )
                row = conn.execute(
                    "SELECT code,item,route,clue FROM reports WHERE session=?", (session,)
                ).fetchone()
                if row and row[1:] == (item, route, clue):
                    return row[0]
                if row:
                    # A second connection of the same call reports something else.
                    session = hashlib.sha256(f"{session}/next".encode()).hexdigest()
        raise RuntimeError("No available reference")

    def status(self, code):
        with closing(sqlite3.connect(self.path, timeout=WAIT)) as conn:
            row = conn.execute("SELECT status FROM reports WHERE code=?", (code,)).fetchone()
            return row[0] if row else None

    def recent(self, limit=None, status=None, code=None):
        """(reports, how many there are in all), newest first."""
        chosen = {"status": status, "code": code}
        params = [value for value in chosen.values() if value is not None]
        where = " AND ".join(f"{key}=?" for key, value in chosen.items() if value is not None)
        source = "FROM reports" + (f" WHERE {where}" if where else "")
        sql = f"""SELECT code,created,source,item,route,clue,lead,status
                  {source} ORDER BY created DESC, rowid DESC LIMIT ?"""
        with closing(sqlite3.connect(self.path, timeout=WAIT)) as conn:
            conn.row_factory = sqlite3.Row
            total = conn.execute(f"SELECT count(*) {source}", params).fetchone()[0]
            rows = conn.execute(sql, [*params, -1 if limit is None else limit])
            return [dict(row) for row in rows], total

    def update_status(self, code, status, previous=None):
        if status not in REPORT_STATES:
            raise ValueError("Unknown report status")
        sql = "UPDATE reports SET status=? WHERE code=?"
        params = (status, code)
        if previous is not None:
            sql += " AND status=?"
            params += (previous,)
        with self.writing, closing(sqlite3.connect(self.path, timeout=WAIT)) as conn, conn:
            return conn.execute(sql, params).rowcount == 1
