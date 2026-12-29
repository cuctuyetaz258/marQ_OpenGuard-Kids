"""F3 qua HTTPS/WSS trên 127.0.0.1, chỉ tạo và xóa dữ liệu giả trong lab tạm."""
import csv
from pathlib import Path
import socket
import sys
import tempfile
import time
import uuid

if __package__:
    from .measure_agent_commands import run_lab, one
else:
    from measure_agent_commands import run_lab, one
from sync import RemoteError


def check_erase(parent, agent, db, output):
    device, child = agent.config["device_id"], agent.config["child_id"]
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["stage", "generation", "ack", "events", "requests", "used_seconds",
                     "local_generation", "local_queue", "local_used_seconds"])

    def state():
        with db.transaction() as conn:
            return one(conn, """
                SELECT generation, (SELECT max(ack) FROM commands) AS ack,
                       (SELECT count(*) FROM events) AS events,
                       (SELECT count(*) FROM requests) AS requests, used
                FROM devices WHERE id=?""", (device,))

    def record(stage):
        row = state()
        values = tuple(row[k] for k in ("generation", "ack", "events", "requests", "used"))
        writer.writerow([stage, *values, agent.cache.get("generation", 0), len(agent.cache.batch()),
                         agent.cache.get("usage", {}).get("used", 0)])
        output.flush()
        return values

    def populate(seconds):
        agent.desktop({"idle": 0, "locked": False, "app": "study.exe",
                       "request": "more_time", "request_id": uuid.uuid4().hex})
        with agent.cache.transaction():
            agent.cache.put("usage", dict(agent.cache.get("usage"), used=seconds))
            agent.remember_block("lab.example", "test", "lab")
        agent.heartbeat()
        agent.heartbeat()
        assert agent.cache.get("child_view") and not agent.cache.batch()
        assert state()["events"] == state()["requests"] == 1
        assert state()["used"] == seconds
        # Lô chưa gửi vào lúc xóa. Giữ bản thử để kiểm tra phản hồi HTTP 409.
        with agent.cache.transaction():
            agent.event("app_stop", agent._effective_policy_dict()[0], "study.exe", 12)
        key, _, data = agent.cache.batch()[0]
        return {"generation": agent.cache.get("generation", 0), "items": [{"id": key, "data": data}]}

    def check_clean(generation, batch):
        assert agent.cache.get("generation") == generation and not agent.cache.batch()
        for key in ("usage", "child_view", "foreground", "last_block", "block", "block_at"):
            assert agent.cache.get(key) is None, key
        assert agent.cache.get("policy") and agent.cache.get("access")
        try:
            agent.remote.call("/events", batch, agent.cache.get("access")["value"])
        except RemoteError as exc:
            assert exc.status == 409
        else:
            raise AssertionError("Old generation was accepted")
        report = parent.get(f"/parent/children/{child}/report?days=7").raise_for_status().json()
        assert not any(report[k] for k in ("apps", "domains", "requests"))

    batch = populate(42)
    record("online_before")
    cmd = parent.post(f"/parent/devices/{device}/command", json={"type": "erase"}).raise_for_status().json()
    deadline = time.monotonic() + 8
    while not state()["ack"] and time.monotonic() < deadline:
        time.sleep(.05)
    assert cmd["id"] in agent.marks
    assert record("wss_ack") == (1, 1, 0, 0, 0)
    check_clean(1, batch)

    # Ngắt WSS của duy nhất Agent thử. Không có vòng heartbeat tự động trong lab này.
    agent.stop.set()
    deadline = time.monotonic() + 5
    while agent.command_online.is_set() and time.monotonic() < deadline:
        time.sleep(.05)
    assert not agent.command_online.is_set()
    batch = populate(73)
    record("before_disconnect")
    reply = parent.post(f"/parent/children/{child}/erase", json={}).raise_for_status().json()
    assert reply["devices_notified"] == 1
    assert record("awaiting_reconnect") == (2, 0, 0, 0, 0)
    assert agent.cache.get("generation") == 1 and len(agent.cache.batch()) == 1
    agent.heartbeat()
    after = record("first_https_ack")
    check_clean(2, batch)
    agent.heartbeat()
    assert record("second_heartbeat") == (2, 1, 0, 0, 0)
    assert after == (2, 1, 0, 0, 0), after


def run(output):
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        run_lab(Path(tmp), sock, output, scenario=check_erase)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Validation requires assertions")
    run(sys.stdout)
