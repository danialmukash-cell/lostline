"""SQLite or PostgreSQL queue. No phone numbers, audio or full transcripts."""

import hashlib
import secrets
import sqlite3
import threading
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

REPORT_STATES = {"pending", "desk", "closed"}
WAIT = 10  # seconds for another process to finish writing


class StoreUnavailable(Exception):
    """Remote queue unavailable. Never expose connection details."""


STORE_ERRORS = (sqlite3.Error, StoreUnavailable)


class Reports:
    def __init__(self, db):
        self._dsn = str(db) if str(db).startswith(("postgresql://", "postgres://")) else None
        self.path = None if self._dsn else Path(db)
        if self.path is not None:
            self.path.parent.mkdir(exist_ok=True, parents=True)
        self.writing = threading.Lock()  # callers queue here instead of failing on a busy file
        with self.connection() as conn:
            # SQLite provides rowid implicitly. PostgreSQL needs a tie breaker.
            seq = "rowid BIGSERIAL UNIQUE," if self._dsn else ""
            conn.execute(f"""CREATE TABLE IF NOT EXISTS reports(
                {seq}
                session TEXT PRIMARY KEY, code TEXT NOT NULL UNIQUE,
                created TEXT NOT NULL, source TEXT NOT NULL,
                item TEXT NOT NULL, route TEXT NOT NULL, clue TEXT,
                lead TEXT, status TEXT NOT NULL DEFAULT 'pending')""")

    @contextmanager
    def connection(self):
        if self._dsn:
            import psycopg

            try:
                with psycopg.connect(self._dsn, connect_timeout=5, prepare_threshold=None) as conn:
                    yield conn
            except psycopg.Error:
                raise StoreUnavailable("PostgreSQL operation failed") from None
        else:
            with closing(sqlite3.connect(self.path, timeout=WAIT)) as conn, conn:
                yield conn

    def query(self, conn, sql, args):
        # Only adapt placeholders in fixed statements. Values stay bound separately.
        return conn.execute(sql.replace("?", "%s") if self._dsn else sql, args)

    def file(self, session, source, item, route, clue, lead):
        """Save once per session and content, and return the reference."""
        created = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self.writing, self.connection() as conn:
            for _ in range(8):
                code = str(secrets.randbelow(90_000_000) + 10_000_000)
                self.query(
                    conn,
                    """INSERT INTO reports
                    (session,code,created,source,item,route,clue,lead) VALUES(?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING""",
                    (session, code, created, source, item, route, clue, lead),
                )
                row = self.query(
                    conn,
                    "SELECT code,item,route,clue FROM reports WHERE session=?",
                    (session,),
                ).fetchone()
                if row and row[1:] == (item, route, clue):
                    return row[0]
                if row:
                    # A second connection of the same call reports something else.
                    session = hashlib.sha256(f"{session}/next".encode()).hexdigest()
        raise RuntimeError("No available reference")

    def status(self, code):
        with self.connection() as conn:
            row = self.query(conn, "SELECT status FROM reports WHERE code=?", (code,)).fetchone()
            return row[0] if row else None

    def recent(self, limit=None, status=None, code=None):
        """(reports, how many there are in all), newest first."""
        chosen = {"status": status, "code": code}
        params = [value for value in chosen.values() if value is not None]
        where = " AND ".join(f"{key}=?" for key, value in chosen.items() if value is not None)
        source = "FROM reports" + (f" WHERE {where}" if where else "")
        sql = f"""SELECT code,created,source,item,route,clue,lead,status
                  {source} ORDER BY created DESC, rowid DESC"""
        with self.connection() as conn:
            total = self.query(conn, f"SELECT count(*) {source}", params).fetchone()[0]
            if limit is not None:
                sql += " LIMIT ?"
                params.append(limit)
            rows = self.query(conn, sql, params)
            names = [column[0] for column in rows.description]
            return [dict(zip(names, row)) for row in rows], total

    def update_status(self, code, status, previous=None):
        if status not in REPORT_STATES:
            raise ValueError("Unknown report status")
        sql = "UPDATE reports SET status=? WHERE code=?"
        params = (status, code)
        if previous is not None:
            sql += " AND status=?"
            params += (previous,)
        with self.writing, self.connection() as conn:
            return self.query(conn, sql, params).rowcount == 1
