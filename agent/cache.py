"""Durable state and retry-safe outbox shared by desktop and network loops."""
import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime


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
        # ts là ISO 8601 có múi giờ. Không nạp toàn bộ outbox dài ngày vào RAM.
        self.db.execute("""
            DELETE FROM queue WHERE CASE WHEN json_valid(payload)
            THEN coalesce(julianday(json_extract(payload,'$.ts')), 0) < julianday(?, 'unixepoch')
            ELSE 1 END
        """, (cutoff,))
        if self.get("block_at", 0) < cutoff:
            self.db.execute("DELETE FROM kv WHERE k IN ('block','last_block','block_at')")
        # Báo cáo 4 tuần có thể chứa dữ liệu từ 28 ngày trước khi nhận.
        if self.get("child_view_at", 0) - 28 * 86400 < cutoff:
            self.db.execute("DELETE FROM kv WHERE k IN ('child_view','child_view_at')")
        else:
            # Nhật ký trong bản báo cáo cuối có thể cũ hơn chính bản báo cáo.
            view = self.get("child_view", {})
            if view.get("audit") or "history" in view:
                view["audit"] = [item for item in view.get("audit", []) if item.get("ts", 0) >= cutoff]
                view.pop("history", None)  # bản tóm tắt cũ không có dấu thời gian
                self.put("child_view", view)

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

    def upload_batch(self, kind, cutoff):
        """Loại mục vừa quá hạn giữa hai lần dọn, kể cả sau khi chỉnh mốc giờ theo server."""
        ready = []
        with self.transaction():
            for key, category, body in self.batch(kind):
                try:
                    ts = datetime.fromisoformat(body["ts"]).timestamp()
                except (KeyError, TypeError, ValueError, OSError, OverflowError):
                    ts = 0
                if ts < cutoff:
                    self.db.execute("DELETE FROM queue WHERE id=?", (key,))
                else:
                    ready.append((key, category, body))
        return ready
