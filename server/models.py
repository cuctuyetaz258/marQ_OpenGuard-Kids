"""Database schema version 1 (SQLite via SQLAlchemy).""" 
import os
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine, event


def default_db_path():
    """Đường dẫn CSDL dùng CHUNG cho seed và server (OGK_DB_PATH, hoặc OGK_DB như README)."""
    return Path(os.environ.get("OGK_DB_PATH") or os.environ.get("OGK_DB")
                or Path(__file__).resolve().parent / "ogk.sqlite3")

SCHEMA = [
    "CREATE TABLE IF NOT EXISTS parents(id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'parent')",
    "CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, parent_id TEXT NOT NULL REFERENCES parents(id), csrf TEXT NOT NULL, expires REAL NOT NULL)",
    "CREATE TABLE IF NOT EXISTS attempts(key TEXT PRIMARY KEY, failures INTEGER NOT NULL, until REAL NOT NULL)",
    "CREATE TABLE IF NOT EXISTS children(id TEXT PRIMARY KEY, parent_id TEXT NOT NULL REFERENCES parents(id), name TEXT NOT NULL, policy TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS codes(code TEXT PRIMARY KEY, child_id TEXT NOT NULL REFERENCES children(id), expires REAL NOT NULL)",
    "CREATE TABLE IF NOT EXISTS devices(id TEXT PRIMARY KEY, child_id TEXT NOT NULL REFERENCES children(id), fingerprint TEXT NOT NULL UNIQUE, key TEXT NOT NULL, refresh TEXT NOT NULL, access TEXT, expires REAL, seen REAL, used REAL DEFAULT 0, revoked INTEGER DEFAULT 0, generation INTEGER DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, device_id TEXT NOT NULL REFERENCES devices(id), ts REAL NOT NULL, type TEXT NOT NULL, subject TEXT NOT NULL, duration_sec REAL NOT NULL, policy_id TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS requests(id TEXT PRIMARY KEY, device_id TEXT NOT NULL REFERENCES devices(id), ts REAL NOT NULL, type TEXT NOT NULL, subject TEXT NOT NULL, response TEXT, state TEXT NOT NULL DEFAULT 'pending')",
    "CREATE TABLE IF NOT EXISTS commands(id TEXT PRIMARY KEY, device_id TEXT NOT NULL REFERENCES devices(id), payload TEXT NOT NULL, issued REAL NOT NULL, ack INTEGER DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, child_id TEXT NOT NULL REFERENCES children(id), ts REAL NOT NULL, actor TEXT NOT NULL, ip TEXT NOT NULL, action TEXT NOT NULL, old TEXT, new TEXT)",
    "CREATE INDEX IF NOT EXISTS event_date ON events(device_id, ts)",
    "PRAGMA user_version=1",
]

class Database:
    def __init__(self, path):
        self.engine = create_engine("sqlite:///" + str(path), connect_args={"check_same_thread": False})
        @event.listens_for(self.engine, "connect")
        def setup(conn, _):
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA busy_timeout=5000")
            conn.execute("PRAGMA journal_mode=WAL")
        with self.engine.begin() as conn:
            version=conn.exec_driver_sql("PRAGMA user_version").scalar()
            if version not in (0,1):
                raise RuntimeError(f"Unsupported database schema version: {version}")
            for sql in SCHEMA:
                conn.exec_driver_sql(sql)

    @contextmanager
    def transaction(self):
        with self.engine.begin() as conn:
            yield conn

def rows(conn, sql, args=()):
    return [dict(row) for row in conn.exec_driver_sql(sql, args).mappings()]

def one(conn, sql, args=()):
    result = rows(conn, sql, args)
    return result[0] if result else None

def run(conn, sql, args=()):
    return conn.exec_driver_sql(sql, args)
