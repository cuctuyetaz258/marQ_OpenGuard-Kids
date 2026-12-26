"""API requests của OpenGuard Kids."""
from fastapi import APIRouter, Request

from ..models import one, run


def build_router(db, parent, device_for, audit, clean, fail, command, upload):
    router = APIRouter()

    @router.post("/requests")
    def requests_upload(body: dict, req: Request):
        return upload("requests", body, req)

    @router.post("/parent/requests/{request_id}/respond")
    def respond(request_id: str, body: dict, req: Request):
        with db.transaction() as conn:
            p = parent(req, conn, True)
            r = one(conn, "SELECT * FROM requests WHERE id=?", (request_id,))
            if not r:
                fail(404, "Request not found")
            d = device_for(conn, p, r["device_id"])
            if r["state"] != "pending":
                fail(409, "Already resolved")
            approved = body.get("approved")
            if type(approved) is not bool:
                fail(422, "approved must be boolean")
            answer = clean(body.get("response") or "", 250, True)  # lý do không bắt buộc
            if (
                run(
                    conn,
                    "UPDATE requests SET state=?,response=? WHERE id=? AND state='pending'",
                    ("approved" if approved else "denied", answer, request_id),
                ).rowcount
                != 1
            ):
                fail(409, "Already resolved")
            if approved and r["type"] in ("more_time", "extra_time"):
                command(conn, d, "add_time")
            audit(
                conn,
                d["child_id"],
                p["username"],
                req,
                "respond",
                after={"request_id": request_id, "approved": approved, "response": answer},
            )
            return {"ok": True}

    return router