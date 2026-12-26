"""API auth của OpenGuard Kids."""
import secrets
import time
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ..models import one, rows, run
from ..security import digest, password_match, token


def check_password(conn, name, password, ip, fail):
    """Tài khoản khớp mật khẩu, hoặc None. Sai 5 lần thì khóa 15 phút (theo tài khoản và theo IP)."""
    if not isinstance(password, str) or len(password) > 256:
        fail(422, "Invalid password")
    keys = ("account:" + name, "ip:" + ip)
    now = time.time()
    attempts = [one(conn, "SELECT * FROM attempts WHERE key=?", (k,)) for k in keys]
    if any(a and a["failures"] >= 5 and a["until"] > now for a in attempts):
        fail(429, "Try again in 15 minutes")
    p = one(conn, "SELECT * FROM parents WHERE username=?", (name,))
    if p is not None and password_match(password, p["password"]):
        run(conn, "DELETE FROM attempts WHERE key=?", (keys[0],))
        return p
    for k, a in zip(keys, attempts):
        n = a["failures"] + 1 if a and a["until"] > now else 1
        run(conn, "INSERT OR REPLACE INTO attempts VALUES(?,?,?)", (k, n, now + 900))
    return None


def build_router(db, parent, clean, fail, audit):
    router = APIRouter()

    @router.post("/auth/login")
    def login(body: dict, req: Request):
        name = clean(body.get("username"), 80).lower()
        ip = req.client.host if req.client else "unknown"
        with db.transaction() as conn:
            p = check_password(conn, name, body.get("password"), ip, fail)
            if p:
                raw, csrf = token(), token()
                run(conn, "INSERT INTO sessions VALUES(?,?,?,?)", (digest(raw), p["id"], csrf, time.time() + 12 * 3600))
                role = p["role"]
        if not p:   # báo lỗi sau khi đã lưu số lần sai
            fail(401, "Invalid credentials")
        response = JSONResponse({"csrf": csrf, "username": name, "role": role})
        response.set_cookie("ogk_session", raw, httponly=True, secure=True, samesite="lax", max_age=43200)
        return response

    @router.get("/auth/me")
    def me(req: Request):
        with db.transaction() as conn:
            p = parent(req, conn)
            return {"username": p["username"], "csrf": p["csrf"], "role": p["role"]}

    @router.post("/auth/logout")
    def logout(req: Request):
        with db.transaction() as conn:
            p = parent(req, conn, write=False)
            if not secrets.compare_digest(req.headers.get("X-CSRF-Token", ""), p["csrf"]):
                fail(403, "CSRF denied")
            run(conn, "DELETE FROM sessions WHERE token=?", (p["token"],))
        response = JSONResponse({"ok": True})
        response.delete_cookie("ogk_session", secure=True, httponly=True, samesite="lax")
        return response

    @router.get("/admin/users")
    def admin_users(req: Request):
        with db.transaction() as conn:
            parent(req, conn, write=False, roles=("admin",))
            return rows(conn, "SELECT id, username, role FROM parents ORDER BY username")

    @router.post("/device/uninstall")
    def uninstall(body: dict, req: Request):
        """Gỡ hợp pháp: đúng máy đã ghép, và đúng mật khẩu của phụ huynh quản lý trẻ này."""
        name = clean(body.get("username"), 80).lower()
        device_id, refresh_token = clean(body.get("device_id"), 64), clean(body.get("refresh_token"), 128)
        ip = req.client.host if req.client else "unknown"
        with db.transaction() as conn:
            d = one(conn, "SELECT d.*, c.parent_id FROM devices d JOIN children c ON c.id=d.child_id WHERE d.id=?", (device_id,))
            if d and d["revoked"]:
                fail(410, "Device already revoked")   # phụ huynh đã thu hồi trên dashboard
            if not d or not secrets.compare_digest(d["refresh"], digest(refresh_token)):
                fail(404, "Device not found")
            p = check_password(conn, name, body.get("password"), ip, fail)
            allowed = p is not None and (p["role"] == "admin" or (p["role"] == "parent" and p["id"] == d["parent_id"]))
            if allowed:
                run(conn, "UPDATE devices SET revoked=1,access=NULL,refresh='' WHERE id=?", (device_id,))
                audit(conn, d["child_id"], p["username"], req, "uninstall", after={"device_id": device_id})
        if not allowed:
            fail(401, "Invalid credentials")
        return {"ok": True}

    @router.post("/auth/refresh")
    def refresh(body: dict):
        with db.transaction() as conn:
            d = one(
                conn,
                "SELECT * FROM devices WHERE id=? AND refresh=? AND revoked=0",
                (body.get("device_id"), digest(clean(body.get("refresh_token"), 128))),
            )
            if not d:
                fail(401, "Invalid refresh token")
            access = token()
            run(conn, "UPDATE devices SET access=?,expires=? WHERE id=?", (digest(access), time.time() + 900, d["id"]))
            return {"access_token": access, "expires_in": 900}

    return router