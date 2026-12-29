"""API heartbeat của OpenGuard Kids."""
import json
import time
from fastapi import APIRouter, Request

from ..models import one, run

DAY = 86400


def build_router(db, bearer, audit, fail, prune, report, history, child_history, pending):
    router = APIRouter()

    @router.post("/heartbeat")
    def heartbeat(body: dict, req: Request):
        with db.transaction() as conn:
            d = bearer(req, conn)
            if body.get("device_id") != d["id"]:
                fail(403, "Device mismatch")
            used = body.get("used_seconds", 0)
            if not isinstance(used, (int, float)) or not 0 <= used <= 2 * DAY:
                fail(422, "Invalid usage")
            skew = body.get("clock_skew_seconds", 0)
            if type(skew) is not int:
                fail(422, "Invalid clock skew")
            if abs(skew) > 120:
                audit(conn, d["child_id"], "device", req, "clock_skew", after={"seconds": skew, "device_id": d["id"]})
            # Máy ngoại tuyến có thể gửi số giây cũ trước khi nhận lệnh xóa.
            # Ghi seen trước rồi đọc lại generation trong cùng giao dịch ghi.
            run(conn, "UPDATE devices SET seen=? WHERE id=?", (time.time(), d["id"]))
            generation = one(conn, "SELECT generation FROM devices WHERE id=?", (d["id"],))["generation"]
            commands = pending(conn, d)
            if "generation" in body:
                current = type(body["generation"]) is int and body["generation"] == generation
            else:
                # Agent cũ không gửi generation. Chờ xác nhận xóa trước khi nhận số giây.
                current = not any(cmd["type"] == "erase" for cmd in commands)
            if current:
                run(conn, "UPDATE devices SET used=? WHERE id=?", (used, d["id"]))
            prune(conn)
            child = one(conn, "SELECT policy FROM children WHERE id=?", (d["child_id"],))
            today = report(conn, d["child_id"], 1)
            week = report(conn, d["child_id"], 7)
            h = history(conn, d["child_id"])
            return {
                "server_time": time.time(),
                "policy_version": json.loads(child["policy"])["version"],
                "generation": generation,
                "commands": commands,
                "child_view": {
                    "summary": f"Hôm nay: {today['blocked']} lần chặn; tuần: {week['blocked']} lần chặn.",
                    "daily": today,
                    "weekly": week,
                    "audit": child_history(h),
                    "policy": json.loads(child["policy"]),
                    "responses": [r["response"] for r in week["requests"] if r["response"]],
                    "history": [f"{a['actor']}: {a['action']}" for a in h[:10]],
                },
            }

    return router
