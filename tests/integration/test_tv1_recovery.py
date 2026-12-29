"""Đối soát Agent với FastAPI trên DB tạm, không tác động tới phiên Windows."""
from datetime import datetime, timedelta, timezone
import time
import uuid

import pytest

from server.models import one, run
from test_acceptance_sync import Agent, event, generate, lab


def count(lab, query, args=()):
    with lab.app.state.db.transaction() as conn:
        return one(conn, query, args)["n"]


def test_retry_when_ack_lost_after_commit(lab):
    event(lab, "app_stop", "study.exe", 42)
    key = lab.queued()[0][0]

    def lose_ack(path, *args):
        result = lab.call(path, *args)
        if path == "/events":
            assert result["accepted_ids"] == [key]
            raise OSError("lost ACK")
        return result

    lab.agent.remote.call = lose_ack
    with pytest.raises(OSError, match="lost ACK"):
        lab.agent.heartbeat()
    assert lab.queued()[0][0] == key
    lab.agent.remote.call = lab.call
    lab.agent.heartbeat()
    assert not lab.queued()
    assert count(lab, "SELECT count(*) n FROM events WHERE id=?", (key,)) == 1
    assert lab.report()["apps"] == [{"subject": "study.exe", "seconds": 42}]


def test_retention_when_offline_then_reconnect(lab):
    agent = lab.agent
    now = agent.now()
    with agent.cache.transaction(), lab.app.state.db.transaction() as conn:
        for days in (89, 91):
            ts = now - days * 86400
            run(conn, "INSERT INTO events VALUES(?,?,?,?,?,?,?)",
                (uuid.uuid4().hex, agent.config["device_id"], ts, "domain_query", "lab.example", 0, "p"))
            agent.cache.queue("events", dict(
                ts=datetime.fromtimestamp(ts, timezone.utc).isoformat(), type="app_stop", subject=f"d{days}.exe",
                device_id=agent.config["device_id"], child_id=lab.child, duration_sec=1, policy_id="lab",
            ))
        agent.cache.put("block_at", now - 91 * 86400)
        agent.cache.put("last_block", {"subject": "lab.example"})
        agent.cache.put("child_view", {"audit": [{"ts": now - 91 * 86400}, {"ts": now}]})

    def offline(*_args, **_kwargs):
        raise OSError("offline")

    agent.next_prune = 0
    agent.remote.call = offline
    with pytest.raises(OSError, match="offline"):
        agent.heartbeat()
    assert [body["subject"] for _, _, body in lab.queued()] == ["d89.exe"]
    assert agent.cache.get("last_block") is None
    assert agent.cache.get("child_view")["audit"] == [{"ts": now}]
    # Lô đầu tiên sau khi trở lại mạng cũng phải kiểm hạn, dù chưa tới nhịp dọn sau.
    with agent.cache.transaction():
        expired = dict(lab.queued()[0][2], ts=datetime.fromtimestamp(now - 90 * 86400 - 1, timezone.utc).isoformat())
        agent.cache.queue("events", expired)
    agent.remote.call = lab.call
    agent.heartbeat()
    assert not lab.queued()
    assert count(lab, "SELECT count(*) n FROM events") == 2
    assert count(lab, "SELECT count(*) n FROM events WHERE ts < ?", (now - 90 * 86400,)) == 0


def test_offline_child_erase_is_scoped_and_acknowledged(lab, tmp_path):
    def enroll(child, folder):
        folder.mkdir()
        generate(folder, "localhost")
        code = lab.post(f"/parent/children/{child}/pair", {})["code"]
        identity = lab.post("/enroll", {"code": code, "fingerprint": uuid.uuid4().hex * 2})
        agent = Agent(folder, dict(server="https://localhost", **identity))
        agent.remote.call = lab.call
        return agent

    other = lab.post("/parent/children", {"name": "Test B"})["id"]
    a = lab.agent
    b = enroll(lab.child, tmp_path / "b")
    c = enroll(other, tmp_path / "c")
    try:
        for ag in (a, b, c):
            ag.desktop({"locked": False, "idle": 0})
            ag.heartbeat()
            with ag.cache.transaction():
                ag.event("blocked_domain", ag._effective_policy_dict()[0], "test.example")
            ag.heartbeat()
        assert count(lab, "SELECT count(*) n FROM events") == 3
        lab.desktop(request="more_time", request_id=uuid.uuid4().hex)
        event(lab, "app_stop", "study.exe", 26)
        assert len(lab.queued()) == 2
        res = lab.post(f"/parent/children/{lab.child}/erase", {})
        assert res["devices_notified"] == 2
        b.heartbeat()
        assert len(lab.queued()) == 2  # A chưa kết nối lại
        a.heartbeat()
        for ag in (a, b):
            assert ag.cache.get("generation") == 1
            assert ag.cache.get("usage") is None and ag.cache.get("child_view") is None
            assert ag.cache.batch() == []
        assert count(lab, "SELECT count(*) n FROM commands WHERE ack=1") == 2
        assert count(lab, "SELECT count(*) n FROM events") == 1
        assert count(lab, "SELECT count(*) n FROM events WHERE device_id=?", (c.config["device_id"],)) == 1
        assert c.cache.get("generation", 0) == 0
    finally:
        b.cache.db.close()
        c.cache.db.close()


def test_reconnect_after_erase_keeps_server_usage_reset(lab):
    agent = lab.agent
    device = agent.config["device_id"]
    token = agent.cache.get("access")["value"]
    old = {"device_id": device, "used_seconds": 73}
    with agent.cache.transaction():
        agent.cache.put("usage", dict(agent.cache.get("usage"), used=73))
    agent.heartbeat()
    assert count(lab, "SELECT used n FROM devices") == 73
    lab.post(f"/parent/children/{lab.child}/erase", {})
    legacy = lab.call("/heartbeat", old, token)
    assert legacy["commands"][0]["type"] == "erase"
    assert count(lab, "SELECT used n FROM devices") == 0
    agent.heartbeat()
    assert count(lab, "SELECT ack n FROM commands") == 1
    assert count(lab, "SELECT used n FROM devices") == 0
    # Lệnh qua WSS có thể được xác nhận trước khi gói HTTPS cũ tới.
    lab.call("/heartbeat", dict(old, generation=0), token)
    assert count(lab, "SELECT used n FROM devices") == 0
    lab.desktop()
    with agent.cache.transaction():
        agent.cache.put("usage", dict(agent.cache.get("usage"), used=5))
    sent = []

    def observe(path, *args, **kwargs):
        if path == "/heartbeat":
            sent.append(args[0]["generation"])
        return lab.call(path, *args, **kwargs)

    agent.remote.call = observe
    agent.heartbeat()
    assert sent == [1]
    assert count(lab, "SELECT used n FROM devices") == 5
    lab.call("/heartbeat", dict(old, generation=0), token)
    assert count(lab, "SELECT used n FROM devices") == 5
    lab.call("/heartbeat", dict(old, used_seconds=6), token)
    assert count(lab, "SELECT used n FROM devices") == 6  # Tương thích Agent cũ sau ACK.


def test_old_heartbeat_cannot_restore_erased_view(lab):
    def delayed(path, *args, **kwargs):
        result = lab.call(path, *args, **kwargs)
        if path == "/heartbeat":
            lab.agent.apply_command({"id": "erase-test", "type": "erase", "generation": 1})
        return result

    lab.agent.remote.call = delayed
    with pytest.raises(ValueError, match="erase"):
        lab.agent.heartbeat()
    lab.agent.apply_command({"id": "old", "type": "add_time", "generation": 0})
    assert lab.agent.cache.get("child_view") is None
    assert lab.agent.cache.get("usage") is None


def test_restart_offline_after_clock_rollback_preserves_quota(lab, tmp_path, monkeypatch):
    before = lab.desktop()["remaining"]
    config = lab.agent.config
    lab.agent.cache.db.close()
    with monkeypatch.context() as clock:
        simulated = time.time() - 10800
        clock.setattr(time, "time", lambda: simulated)
        lab.agent = Agent(tmp_path, config)
        assert lab.desktop()["remaining"] <= before
        assert lab.agent.cache.get("clock_alert_seconds") == pytest.approx(-10800, abs=2)
    lab.agent.remote.call = lab.call
    lab.agent.heartbeat()
    lab.agent.heartbeat()
    assert count(lab, "SELECT count(*) n FROM audit WHERE action='clock_skew'") == 1


def test_filter_metadata_only(lab):
    ag = lab.agent
    policy = ag.filter_policy()
    assert policy.policy_id == ag.cache.get("policy")["policy"]["id"]
    assert policy.server_host == "localhost"
    payload = dict(type="domain_query", subject="a.school.example", policy_id=policy.policy_id, ts="ignored",
                   device_id="ignored", child_id="ignored", duration_sec=0)
    for invalid in (dict(payload, url="private"), dict(payload, type="unknown"),
                    dict(payload, subject="https://school.example/path"), dict(payload, duration_sec=-1),
                    dict(payload, policy_id=None), dict(payload, duration_sec=float("nan"))):
        ag.filter_event(invalid)
    ag.filter_event(payload)
    assert len(lab.queued()) == 1
    _, _, saved = lab.queued()[0]
    assert set(saved) == set(payload) and saved["subject"] == "school.example"
    assert saved["device_id"] == ag.config["device_id"] and saved["child_id"] == lab.child
    ag.heartbeat()
    assert lab.report()["domains"] == [{"subject": "school.example", "count": 1}]


def test_child_and_parent_see_identical_top_ten_for_each_period(lab):
    for i in range(11):
        event(lab, "app_stop", f"learn{i}.exe", 60 * (i + 1))
        event(lab, "domain_query", f"lab{i}.example")
    with lab.app.state.db.transaction() as conn:
        run(conn, "INSERT INTO events VALUES(?,?,?,?,?,?,?)",
            (uuid.uuid4().hex, lab.agent.config["device_id"], lab.agent.now() - 86400,
             "app_stop", "yesterday.exe", 1200, "p"))
    lab.agent.heartbeat()  # gửi sự kiện
    lab.agent.heartbeat()  # nhận báo cáo mới
    view = lab.desktop()["report"]
    for period, days in (("daily", 1), ("weekly", 7)):
        assert view[period] == lab.report(days)
        assert len(view[period]["apps"]) == len(view[period]["domains"]) == 10
    assert view["daily"]["apps"][0]["subject"] == "learn10.exe"
    assert view["weekly"]["apps"][0]["subject"] == "yesterday.exe"


def test_add_time_at_vietnam_midnight_is_not_discarded(lab, monkeypatch):
    agent = lab.agent
    midnight = datetime.now(timezone(timedelta(hours=7))).replace(hour=0, minute=0, second=0, microsecond=0)
    new_day = midnight + timedelta(days=1)
    monkeypatch.setattr(agent, "now", new_day.timestamp)
    command = dict(type="add_time", id="midnight")
    agent.apply_command(command)
    lab.desktop()
    agent.apply_command(command)
    state = agent.cache.get("usage")
    assert state["day"] == new_day.date().isoformat()
    assert state["bonus"] == 900
