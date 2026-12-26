"""API auth của OpenGuard Kids."""
import secrets
import time
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ..models import one, rows, run
from ..security import digest, password_match, token


def build_router(db, parent, clean, fail):
    router = APIRouter()

    @router.post("/auth/login")
    def login(body: dict, req: Request):
        name = clean(body.get("username"), 80).lower()
        pw = body.get("password")
        if not isinstance(pw, str) or len(pw) > 256:
            fail(422, "Invalid password")
        ip = req.client.host if req.client else "unknown"
        keys = ("account:" + name, "ip:" + ip)
        now = time.time()
        with db.transaction() as conn:
            attempts = [one(conn, "SELECT * FROM attempts WHERE key=?", (k,)) for k in keys]
            if any(a and a["failures"] >= 5 and a["until"] > now for a in attempts):
                fail(429, "Try again in 15 minutes")
            p = one(conn, "SELECT * FROM parents WHERE username=?", (name,))
            good = p is not None and password_match(pw, p["password"])
            if not good:
                for k, a in zip(keys, attempts):
                    n = a["failures"] + 1 if a and a["until"] > now else 1
                    run(conn, "INSERT OR REPLACE INTO attempts VALUES(?,?,?)", (k, n, now + 900))
            else:
                run(conn, "DELETE FROM attempts WHERE key=?", (keys[0],))
                raw, csrf = token(), token()
                run(conn, "INSERT INTO sessions VALUES(?,?,?,?)", (digest(raw), p["id"], csrf, now + 12 * 3600))
                role = p["role"]
        if not good:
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