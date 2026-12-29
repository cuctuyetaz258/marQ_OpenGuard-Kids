"""Không né được khóa máy bằng cách mở desktop, Task Manager hay ứng dụng gọi điện (F1, NT6)."""
import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "agent"))

import runtime
from emergency import EMERGENCY_CALL_SECONDS
from runtime import Agent
from server.lab_tls import generate


@pytest.fixture
def lab(tmp_path, monkeypatch):
    generate(tmp_path, "localhost")
    agent = Agent(tmp_path, {"server": "https://localhost", "hmac_key": "ab" * 32, "device_id": "d", "child_id": "c",
                             "refresh_token": "r"})
    clock = [1000.0]
    monkeypatch.setattr(runtime.time, "monotonic", lambda: clock[0])
    agent.start = clock[0]

    def step(app, seconds=1, forced=None, **extra):
        clock[0] += seconds
        if forced is not None:
            state = agent.cache.get("usage", {}) or {}
            with agent.cache.transaction():
                agent.cache.put("usage", {"used": 0, "bonus": 0, "warned": [], **state,
                                          "day": datetime.fromtimestamp(agent.now()).date().isoformat(), "forced": forced})
        return agent.desktop({"idle": 0, "locked": False, "app": app, **extra})

    step.agent = agent
    yield step
    agent.cache.db.close()


@pytest.mark.parametrize("app", ["explorer.exe", "Taskmgr.exe", "dwm.exe", "narrator.exe", "notepad.exe", ""])
def test_lock_applies_whatever_window_is_open(lab, app):
    assert lab(app, forced=True)["lock"] is True


def test_call_delays_the_lock_only_once_and_not_forever(lab):
    call = "PhoneExperienceHost.exe"
    assert lab(call, forced=True)["lock"] is False
    assert lab(call, seconds=EMERGENCY_CALL_SECONDS - 5)["lock"] is False
    assert lab("explorer.exe")["lock"] is True            # chuyển sang cửa sổ khác là khóa
    assert lab(call, seconds=10)["lock"] is True          # hết 5 phút
    assert lab(call, seconds=60)["lock"] is True          # mở lại không được thêm lượt
    assert lab(call, forced=False)["lock"] is False
    assert lab(call, forced=True)["lock"] is False        # lần khóa mới được hoãn lại từ đầu


def test_locked_event_is_recorded_after_the_tray_locks(lab):
    lab("notepad.exe", forced=True)
    lab("", lock_applied=True)
    assert [body["type"] for _, _, body in lab.agent.cache.batch("events")].count("locked") == 1


def test_tray_reports_the_lock_once(monkeypatch, tmp_path):
    pytest.importorskip("tkinter")
    from agent import tray

    key = tmp_path / "desktop.key"
    key.write_text("ab" * 32)
    sent, replies = [], [{"lock": True, "reason": "x"}, {"lock": False}, {"lock": False}]

    class Conn:
        def __enter__(self): return self
        def __exit__(self, *_a): return False
        def send_bytes(self, raw): sent.append(tray.json.loads(raw))
        def recv_bytes(self, _n): return tray.json.dumps(replies[len(sent) - 1]).encode()

    monkeypatch.setattr(tray, "Client", lambda *_a, **_k: Conn())
    monkeypatch.setattr(tray, "_lock_workstation", lambda: True)
    monkeypatch.setattr(tray.PhoneCallGuard, "defer_lock", lambda *_args: False)
    bridge = tray.IPCBridge(key_path=key)
    bridge.stop_event.wait = lambda _t: len(sent) == 3 and bridge.stop_event.set()
    bridge._loop()
    assert [p["lock_applied"] for p in sent] == [False, True, False]


@pytest.mark.parametrize("info, window, locked", [
    ((0, 1), 5, False),   # đang dùng
    ((0, 0), 5, True),    # màn hình khóa Windows 11 vừa hiện: vẫn có cửa sổ LockApp.exe
    ((4, 1), 5, True),    # trẻ đã chuyển sang tài khoản khác
    (None, 0, True),      # Windows không trả lời: xem cửa sổ như trước
    (None, 5, False),
])
def test_lock_screen_is_detected_before_any_key_is_pressed(monkeypatch, info, window, locked):
    pytest.importorskip("tkinter")
    from types import SimpleNamespace
    from agent import tray

    monkeypatch.setattr(tray.sys, "platform", "win32")
    monkeypatch.setattr(tray, "_session_info", lambda: info)
    user32 = SimpleNamespace(GetForegroundWindow=lambda: window)
    monkeypatch.setattr(tray.ctypes, "windll", SimpleNamespace(user32=user32), raising=False)
    assert tray._is_workstation_locked() is locked
