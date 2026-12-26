"""API enroll của OpenGuard Kids."""
import json
import re
import secrets
import time
from fastapi import APIRouter, Request

from ..models import one, rows, run
from ..security import digest, token


def build_router(db, vault, parent, owned, audit, clean, fail, uid, dumps, prune, initial_policy):
    router = APIRouter()

    @router.get("/parent/children")
    def children(req: Request):
        with db.transaction() as conn:
            p = parent(req, conn)
            prune(conn)
            result = rows(conn, "SELECT id,name,policy FROM children WHERE parent_id=?", (p["parent_id"],))
            for c in result:
                c["policy"] = json.loads(c["policy"])
                c["devices"] = rows(conn, "SELECT id,seen,used,revoked FROM devices WHERE child_id=?", (c["id"],))
            return result

    @router.post("/parent/children")
    def create_child(body: dict, req: Request):
        with db.transaction() as conn:
            p = parent(req, conn, True)
            child_id = uid()
            name = clean(body.get("name"), 80)
            policy = initial_policy(child_id, p["username"])
            run(conn, "INSERT INTO children VALUES(?,?,?,?)", (child_id, p["parent_id"], name, dumps(policy)))
            audit(conn, child_id, p["username"], req, "create_child", after={"name": name})
            return {"id": child_id}

    @router.post("/parent/children/{child_id}/pair")
    def pair(child_id: str, req: Request):
        with db.transaction() as conn:
            p = parent(req, conn, True)
            owned(conn, p, child_id)
            code = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(8))
            run(conn, "INSERT INTO codes VALUES(?,?,?)", (digest(code), child_id, time.time() + 600))
            audit(conn, child_id, p["username"], req, "create_pairing")
            return {"code": code, "expires_in": 600}

    @router.post("/enroll")
    def enroll(body: dict, req: Request):
        code = clean(body.get("code"), 8).upper()
        fingerprint = clean(body.get("fingerprint"), 64)
        if not re.fullmatch("[0-9a-f]{64}", fingerprint):
            fail(422, "Invalid fingerprint")
        with db.transaction() as conn:
            row = one(conn, "SELECT * FROM codes WHERE code=? AND expires>?", (digest(code), time.time()))
            if not row:
                fail(401, "Invalid pairing code")
            if one(conn, "SELECT id FROM devices WHERE fingerprint=?", (fingerprint,)):
                fail(409, "Already paired")
            if run(conn, "DELETE FROM codes WHERE code=?", (digest(code),)).rowcount != 1:
                fail(409, "Code already used")
            device_id, refresh, key = uid(), token(), secrets.token_hex(32)
            run(
                conn,
                "INSERT INTO devices(id,child_id,fingerprint,key,refresh) VALUES(?,?,?,?,?)",
                (device_id, row["child_id"], fingerprint, vault.encrypt(key, device_id), digest(refresh)),
            )
            audit(conn, row["child_id"], "device", req, "enroll", after={"device_id": device_id})
            return {"device_id": device_id, "child_id": row["child_id"], "refresh_token": refresh, "hmac_key": key}

    return router