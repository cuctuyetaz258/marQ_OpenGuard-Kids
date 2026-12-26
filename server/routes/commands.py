"""API commands của OpenGuard Kids."""
import asyncio
from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect

from ..models import rows, run


def build_router(db, parent, owned, device_for, bearer, agent, audit, fail, command, pending):
    router = APIRouter()

    @router.post("/parent/children/{child_id}/erase")
    def erase_child(child_id: str, req: Request):
        with db.transaction() as conn:
            p = parent(req, conn, True)
            owned(conn, p, child_id)
            devs = rows(conn, "SELECT * FROM devices WHERE child_id=?", (child_id,))
            notified = 0
            for d in devs:
                for table in ("events", "requests", "commands"):
                    run(conn, f"DELETE FROM {table} WHERE device_id=?", (d["id"],))
                run(conn, "UPDATE devices SET generation=generation+1, used=0 WHERE id=?", (d["id"],))
                if not d["revoked"]:
                    d["generation"] += 1
                    command(conn, d, "erase")
                    notified += 1
            audit(conn, child_id, p["username"], req, "erase_child", after={"devices": len(devs)})
            return {"ok": True, "child_id": child_id, "devices_notified": notified}

    @router.post("/parent/devices/{device_id}/command")
    def send_command(device_id: str, body: dict, req: Request):
        op = body.get("type")
        if op not in ("lock", "unlock", "add_time", "erase", "revoke"):
            fail(422, "Invalid command")
        with db.transaction() as conn:
            p = parent(req, conn, True)
            d = device_for(conn, p, device_id)
            if d["revoked"]:
                fail(409, "Device revoked")
            if op == "erase":
                for table in ("events", "requests", "commands"):
                    run(conn, f"DELETE FROM {table} WHERE device_id=?", (device_id,))
                run(conn, "UPDATE devices SET generation=generation+1,used=0 WHERE id=?", (device_id,))
                d["generation"] += 1
            if op == "revoke":
                run(conn, "UPDATE devices SET revoked=1,access=NULL,refresh='' WHERE id=?", (device_id,))
                result = {"revoked": True}
            else:
                result = command(conn, d, op)
            audit(conn, d["child_id"], p["username"], req, op, after={"device_id": device_id})
            return result

    @router.post("/commands/ack")
    def acknowledge(body: dict, req: Request):
        with db.transaction() as conn:
            d = bearer(req, conn)
            run(conn, "UPDATE commands SET ack=1 WHERE id=? AND device_id=?", (body.get("ack"), d["id"]))
            return {"ok": True}

    @router.websocket("/commands")
    async def commands(ws: WebSocket):
        await ws.accept()
        try:
            auth = await asyncio.wait_for(ws.receive_json(), 5)
            access = auth.get("access_token", "")
            while True:
                with db.transaction() as conn:
                    d = agent(conn, access)
                    todo = pending(conn, d)
                for cmd in todo:
                    await ws.send_json(cmd)
                    ack = await asyncio.wait_for(ws.receive_json(), 5)
                    if ack.get("ack") != cmd["id"]:
                        raise ValueError("Invalid acknowledgment")
                    with db.transaction() as conn:
                        agent(conn, access)
                        run(conn, "UPDATE commands SET ack=1 WHERE id=? AND device_id=?", (cmd["id"], d["id"]))
                # Vừa chờ nhịp sau, vừa nghe kênh: agent ngắt thì receive báo ngay và vòng lặp dừng.
                # (Chỉ sleep thì kết nối đã đóng vẫn hỏi CSDL tới khi token hết hạn.)
                try:
                    await asyncio.wait_for(ws.receive_json(), 0.5)
                except asyncio.TimeoutError:
                    pass
        except (WebSocketDisconnect, asyncio.TimeoutError, ValueError, HTTPException):
            try:
                await ws.close(code=1008)
            except RuntimeError:
                pass

    return router