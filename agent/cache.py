"""Durable state and retry-safe outbox shared by desktop and network loops."""
import json
import sqlite3
import threading
import uuid
from datetime import datetime
from contextlib import contextmanager


class Cache:
    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.RLock()
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS queue (id TEXT PRIMARY KEY, kind TEXT, payload TEXT);
            CREATE TABLE IF NOT EXISTS commands (id TEXT PRIMARY KEY);
        """)

    @contextmanager
    def transaction(self):
        with self.lock, self.db:
            yield self

    def get(self, key, default=None):
        with self.lock:
            row = self.db.execute("SELECT v FROM kv WHERE k=?", (key,)).fetchone()
            return json.loads(row[0]) if row else default

    def put(self, key, value):
        self.db.execute("INSERT OR REPLACE INTO kv VALUES (?,?)", (key, json.dumps(value)))

    def queue(self, kind, payload):
        key = str(uuid.uuid4())
        self.db.execute("INSERT INTO queue VALUES (?,?,?)", (key, kind, json.dumps(payload)))
        return key

    def prune(self, cutoff):
        for key, payload in self.db.execute("SELECT id,payload FROM queue").fetchall():
            ts=json.loads(payload).get("ts")
            if ts:
                try:
                    if datetime.fromisoformat(ts).timestamp()<cutoff:
                        self.db.execute("DELETE FROM queue WHERE id=?",(key,))
                except (TypeError,ValueError):
                    self.db.execute("DELETE FROM queue WHERE id=?",(key,))

    def batch(self, kind=None):
        """Tối đa 100 mục cũ nhất; có ``kind`` thì chỉ lấy loại đó (sự kiện không che mất yêu cầu)."""
        with self.lock:
            rows = self.db.execute(
                "SELECT id,kind,payload FROM queue WHERE ? IS NULL OR kind=? ORDER BY rowid LIMIT 100", (kind, kind)
            ).fetchall()
            return [(key, kind, json.loads(payload)) for key, kind, payload in rows]

    def ack(self, key):
        with self.transaction():
            self.db.execute("DELETE FROM queue WHERE id=?", (key,))
