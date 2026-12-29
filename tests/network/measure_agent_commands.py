"""F4/M4.4 trên loopback. Không chạy service, mở khay hoặc khóa Windows.

Chạy từ thư mục dự án với đường dẫn CSV mới làm đối số. Dữ liệu và chứng
chỉ thử nằm trong thư mục tạm. Tất cả các mốc dùng cùng đồng hồ đơn điệu.
"""
import argparse
import csv
from pathlib import Path
import socket
import ssl
import sys
import tempfile
import threading
import time

import httpx
import uvicorn

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "agent")]
from runtime import Agent
from server.lab_tls import generate
from server.main import create_app
from server.models import one, run
from server.security import password_hash
from sync import Remote


class MeasuredAgent(Agent):
    def apply_command(self, command):
        received = time.monotonic()  # WSS đã kiểm chữ ký
        super().apply_command(command)
        self.marks[command["id"]] = (received, time.monotonic())


def measure(parent, agent, db, output):
    """Đối chiếu thay đổi thật trong SQLite và quyết định gửi tới khay mô phỏng."""
    writer = csv.writer(output)
    writer.writerow(["sample", "command", "verified_s", "applied_s", "ack_observed_s",
                     "desktop_s", "lock_requested", "bonus_delta_s", "timeout"])
    endpoint = f"/parent/devices/{agent.config['device_id']}/command"
    packet = {"idle": 0, "locked": False}
    next_desktop = time.monotonic() + 1.5
    for sample in range(1, 31):
        for op in ("lock", "unlock", "add_time"):
            before = agent.cache.get("usage")["bonus"]
            start = time.monotonic()
            key = parent.post(endpoint, json={"type": op}).raise_for_status().json()["id"]
            ack = desktop = delta = lock = None
            while time.monotonic() - start < 5:
                if ack is None and key in agent.marks:
                    with db.transaction() as conn:
                        if one(conn, "SELECT ack FROM commands WHERE id=?", (key,))["ack"]:
                            ack = time.monotonic()
                if time.monotonic() >= next_desktop:
                    reply = agent.desktop(packet)
                    next_desktop = time.monotonic() + 1.5
                    lock = reply["lock"]
                    delta = agent.cache.get("usage")["bonus"] - before
                    if key in agent.marks and lock == (op == "lock") and delta == (900 if op == "add_time" else 0):
                        desktop = time.monotonic()
                if ack and desktop:
                    break
                time.sleep(.01)
            marks = (*agent.marks.get(key, (None, None)), ack, desktop)
            timeout = any(t is None or t - start >= 5 for t in marks)
            writer.writerow([sample, op, *("" if t is None else f"{t-start:.6f}" for t in marks),
                             lock, delta, int(timeout)])
            output.flush()
            if timeout:
                raise TimeoutError(f"{sample}: {op} exceeded 5 s, stopped to keep subsequent samples independent")


def run_lab(folder, sock, output, *, scenario=measure):
    host = "127.0.0.1"
    pem, key = generate(folder, host)
    app = create_app(folder / "lab.sqlite", "ab" * 32)
    with app.state.db.transaction() as conn:
        run(conn, "INSERT INTO parents(id,username,password) VALUES(?,?,?)",
            ("parent", "lab", password_hash("synthetic-lab-only")))
    sock.bind((host, 0))
    sock.listen(32)
    base = f"https://{host}:{sock.getsockname()[1]}"
    config = uvicorn.Config(app, ssl_certfile=str(pem), ssl_keyfile=str(key), log_level="warning")
    server = uvicorn.Server(config)
    worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    worker.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(.05)
        if not server.started:
            raise TimeoutError("HTTPS server startup")
        with httpx.Client(base_url=base, verify=ssl.create_default_context(cafile=str(pem)), trust_env=False) as parent:
            login = parent.post("/auth/login", json={"username": "lab", "password": "synthetic-lab-only"})
            parent.headers["X-CSRF-Token"] = login.raise_for_status().json()["csrf"]
            child = parent.post("/parent/children", json={"name": "Lab"}).raise_for_status().json()["id"]
            code = parent.post(f"/parent/children/{child}/pair", json={}).raise_for_status().json()["code"]
            identity = Remote(base, pem).call("/enroll", {"code": code, "fingerprint": "a" * 64})
            agent = MeasuredAgent(folder, dict(server=base, **identity))
            agent.marks = {}
            commands = threading.Thread(target=agent.command_loop, daemon=True)
            try:
                agent.desktop({"idle": 0, "locked": False})
                agent.heartbeat()
                commands.start()
                if not agent.command_online.wait(10):
                    raise TimeoutError("WSS startup")
                scenario(parent, agent, app.state.db, output)
            finally:
                agent.stop.set()
                if commands.is_alive():
                    commands.join(timeout=6)
                agent.cache.db.close()
    finally:
        server.should_exit = True
        worker.join(timeout=7)
        app.state.db.engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock, args.output.open("x", newline="") as output:
        run_lab(Path(tmp), sock, output)
