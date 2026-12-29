"""Hồi quy cho các lỗi tìm thấy khi nghiệm thu trên Windows ngày 26/12/2026 (BUG-01 đến BUG-08)."""
import csv
import io
import json
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "agent"))

from runtime import Agent
from sync import RemoteError
from server.lab_tls import generate
from server.main import VN_TZ, create_app
from server.models import default_db_path, run
from server.security import password_hash


class Lab:
    """Server thật (không qua mạng) và một agent thật nói chuyện với nó."""

    def __init__(self, folder):
        self.app = create_app(folder / "lab.sqlite", "ab" * 32)
        with self.app.state.db.transaction() as conn:
            run(conn, "INSERT INTO parents(id,username,password) VALUES(?,?,?)", ("p", "me", password_hash("matkhau-thu-nghiem")))
        self.web = TestClient(self.app, base_url="https://testserver")
        login = self.web.post("/auth/login", json={"username": "me", "password": "matkhau-thu-nghiem"}).json()
        self.web.headers["X-CSRF-Token"] = login["csrf"]
        self.child = self.post("/parent/children", {"name": "Be Thu"})["id"]
        code = self.post(f"/parent/children/{self.child}/pair", {})["code"]
        identity = self.post("/enroll", {"code": code, "fingerprint": uuid.uuid4().hex * 2})
        generate(folder, "localhost")
        self.agent = Agent(folder, dict(server="https://localhost", **identity))
        self.agent.remote.call = self.call
        self.calls = []

    def post(self, path, body):
        r = self.web.post(path, json=body)
        assert r.status_code == 200, r.text
        return r.json()

    def call(self, path, payload=None, token=None, key=None):
        self.calls.append(path)
        headers = {"Authorization": "Bearer " + token} if token else {}
        r = self.web.get(path, headers=headers) if payload is None else self.web.post(path, json=payload, headers=headers)
        if r.status_code >= 300:
            raise RemoteError(path, r.status_code)
        return r.json()

    def desktop(self, **extra):
        return self.agent.desktop({"idle": 0, "locked": False, **extra})

    def report(self, days=1):
        return self.web.get(f"/parent/children/{self.child}/report?days={days}").json()

    def queued(self):
        return self.agent.cache.batch()


@pytest.fixture
def lab(tmp_path):
    lab = Lab(tmp_path)
    lab.desktop()
    lab.agent.heartbeat()
    yield lab
    lab.agent.cache.db.close()
    lab.web.close()
    lab.app.state.db.engine.dispose()


def event(lab, kind, subject="", duration=0):
    policy, _ = lab.agent._effective_policy_dict()
    with lab.agent.cache.transaction():
        lab.agent.event(kind, policy, subject, duration)


# ------------------------------------------------------------------ BUG-01
@pytest.mark.parametrize("kind,subject", [
    ("blocked_app", "cloudflare warp.exe"), ("app_stop", "Cloudflare WARP.exe"),
    ("quota_warning", ""), ("locked", ""), ("override_granted", ""),
])
def test_valid_events_reach_server(lab, kind, subject):
    event(lab, kind, subject)
    lab.agent.heartbeat()
    assert lab.queued() == []


@pytest.mark.parametrize("subject", ["Bài tập Toán - Word", "https://a.com/x", r"c:\a b\game.exe", "a.com?q=1", ""])
def test_private_or_empty_subject_is_still_rejected(lab, subject):
    token = lab.agent.cache.get("access")["value"]
    item = {"id": uuid.uuid4().hex, "data": {"type": "app_stop", "subject": subject, "ts": time.time()}}
    with pytest.raises(RemoteError) as err:
        lab.call("/events", {"items": [item], "generation": 0}, token)
    assert err.value.status == 422


def test_one_bad_event_does_not_block_the_queue(lab):
    for i in range(20):
        event(lab, "app_stop", f"app{i}.exe", 60)
        if i == 7:
            # Mô phỏng mục hỏng đã nằm trong cache cũ, trước bước kiểm tra F3 ở Agent.
            with lab.agent.cache.transaction():
                lab.agent.cache.queue("events", {"type": "app_stop", "ts": datetime.now().isoformat(),
                                                 "subject": "https://hong.example/duong-dan"})
    lab.desktop(request="more_time", request_id=uuid.uuid4().hex)
    lab.agent.heartbeat()
    assert lab.queued() == []
    assert sum(d["seconds"] for d in lab.report()["usage_by_day"]) == 20 * 60
    assert len(lab.report()["requests"]) == 1


def test_request_is_sent_even_behind_a_long_event_backlog(lab):
    for i in range(250):
        event(lab, "domain_query", f"trang{i}.example")
    lab.desktop(request="wrong_block", request_id=uuid.uuid4().hex)
    lab.agent.heartbeat()
    assert len(lab.report()["requests"]) == 1


def test_server_error_keeps_the_queue(lab):
    event(lab, "app_stop", "word.exe", 60)
    real = lab.call

    def broken(path, *args):
        if path == "/events":
            raise RemoteError(path, 500)
        return real(path, *args)

    lab.agent.remote.call = broken
    with pytest.raises(RemoteError):
        lab.agent.heartbeat()
    assert len(lab.queued()) == 1


# ------------------------------------------------------------------ BUG-02
@pytest.mark.parametrize("name", ["more_time", "extra_time"])
def test_approving_more_time_adds_15_minutes(lab, name):
    before = lab.desktop()["remaining"]
    lab.desktop(request=name, request_id=uuid.uuid4().hex)
    lab.agent.heartbeat()
    request = lab.report()["requests"][0]
    assert request["type"] == "more_time"
    lab.post(f"/parent/requests/{request['id']}/respond", {"approved": True, "response": "Đồng ý"})
    lab.agent.heartbeat()
    assert lab.desktop()["remaining"] - before == pytest.approx(900, abs=5)


def test_server_stops_polling_when_agent_disconnects(lab, monkeypatch):
    token = lab.agent.cache.get("access")["value"]
    with lab.web.websocket_connect("/commands") as ws:
        ws.send_json({"access_token": token})
        time.sleep(0.2)
    calls = []
    real = lab.app.state.db.transaction
    monkeypatch.setattr(lab.app.state.db, "transaction", lambda: calls.append(1) or real())
    time.sleep(1.5)
    assert len(calls) == 0


# ------------------------------------------------------------------ BUG-07
def test_child_sees_rule_changes_without_ip(lab):
    lab.post(f"/parent/children/{lab.child}/policy", {
        "weekend_minutes": 200, "slots": ["1" * 24 + "0" * 24] * 7, "reason": "Cuối tuần chơi nhiều hơn một chút"})
    parent_audit = lab.web.get(f"/parent/children/{lab.child}/audit").json()
    assert parent_audit[0]["ip"] and parent_audit[0]["old"]["weekend_minutes"] == 120
    lab.agent.heartbeat()
    audit = lab.desktop()["report"]["audit"]
    assert '"ip"' not in json.dumps(audit)
    assert audit[0]["old"]["weekend_minutes"] == 120 and audit[0]["new"]["weekend_minutes"] == 200
    from audit_text import describe
    title, lines = describe(audit[0])
    assert "me đổi quy tắc" in title
    assert lines == ["Cuối tuần em được dùng máy 3 giờ 20 phút (trước đây 2 giờ).",
                     "Khung giờ được dùng máy: 84 giờ mỗi tuần (trước đây 168 giờ).",
                     "Lý do từ me: Cuối tuần chơi nhiều hơn một chút"]


def test_reason_says_who_really_wrote_it(lab):
    from audit_text import answers, reason_line
    default = lab.agent.cache.get("policy")["policy"]
    assert reason_line(default["set_by"], default["reason"]).startswith("Lý do từ ứng dụng: ")
    assert reason_line("parent", "Mai có bài kiểm tra") == "Lý do từ phụ huynh: Mai có bài kiểm tra"
    lab.desktop(request="more_time", request_id=uuid.uuid4().hex)
    lab.agent.heartbeat()
    request = lab.report()["requests"][0]
    lab.post(f"/parent/requests/{request['id']}/respond", {"approved": False, "response": ""})
    lab.agent.heartbeat()
    result = answers(lab.desktop()["report"]["weekly"]["requests"])
    assert len(result) == 1 and result[0][1] == ""
    assert result[0][0].endswith("hôm nay · Em xin thêm 15 phút: ✗ Phụ huynh chưa đồng ý")


def test_tray_reply_stays_small_after_many_rule_changes(lab):
    for i in range(60):
        lab.post(f"/parent/children/{lab.child}/policy", {"weekday_minutes": 60 + i, "reason": "Đổi thử"})
    lab.agent.heartbeat()
    assert len(json.dumps(lab.desktop()).encode()) < 65536


def test_usage_by_day_and_week(lab):
    event(lab, "app_stop", "word.exe", 120)
    lab.agent.heartbeat()
    report = lab.report()
    assert len(report["usage_by_day"]) == 7 and len(report["usage_by_week"]) == 4
    assert report["usage_by_day"][-1] == {"date": datetime.now(VN_TZ).date().isoformat(), "seconds": 120}
    assert report["usage_by_week"][-1]["seconds"] == 120


def test_week_report_can_be_exported_as_csv(lab):
    event(lab, "app_stop", "word.exe", 120)
    event(lab, "app_stop", "=cmd.exe", 60)
    event(lab, "domain_query", "hcmus.edu.vn", 0)
    lab.agent.heartbeat()
    r = lab.web.get(f"/parent/children/{lab.child}/report.csv")
    today = datetime.now(VN_TZ).date().isoformat()
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert f"bao_cao_tuan_{today}.csv" in r.headers["content-disposition"]
    assert r.content.startswith(b"\xef\xbb\xbf")          # thiếu BOM thì Excel hiện sai tiếng Việt
    table = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert table[0] == ["Mục", "Tên", "Giá trị", "Đơn vị"]
    assert sum(row[0] == "Thời gian dùng máy" for row in table) == 7
    assert ["Thời gian dùng máy", today, "3", "phút"] in table
    assert ["Ứng dụng dùng nhiều nhất", "word.exe", "2", "phút"] in table
    assert ["Ứng dụng dùng nhiều nhất", "'=cmd.exe", "1", "phút"] in table   # không thành công thức Excel
    assert ["Tên miền truy cập nhiều nhất", "hcmus.edu.vn", "1", "lượt"] in table


def test_csv_report_is_private_to_the_family(lab):
    with lab.app.state.db.transaction() as conn:
        run(conn, "INSERT INTO parents(id,username,password) VALUES(?,?,?)", ("p2", "khac", password_hash("matkhau-thu-nghiem")))
    path = f"/parent/children/{lab.child}/report.csv"
    with TestClient(lab.app, base_url="https://testserver") as other:
        assert other.get(path).status_code == 401
        other.post("/auth/login", json={"username": "khac", "password": "matkhau-thu-nghiem"})
        assert other.get(path).status_code == 404


def test_uncategorized_can_be_blocked_from_dashboard(lab):
    actions = dict(lab.agent.cache.get("policy")["policy"]["category_actions"])
    assert "unknown" not in actions
    lab.post(f"/parent/children/{lab.child}/policy", {"category_actions": {**actions, "uncategorized": "block"}})
    lab.agent.heartbeat()
    assert lab.agent.filter_policy().category_actions["uncategorized"] == "block"


# ------------------------------------------------------------------ BUG-04
def test_seed_and_server_use_the_same_database(monkeypatch, tmp_path):
    monkeypatch.delenv("OGK_DB_PATH", raising=False)
    monkeypatch.setenv("OGK_DB", str(tmp_path / "a.sqlite"))
    assert default_db_path() == tmp_path / "a.sqlite"
    app = create_app(master_key="ab" * 32)
    try:
        assert str(app.state.db.engine.url.database) == str(tmp_path / "a.sqlite")
    finally:
        app.state.db.engine.dispose()


def test_moving_the_clock_back_is_reported_once_and_adds_no_time(tmp_path, monkeypatch):
    lab = Lab(tmp_path)
    lab.desktop()
    lab.agent.heartbeat()
    before = lab.desktop()["remaining"]
    real = time.time
    monkeypatch.setattr("runtime.time.time", lambda: real() - 3 * 3600)
    assert lab.desktop()["remaining"] <= before
    monkeypatch.undo()                    # server và agent chung tiến trình: trả lại giờ trước khi gọi server
    lab.agent.heartbeat()
    lab.agent.heartbeat()
    found = [a for a in lab.web.get(f"/parent/children/{lab.child}/audit").json() if a["action"] == "clock_skew"]
    assert len(found) == 1
    assert found[0]["actor"] == "device" and abs(found[0]["new"]["seconds"] + 3 * 3600) <= 2
