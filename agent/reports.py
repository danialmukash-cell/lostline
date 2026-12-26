"""Local queue. No phone numbers, audio or full transcripts."""

import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

REPORT_STATES = {"pending", "desk", "closed"}


class Reports:
    def __init__(self, db):
        self.path = Path(db)
        self.path.parent.mkdir(exist_ok=True, parents=True)
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS reports(
                session TEXT PRIMARY KEY, code TEXT NOT NULL UNIQUE,
                created TEXT NOT NULL, source TEXT NOT NULL,
                item TEXT NOT NULL, route TEXT NOT NULL, clue TEXT,
                lead TEXT, status TEXT NOT NULL DEFAULT 'pending')""")
            conn.commit()

    def file(self, session, source, item, route, clue, lead):
        with closing(sqlite3.connect(self.path, timeout=4)) as conn, conn:
            for _ in range(5):
                code = str(secrets.randbelow(90_000_000) + 10_000_000)
                conn.execute(
                    """INSERT OR IGNORE INTO reports
                    (session,code,created,source,item,route,clue,lead) VALUES(?,?,?,?,?,?,?,?)""",
                    (
                        session,
                        code,
                        datetime.now(timezone.utc).isoformat(timespec="seconds"),
                        source,
                        item,
                        route,
                        clue,
                        lead,
                    ),
                )
                row = conn.execute(
                    "SELECT code FROM reports WHERE session=?", (session,)
                ).fetchone()
                if row:
                    return row[0]
        raise RuntimeError("No available reference")

    def status(self, code):
        with closing(sqlite3.connect(self.path)) as conn:
            row = conn.execute("SELECT status FROM reports WHERE code=?", (code,)).fetchone()
            return row[0] if row else None

    def recent(self, limit=None):
        sql = """SELECT code,created,source,item,route,clue,lead,status
                 FROM reports ORDER BY created DESC, rowid DESC"""
        with closing(sqlite3.connect(self.path)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(sql) if limit is None else conn.execute(sql + " LIMIT ?", (limit,))
            return [dict(row) for row in rows]

    def update_status(self, code, status, previous=None):
        if status not in REPORT_STATES:
            raise ValueError("Unknown report status")
        sql = "UPDATE reports SET status=? WHERE code=?"
        params = (status, code)
        if previous is not None:
            sql += " AND status=?"
            params += (previous,)
        with closing(sqlite3.connect(self.path, timeout=4)) as conn, conn:
            return conn.execute(sql, params).rowcount == 1
