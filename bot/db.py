"""SQLite storage. A new connection per operation keeps it thread-safe."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL UNIQUE,
    required_skills TEXT NOT NULL,
    nice_skills TEXT NOT NULL DEFAULT '',
    active INTEGER NOT NULL DEFAULT 1,
    level TEXT NOT NULL DEFAULT 'fresher',
    min_years REAL NOT NULL DEFAULT 0,
    location TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL REFERENCES jobs(id),
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    phone TEXT NOT NULL DEFAULT '',
    years REAL,
    reason TEXT NOT NULL DEFAULT '',
    resume_file TEXT NOT NULL,
    resume_name TEXT NOT NULL,
    source TEXT NOT NULL,
    score REAL,
    breakdown TEXT NOT NULL DEFAULT '',
    matched TEXT NOT NULL DEFAULT '',
    missing TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'received',
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    decide_after TEXT NOT NULL,
    ack_sent INTEGER NOT NULL DEFAULT 0,
    manager_sent INTEGER NOT NULL DEFAULT 0,
    result_sent INTEGER NOT NULL DEFAULT 0,
    attempts INTEGER NOT NULL DEFAULT 0,
    UNIQUE (job_id, email)
);
CREATE TABLE IF NOT EXISTS processed_mail (message_id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

def now():
    return datetime.now(timezone.utc)


class Database:
    def __init__(self, path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as con:
            con.executescript(SCHEMA)

    @contextmanager
    def connect(self):
        con = sqlite3.connect(self.path, timeout=15)
        con.row_factory = sqlite3.Row
        try:
            with con:
                yield con
        finally:
            con.close()

    def one(self, sql, *args):
        with self.connect() as con:
            return con.execute(sql, args).fetchone()

    def all(self, sql, *args):
        with self.connect() as con:
            return con.execute(sql, args).fetchall()

    def run(self, sql, *args):
        with self.connect() as con:
            cur = con.execute(sql, args)
            return cur.lastrowid if sql.lstrip().upper().startswith("INSERT") else cur.rowcount
