"""OpenGuard Kids API server — chỉ lưu siêu dữ liệu, phân tách theo vai trò & quyền sở hữu."""
from __future__ import annotations

import json
import os
import re
import secrets
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .models import Database, default_db_path, one, rows, run
from .routes import (
    audit as audit_routes,
    auth as auth_routes,
    commands as commands_routes,
    enroll as enroll_routes,
    events as events_routes,
    heartbeat as heartbeat_routes,
    policy as policy_routes,
    reports as reports_routes,
    requests as requests_routes,
)
from .security import Vault, digest, password_hash, sign

DAY = 86400
RETENTION_DAYS = 90
VN_TZ = timezone(timedelta(hours=7))  # báo cáo tính theo giờ Việt Nam (docs/PROTOCOL.md)
# Sự kiện về thời gian sử dụng, không gắn với ứng dụng hay tên miền nào -> subject được để trống
SUBJECTLESS_EVENTS = {"quota_warning", "locked", "unlock_request", "override_granted"}
REQUEST_ALIASES = {"extra_time": "more_time", "report_wrong_block": "wrong_block"}
ROOT = Path(__file__).resolve().parents[1]
DASHBOARD_DIR = ROOT / "dashboard"


def uid() -> str:
    return uuid.uuid4().hex


def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def clean(val, max_len: int = 120, allow_empty: bool = False) -> str:
    if not isinstance(val, str):
        raise HTTPException(422, "Expected string")
    s = val.strip()
    if not allow_empty and not s:
        raise HTTPException(422, "Field cannot be empty")
    if len(s) > max_len:
        raise HTTPException(422, "Field too long")
    return s


def subject(val) -> str:
    s = clean(val, 180).lower().rstrip(".")
    if "://" in s or "/" in s or "?" in s or " " in s:
        raise HTTPException(422, "Only domain or app basename is allowed (no full URL)")
    return s


def app_or_domain(val, allow_empty: bool = False) -> str:
    """Tên miền, hoặc tên tệp ứng dụng (được có dấu cách nếu là .exe, vd "Cloudflare WARP.exe").

    Vẫn từ chối URL, đường dẫn và chuỗi có dấu cách khác (có thể là tiêu đề cửa sổ, NT2).
    """
    s = clean(val, 180, allow_empty).lower().rstrip(".")
    if re.search(r'[\\/?#:*"<>|\x00-\x1f]', s) or (" " in s and not s.endswith(".exe")):
        raise HTTPException(422, "Only domain or app basename is allowed (no full URL)")
    return s


def _parse_ts(val) -> float:
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        try:
            return datetime.fromisoformat(val.replace("Z", "+00:00")).timestamp()
        except ValueError:
            pass
    return time.time()


def fail(code: int, message: str):
    raise HTTPException(code, message)


def initial_policy(child_id: str, author: str) -> dict:
    return {
        "id": uid(),
        "version": 1,
        "child_id": child_id,
        "weekday_minutes": 90,
        "weekend_minutes": 120,
        "slots": ["1" * 48] * 7,
        "category_actions": {
            "education": "allow",
            "entertainment": "allow",
            "social": "block",
            "games": "block",
            "adult": "block",
            "uncategorized": "allow",
        },
        "blocked_domains": [],
        "allowed_domains": [],
        "blocked_apps": [],
        "allowed_apps": [],
        "safesearch": True,
        "block_doh": True,
        "reason": "Quy định an toàn mặc định cho trẻ 6–11 tuổi",
        "author": author,
        "set_by": author,
    }


def create_app(
    db_path: str | Path | None = None,
    master_key: str | None = None,
    host: str | None = None,
) -> FastAPI:
    db_file = Path(db_path or default_db_path())
    host = host or os.environ.get("OGK_SERVER_HOST") or "localhost"
    key_hex = master_key or os.environ.get("OGK_MASTER_KEY")
    if not key_hex:
        raise RuntimeError("Thiếu biến môi trường OGK_MASTER_KEY (64 ký tự hex).")

    db = Database(db_file)
    vault = Vault(key_hex)

    # Bộ giới hạn tần suất đơn giản trong bộ nhớ theo IP (rate limit)
    buckets: dict[str, deque[float]] = defaultdict(deque)

    def audit(conn, child_id: str, actor: str, req: Request | None, action: str, before=None, after=None):
        ip = req.client.host if req and req.client else "system"
        run(
            conn,
            "INSERT INTO audit(child_id,ts,actor,ip,action,old,new) VALUES(?,?,?,?,?,?,?)",
            (
                child_id,
                time.time(),
                actor,
                ip,
                action,
                dumps(before) if before is not None else None,
                dumps(after) if after is not None else None,
            ),
        )

    def prune(conn):
        cutoff = time.time() - RETENTION_DAYS * DAY
        run(conn, "DELETE FROM events WHERE ts < ?", (cutoff,))
        run(conn, "DELETE FROM requests WHERE ts < ?", (cutoff,))
        run(conn, "DELETE FROM audit WHERE ts < ?", (cutoff,))

    def parent(req: Request, conn, write: bool = False, roles: Iterable[str] = ("parent", "admin", "child-view")):
        raw = req.cookies.get("ogk_session")
        if not raw:
            fail(401, "Authentication required")
        tok = digest(raw)
        s = one(conn, "SELECT * FROM sessions WHERE token=? AND expires>?", (tok, time.time()))
        if not s:
            fail(401, "Session expired")
        p = one(conn, "SELECT * FROM parents WHERE id=?", (s["parent_id"],))
        if not p or p["role"] not in roles:
            fail(403, "Forbidden")
        if write:
            if p["role"] not in ("parent", "admin"):
                fail(403, "Read-only role")
            csrf = req.headers.get("X-CSRF-Token", "")
            if not secrets.compare_digest(csrf, s["csrf"]):
                fail(403, "CSRF denied")
        return {
            "parent_id": p["id"],
            "username": p["username"],
            "role": p["role"],
            "token": tok,
            "csrf": s["csrf"],
        }

    def owned(conn, p: dict, child_id: str):
        c = one(conn, "SELECT * FROM children WHERE id=?", (child_id,))
        if not c or (p["role"] != "admin" and c["parent_id"] != p["parent_id"]):
            fail(404, "Child not found")
        return c

    def device_for(conn, p: dict, device_id: str):
        d = one(conn, "SELECT * FROM devices WHERE id=?", (device_id,))
        if not d:
            fail(404, "Device not found")
        owned(conn, p, d["child_id"])
        return d

    def agent(conn, access_token: str):
        if not access_token:
            fail(401, "Missing bearer token")
        d = one(
            conn,
            "SELECT * FROM devices WHERE access=? AND expires>? AND revoked=0",
            (digest(access_token), time.time()),
        )
        if not d:
            fail(401, "Invalid or expired device token")
        return d

    def bearer(req: Request, conn):
        hdr = req.headers.get("Authorization", "")
        if not hdr.startswith("Bearer "):
            fail(401, "Missing bearer token")
        return agent(conn, hdr[7:].strip())

    def command(conn, d: dict, op: str) -> dict:
        cmd_id = uid()
        issued = time.time()
        payload = {"id": cmd_id, "type": op, "issued_at": issued, "generation": d["generation"]}
        sig = sign(payload, vault.decrypt(d["key"], d["id"]))
        body = dumps({**payload, "hmac": sig})
        run(
            conn,
            "INSERT INTO commands(id,device_id,payload,issued,ack) VALUES(?,?,?,?,0)",
            (cmd_id, d["id"], body, issued),
        )
        return json.loads(body)

    def pending(conn, d: dict) -> list[dict]:
        rs = rows(conn, "SELECT payload FROM commands WHERE device_id=? AND ack=0 ORDER BY issued ASC", (d["id"],))
        return [json.loads(r["payload"]) for r in rs]

    def history(conn, child_id: str) -> list[dict]:
        rs = rows(conn, "SELECT * FROM audit WHERE child_id=? ORDER BY ts DESC LIMIT 100", (child_id,))
        return [
            {
                "id": r["id"],
                "actor": r["actor"],
                "ip": r["ip"],
                "ts": r["ts"],
                "action": r["action"],
                "old": json.loads(r["old"]) if r["old"] else None,
                "new": json.loads(r["new"]) if r["new"] else None,
            }
            for r in rs
        ]

    def vn_midnight() -> float:
        return datetime.now(VN_TZ).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()

    def expire_requests(conn):
        """Yêu cầu xin thêm giờ chỉ có giá trị trong ngày: qua 0 giờ mà chưa trả lời thì hết hạn."""
        run(
            conn,
            "UPDATE requests SET state='expired' WHERE state='pending' AND type IN ('more_time','extra_time') AND ts<?",
            (vn_midnight(),),
        )

    def child_history(items: list[dict]) -> list[dict]:
        """Nhật ký cho trẻ (NT5): ai, lúc nào, đổi gì, cũ -> mới. Không kèm IP (docs/PRIVACY.md).

        Chỉ gửi các trường đã đổi của 20 mục mới nhất để gói tin tới tray luôn nhỏ.
        """
        def hours(slots):
            return sum(day.count("1") for day in slots) / 2

        result = []
        for a in items[:20]:
            old, new = a["old"] or {}, a["new"] or {}
            entry = {"id": a["id"], "actor": a["actor"], "ts": a["ts"], "action": a["action"], "old": {}, "new": {}}
            if a["action"] == "policy":
                for k in new:
                    if k in ("id", "version", "author", "set_by") or old.get(k) == new[k]:
                        continue
                    if k == "slots":
                        entry["old"][k], entry["new"][k] = hours(old.get(k, [])), hours(new[k])
                    elif k == "category_actions":
                        before = old.get(k, {})
                        changed = [c for c in new[k] if before.get(c) != new[k][c]]
                        entry["old"][k] = {c: before.get(c) for c in changed}
                        entry["new"][k] = {c: new[k][c] for c in changed}
                    else:
                        entry["old"][k], entry["new"][k] = old.get(k), new[k]
            elif a["action"] == "respond":
                entry["new"] = {k: new.get(k) for k in ("approved", "response", "type", "subject")}
            result.append(entry)
        return result

    def usage_series(conn, child_id: str) -> tuple[list[dict], list[dict]]:
        """Tổng thời lượng dùng ứng dụng: 7 ngày gần nhất và 4 tuần gần nhất (tuần bắt đầu thứ Hai)."""
        today = datetime.now(VN_TZ).date()
        monday = today - timedelta(days=today.weekday())
        by_day = {today - timedelta(days=i): 0.0 for i in range(6, -1, -1)}
        by_week = {monday - timedelta(weeks=i): 0.0 for i in range(3, -1, -1)}
        first = min(min(by_day), min(by_week))
        start = datetime(first.year, first.month, first.day, tzinfo=VN_TZ).timestamp()
        for e in rows(
            conn,
            "SELECT e.ts, e.duration_sec FROM events e JOIN devices d ON d.id = e.device_id "
            "WHERE d.child_id=? AND e.type='app_stop' AND e.ts>=?",
            (child_id, start),
        ):
            day = datetime.fromtimestamp(e["ts"], VN_TZ).date()
            week = day - timedelta(days=day.weekday())
            if day in by_day:
                by_day[day] += e["duration_sec"]
            if week in by_week:
                by_week[week] += e["duration_sec"]
        return (
            [{"date": k.isoformat(), "seconds": round(v)} for k, v in by_day.items()],
            [{"week_start": k.isoformat(), "seconds": round(v)} for k, v in by_week.items()],
        )

    def report(conn, child_id: str, days: int) -> dict:
        # days=1 là "Hôm nay" (từ 0 giờ, giờ Việt Nam), days=7 là hôm nay và 6 ngày trước
        since = vn_midnight() - (days - 1) * DAY
        expire_requests(conn)
        ev = rows(
            conn,
            "SELECT e.* FROM events e JOIN devices d ON d.id = e.device_id "
            "WHERE d.child_id=? AND e.ts>=?",
            (child_id, since),
        )
        apps: dict[str, int] = defaultdict(int)
        domains: dict[str, int] = defaultdict(int)
        blocked = 0
        for e in ev:
            if e["type"] in ("app_stop", "app_start"):
                apps[e["subject"]] += int(e["duration_sec"] or 0)
            elif e["type"] == "domain_query":
                domains[e["subject"]] += 1
            elif e["type"] in ("blocked_domain", "blocked_app"):
                blocked += 1
        reqs = rows(
            conn,
            "SELECT r.* FROM requests r JOIN devices d ON d.id = r.device_id "
            "WHERE d.child_id=? AND r.ts>=? ORDER BY (r.state='pending') DESC, r.ts DESC LIMIT 100",
            (child_id, since),
        )
        by_day, by_week = usage_series(conn, child_id)
        return {
            "days": days,
            "usage_by_day": by_day,
            "usage_by_week": by_week,
            "blocked": blocked,
            "apps": [
                {"subject": k, "seconds": v}
                for k, v in sorted(apps.items(), key=lambda x: x[1], reverse=True)[:10]
            ],
            "domains": [
                {"subject": k, "count": v}
                for k, v in sorted(domains.items(), key=lambda x: x[1], reverse=True)[:10]
            ],
            "requests": reqs,
        }

    def upload(kind: str, body: dict, req: Request) -> dict:
        with db.transaction() as conn:
            d = bearer(req, conn)
            gen = body.get("generation", d["generation"])
            if gen != d["generation"]:
                fail(409, "Generation mismatch")
            items = body.get("items")
            if not isinstance(items, list) or len(items) > 100:
                fail(422, "Invalid batch")
            accepted = []
            allowed_event_keys = {"ts", "device_id", "child_id", "type", "subject", "duration_sec", "policy_id"}
            for item in items:
                key = item.get("id") or item.get("idempotency_key")
                data = item.get("data")
                if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", key):
                    fail(422, "Invalid item id")
                if not isinstance(data, dict):
                    fail(422, "Invalid item data")
                if kind == "events":
                    if set(data) - allowed_event_keys:
                        fail(422, "Unexpected event field")
                    ev_type = clean(data.get("type"), 40)
                    subj = app_or_domain(data.get("subject", ""), allow_empty=ev_type in SUBJECTLESS_EVENTS)
                    dur = float(data.get("duration_sec", 0) or 0)
                    ts = _parse_ts(data.get("ts"))
                    pol_id = clean(data.get("policy_id", ""), 64, allow_empty=True)
                    cur = run(
                        conn,
                        "INSERT OR IGNORE INTO events(id,device_id,ts,type,subject,duration_sec,policy_id) "
                        "VALUES(?,?,?,?,?,?,?)",
                        (key, d["id"], ts, ev_type, subj, max(0.0, dur), pol_id),
                    )
                    if cur.rowcount or one(conn, "SELECT id FROM events WHERE id=?", (key,)):
                        accepted.append(key)
                elif kind == "requests":
                    req_type = clean(data.get("type", "more_time"), 40)
                    req_type = REQUEST_ALIASES.get(req_type, req_type)
                    subj = app_or_domain(data.get("subject") or "", allow_empty=True)
                    ts = _parse_ts(data.get("ts"))
                    # Mỗi loại chỉ có một yêu cầu đang chờ (báo chặn nhầm: tính theo từng trang, ứng dụng).
                    # Gửi trùng thì gộp vào yêu cầu cũ, và vẫn xác nhận để Agent bỏ khỏi hàng đợi.
                    expire_requests(conn)
                    if one(
                        conn,
                        "SELECT id FROM requests WHERE device_id=? AND type=? AND subject=? AND state='pending'",
                        (d["id"], req_type, subj),
                    ):
                        accepted.append(key)
                        continue
                    cur = run(
                        conn,
                        "INSERT OR IGNORE INTO requests(id,device_id,ts,type,subject,response,state) "
                        "VALUES(?,?,?,?,?,?,?)",
                        (key, d["id"], ts, req_type, subj, "", "pending"),
                    )
                    if cur.rowcount or one(conn, "SELECT id FROM requests WHERE id=?", (key,)):
                        accepted.append(key)
            return {"accepted_ids": accepted}

    app = FastAPI(title="OpenGuard Kids API", version="1.0.0")
    app.state.db = db
    app.state.vault = vault

    @app.middleware("http")
    async def rate_limit_and_headers(req: Request, call_next):
        ip = req.client.host if req.client else "unknown"
        now = time.time()
        q = buckets[ip]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= 180:
            return JSONResponse({"detail": "Rate limit exceeded"}, status_code=429)
        q.append(now)
        response = await call_next(req)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.get("/health")
    def health():
        return {"status": "ok", "time": time.time()}

    # Gắn toàn bộ router từ server/routes/
    app.include_router(auth_routes.build_router(db, parent, clean, fail, audit))
    app.include_router(
        enroll_routes.build_router(db, vault, parent, owned, audit, clean, fail, uid, dumps, prune, initial_policy)
    )
    app.include_router(
        policy_routes.build_router(db, vault, host, parent, owned, bearer, audit, clean, subject, app_or_domain, fail, dumps)
    )
    app.include_router(
        heartbeat_routes.build_router(db, bearer, fail, prune, report, history, child_history, pending)
    )
    app.include_router(events_routes.build_router(upload))
    app.include_router(
        requests_routes.build_router(
            db, parent, device_for, audit, clean, fail, command, upload, dumps, expire_requests
        )
    )
    app.include_router(
        commands_routes.build_router(db, parent, owned, device_for, bearer, agent, audit, fail, command, pending)
    )
    app.include_router(reports_routes.build_router(db, parent, owned, fail, prune, report))
    app.include_router(audit_routes.build_router(db, parent, owned, history))

    # Giao diện Dashboard phụ huynh
    if DASHBOARD_DIR.exists():
        static_dir = DASHBOARD_DIR / "parent"
        if static_dir.exists():
            app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

        @app.get("/")
        def index():
            idx = DASHBOARD_DIR / "parent" / "index.html"
            if idx.exists():
                return FileResponse(idx)
            return JSONResponse({"service": "OpenGuard Kids API"})

    return app


def seed_demo_parent(db_path: str | Path, username: str, password: str, role: str = "parent"):
    db = Database(Path(db_path))
    with db.transaction() as conn:
        if not one(conn, "SELECT id FROM parents WHERE username=?", (username.lower(),)):
            run(
                conn,
                "INSERT INTO parents(id,username,password,role) VALUES(?,?,?,?)",
                (uid(), username.lower(), password_hash(password), role),
            )