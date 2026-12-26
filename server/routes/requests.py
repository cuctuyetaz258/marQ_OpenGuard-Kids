"""API requests của OpenGuard Kids."""
import json

from fastapi import APIRouter, Request

from ..models import one, run

MAX_LIST = 200  # cùng giới hạn với routes/policy.py


def unblock(policy: dict, subject: str) -> dict:
    """Chính sách mới sau khi mở chặn ``subject``: bỏ khỏi danh sách chặn, thêm vào danh sách cho phép."""
    kind = "apps" if subject.endswith(".exe") else "domains"
    blocked, allowed = "blocked_" + kind, "allowed_" + kind

    def matches(item):
        name = (item if isinstance(item, str) else item.get("name", "")).lower().rstrip(".")
        return name == subject or (kind == "domains" and name.endswith("." + subject))

    new = dict(policy)
    new[blocked] = [x for x in policy[blocked] if not matches(x)]
    new[allowed] = policy[allowed] if any(matches(x) for x in policy[allowed]) else [*policy[allowed], subject]
    return new


def build_router(db, parent, device_for, audit, clean, fail, command, upload, dumps, expire_requests):
    router = APIRouter()

    @router.post("/requests")
    def requests_upload(body: dict, req: Request):
        return upload("requests", body, req)

    @router.post("/parent/requests/{request_id}/respond")
    def respond(request_id: str, body: dict, req: Request):
        approved = body.get("approved")
        if type(approved) is not bool:
            fail(422, "approved must be boolean")
        answer = clean(body.get("response") or "", 250, True)  # lý do không bắt buộc
        with db.transaction() as conn:
            expire_requests(conn)
        with db.transaction() as conn:
            p = parent(req, conn, True)
            r = one(conn, "SELECT * FROM requests WHERE id=?", (request_id,))
            if not r:
                fail(404, "Request not found")
            d = device_for(conn, p, r["device_id"])
            state = "approved" if approved else "denied"
            if (
                run(
                    conn,
                    "UPDATE requests SET state=?,response=? WHERE id=? AND state='pending'",
                    (state, answer, request_id),
                ).rowcount
                != 1
            ):
                fail(409, "Yêu cầu này đã được trả lời hoặc đã hết hạn")
            audit(
                conn,
                d["child_id"],
                p["username"],
                req,
                "respond",
                after={"type": r["type"], "subject": r["subject"], "approved": approved, "response": answer},
            )
            if approved and r["type"] in ("more_time", "extra_time"):
                command(conn, d, "add_time")
            if approved and r["type"] == "wrong_block" and r["subject"]:
                old = json.loads(one(conn, "SELECT policy FROM children WHERE id=?", (d["child_id"],))["policy"])
                new = unblock(old, r["subject"])
                if any(len(new[k]) > MAX_LIST for k in ("allowed_apps", "allowed_domains")):
                    fail(422, "Danh sách cho phép đã đầy")
                if new != old:
                    new.update(version=old["version"] + 1, author=p["username"], set_by=p["username"])
                    run(conn, "UPDATE children SET policy=? WHERE id=?", (dumps(new), d["child_id"]))
                    audit(conn, d["child_id"], p["username"], req, "policy", old, new)
            return {"ok": True, "state": state}

    return router
