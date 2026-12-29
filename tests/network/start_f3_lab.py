"""F3 thủ công trên https://localhost:8445. Chỉ dùng dữ liệu tổng hợp.

Đặt OGK_F3_PASSWORD cho riêng tiến trình thử. Dùng chứng chỉ localhost của
.lab-tls. Trong thư mục tạm in ra lúc chạy, tạo tệp reconnect sau khi xóa
để nối lại B, hoặc stop để dừng sớm. Tự dừng sau hai giờ.
"""
from contextlib import ExitStack
from datetime import datetime
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import ssl
import tempfile
import threading
import time
import uuid

import httpx
import uvicorn

from measure_agent_commands import ROOT, Agent, Remote, create_app, one, password_hash, run

TLS = ROOT / ".lab-tls"
CERT = TLS / "server.pem"
BASE = "https://localhost:8445"


def seed(stack, folder, parent, child, name, seconds, app, domain):
    code = parent.post(f"/parent/children/{child}/pair", json={}).raise_for_status().json()["code"]
    identity = Remote(BASE, CERT).call("/enroll", {"code": code, "fingerprint": secrets.token_hex(32)})
    path = folder / name
    path.mkdir()
    shutil.copyfile(CERT, path / "server.pem")
    agent = Agent(path, dict(server=BASE, **identity))
    stack.callback(agent.cache.db.close)
    packet = {"idle": 0, "locked": False}
    if name == "A":
        packet.update(request="more_time", request_id=uuid.uuid4().hex)
    agent.desktop(packet)
    agent.heartbeat()
    with agent.cache.transaction():
        policy = agent._effective_policy_dict()[0]
        agent.cache.put("usage", dict(agent.cache.get("usage"), used=seconds))
        agent.event("app_stop", policy, app, seconds)
        agent.event("domain_query", policy, domain)
    agent.heartbeat()
    agent.heartbeat()
    if agent.cache.batch():
        raise RuntimeError("Chưa đồng bộ xong dữ liệu mẫu")
    if name == "B":
        with agent.cache.transaction():
            agent.event("app_stop", policy, "queued.exe", 12)
    return agent


def snapshot(db, agent):
    device = agent.config["device_id"]
    with db.transaction() as conn:
        row = one(conn, """
            SELECT generation, used, seen,
              (SELECT count(*) FROM events WHERE device_id=d.id) AS events,
              (SELECT count(*) FROM requests WHERE device_id=d.id) AS requests,
              (SELECT max(ack) FROM commands WHERE device_id=d.id) AS ack,
              (SELECT count(*) FROM audit WHERE action='erase_child') AS erases
            FROM devices d WHERE id=?""", (device,))
    with agent.cache.lock:
        return dict(device=device[:8], online=time.time() - row.pop("seen") < 120,
                    wss=agent.command_online.is_set(), **row,
                    local_generation=agent.cache.get("generation", 0),
                    local_used=agent.cache.get("usage", {}).get("used", 0),
                    queue=len(agent.cache.batch()), policy=bool(agent.cache.get("policy")))


def observe(folder, db, a, b):
    last = None
    connected = False
    deadline, next_tick = time.monotonic() + 7200, time.monotonic() + 10

    def record(stage):
        nonlocal last
        current = {"A": snapshot(db, a), "B": snapshot(db, b)}
        if stage != "poll" or last != current:
            print(datetime.now().astimezone().isoformat(timespec="milliseconds"), stage,
                  json.dumps(current), flush=True)
            last = current

    record("ready")
    while time.monotonic() < deadline and not (folder / "stop").exists():
        record("poll")
        if not connected and (folder / "reconnect").exists() and last["B"]["erases"]:
            b.heartbeat()
            record("first_https_B")
            b.heartbeat()
            record("second_https_B")
            connected = True
        if time.monotonic() >= next_tick:
            a.heartbeat()
            if connected:
                b.heartbeat()
            next_tick = time.monotonic() + 10
        time.sleep(.5)
    record("stop")


def main():
    password = os.environ.pop("OGK_F3_PASSWORD")
    if not password:
        raise ValueError("Thiếu mật khẩu thử")
    with ExitStack() as stack:
        sockets = []
        for family, host in [(socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")]:
            sock = stack.enter_context(socket.socket(family))
            if family == socket.AF_INET6:
                sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
            sock.bind((host, 8445))
            sock.listen(32)
            sockets.append(sock)
        folder = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=TLS, prefix="f3-")))
        print("F3", folder.name, flush=True)
        app = create_app(folder / "lab.sqlite", secrets.token_hex(32), host="localhost")
        db = app.state.db
        stack.callback(db.engine.dispose)
        with db.transaction() as conn:
            run(conn, "INSERT INTO parents(id,username,password) VALUES(?,?,?)",
                ("parent", "f3_lab", password_hash(password)))
        server = uvicorn.Server(uvicorn.Config(
            app, ssl_certfile=str(CERT), ssl_keyfile=str(TLS / "server.key"),
            access_log=False, log_level="warning"))
        worker = threading.Thread(target=server.run, kwargs={"sockets": sockets}, daemon=True)
        worker.start()
        stack.callback(worker.join, 8)
        stack.callback(setattr, server, "should_exit", True)
        for _ in range(100):
            if server.started:
                break
            time.sleep(.05)
        if not server.started:
            raise TimeoutError("HTTPS startup")
        context = ssl.create_default_context(cafile=str(CERT))
        context.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
        with httpx.Client(base_url=BASE, verify=context, trust_env=False, timeout=10) as parent:
            if 'id="erase-child"' not in parent.get("/").raise_for_status().text:
                raise RuntimeError("Thiếu giao diện phụ huynh")
            login = parent.post("/auth/login", json={"username": "f3_lab", "password": password})
            parent.headers["X-CSRF-Token"] = login.raise_for_status().json()["csrf"]
            child = parent.post("/parent/children", json={"name": "F3-Test"}).raise_for_status().json()["id"]
            a = seed(stack, folder, parent, child, "A", 720, "study.exe", "school.test")
            b = seed(stack, folder, parent, child, "B", 420, "paint.exe", "library.test")
            report = parent.get(f"/parent/children/{child}/report?days=1").raise_for_status().json()
            if ([x["seconds"] for x in report["apps"]] != [720, 420]
                    or len(report["domains"]) != 2 or len(report["requests"]) != 1):
                raise RuntimeError("Báo cáo ban đầu chưa khớp")
            print("report", report["apps"], report["domains"], flush=True)
            parent.post("/auth/logout", json={}).raise_for_status()
        commands = threading.Thread(target=a.command_loop, daemon=True)
        commands.start()
        stack.callback(commands.join, 6)
        stack.callback(a.stop.set)
        if not a.command_online.wait(10):
            raise TimeoutError("WSS startup")
        observe(folder, db, a, b)


if __name__ == "__main__":
    main()
