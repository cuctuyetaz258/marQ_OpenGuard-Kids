"""Lần đăng nhập đầu sau khi cài: taskbar hiện chậm và quy tắc chưa kịp tải về (F5, NT4)."""
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "agent"))

import runtime
from runtime import TRAY_LOST_SECONDS, TRAY_START_SECONDS, Agent
from server.lab_tls import generate

PACKET = {"idle": 0, "locked": False, "app": ""}


@pytest.fixture
def agent(tmp_path):
    generate(tmp_path, "localhost")
    a = Agent(tmp_path, {"server": "https://localhost", "hmac_key": "ab" * 32, "device_id": "d", "child_id": "c",
                         "refresh_token": "r"})
    yield a
    a.cache.db.close()


@pytest.fixture
def make_icon(monkeypatch):
    """Khay hệ thống giả: từ chối ``failures`` lần đầu, giống lúc Windows chưa dựng xong taskbar."""
    pytest.importorskip("tkinter")
    from agent import tray

    def make(failures):
        calls = []

        class Icon:
            def __init__(self, *_a): pass
            def run_detached(self, setup): tray.threading.Thread(target=setup, args=(self,), daemon=True).start()
            def notify(self, *_a): pass
            def stop(self): pass
            def _hide(self): raise OSError("chưa có biểu tượng")

            @property
            def visible(self): return len(calls) > failures

            @visible.setter
            def visible(self, _value):
                calls.append(1)
                if len(calls) <= failures:
                    raise OSError("taskbar chưa sẵn sàng")

        fake = SimpleNamespace(Icon=Icon, Menu=lambda *_a: None, MenuItem=lambda *_a, **_k: None)
        monkeypatch.setitem(sys.modules, "pystray", fake)
        monkeypatch.setattr(tray, "_pin_icon", lambda: None)
        monkeypatch.setattr(tray.TrayIcon, "_image", staticmethod(lambda: None))
        real_sleep = time.sleep
        monkeypatch.setattr(tray.time, "sleep", lambda _s: real_sleep(0.01))
        return tray.TrayIcon(tray.queue.Queue()), calls

    return make


def test_icon_is_retried_until_the_taskbar_is_ready(make_icon):
    icon, calls = make_icon(failures=3)
    assert icon.start(timeout=5) is True
    assert len(calls) == 4


def test_icon_that_never_shows_still_fails(make_icon):
    icon, _ = make_icon(failures=10**9)
    assert icon.start(timeout=0.2) is False


def test_service_waits_longer_than_the_tray_tries():
    pytest.importorskip("tkinter")
    from agent.tray import ICON_WAIT_SECONDS

    assert ICON_WAIT_SECONDS + 15 <= TRAY_START_SECONDS


def test_service_stops_without_a_tray(agent, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(runtime.time, "monotonic", lambda: clock[0])
    clock[0] += TRAY_START_SECONDS - 1
    assert not agent.tray_lost(1000.0)
    clock[0] += 2
    assert agent.tray_lost(1000.0)
    agent.desktop(PACKET)                 # khay đã kết nối rồi mới mất: chỉ chờ TRAY_LOST_SECONDS
    clock[0] += TRAY_LOST_SECONDS - 1
    assert not agent.tray_lost(1000.0)
    clock[0] += 2
    assert agent.tray_lost(1000.0)


def test_new_install_does_not_say_the_policy_expired(agent):
    policy, fallback = agent._effective_policy_dict()
    assert fallback and policy["weekday_minutes"] == 120     # vẫn áp dụng mặc định an toàn
    assert not agent.desktop(PACKET)["reason"]


def test_expired_policy_is_still_announced(agent, monkeypatch):
    with agent.cache.transaction():
        agent.cache.put("policy", {"policy": {}, "signature": ""})
    monkeypatch.setattr(runtime, "verify", lambda *_a: {"expires_at": 0})
    assert "hết hạn" in agent.desktop(PACKET)["reason"]


def test_tampered_cached_policy_falls_back_to_the_default(agent):
    signed = {"policy": {"weekday_minutes": 1440, "version": 9}, "signature": "00"}
    with agent.cache.transaction():
        agent.cache.put("policy", signed)
    policy, fallback = agent._effective_policy_dict()
    assert fallback and policy["weekday_minutes"] == 120
    assert agent.cache.get("policy") is None      # nhịp sau sẽ tải lại bản đúng
    assert agent.desktop(PACKET)["remaining"] > 0


@pytest.mark.parametrize("values, expected", [
    ({}, 1),                     # chưa ai chọn: cho luôn hiện
    ({"IsPromoted": 0}, 0),      # người dùng đã tự ẩn: giữ nguyên
])
def test_icon_is_pinned_unless_the_user_chose(monkeypatch, values, expected):
    pytest.importorskip("tkinter")
    from agent import tray

    keys = {"1": {"InitialTooltip": "Ứng dụng khác"}, "2": {"InitialTooltip": tray.ICON_TOOLTIP, **values}}

    class Key:
        def __init__(self, data): self.data = data
        def __enter__(self): return self
        def __exit__(self, *_a): return False

    fake = SimpleNamespace(
        HKEY_CURRENT_USER=None, KEY_READ=1, KEY_SET_VALUE=2, REG_DWORD=4,
        OpenKey=lambda parent, name, *_a: Key(keys if parent is None else keys[name]),
        QueryInfoKey=lambda key: (len(key.data), len(key.data), 0),
        EnumKey=lambda key, i: list(key.data)[i],
        EnumValue=lambda key, i: (*list(key.data.items())[i], 1),
        SetValueEx=lambda key, name, _r, _t, value: key.data.__setitem__(name, value),
    )
    monkeypatch.setitem(sys.modules, "winreg", fake)
    assert tray._pin_icon(tries=1) is True
    assert keys["2"]["IsPromoted"] == expected
    assert "IsPromoted" not in keys["1"]


def test_window_keeps_refreshing_when_the_windows_clock_moves_back(monkeypatch):
    """after() của Tk đứng 3 giờ khi đồng hồ lùi 3 giờ; cửa sổ và lời nhắc không được dựa vào nó."""
    import gc
    import tray

    try:
        ui = tray.ChildTrayUI(dict, show_privacy_on_start=False, auto_refresh_ms=100)
    except tray.tk.TclError:
        pytest.skip("Không có màn hình")
    seen = []

    def refresh():
        seen.append(1)
        if len(seen) == 3:
            ui.root.quit()

    ui.refresh = refresh
    monkeypatch.setattr(ui.root, "after", lambda *a: pytest.fail("không dùng after()"))
    stop = threading.Timer(5, lambda: ui.root.event_generate("<<Quit>>", when="tail"))
    ui.root.bind("<<Quit>>", lambda _e: ui.root.quit())
    stop.start()
    ui.run()
    stop.cancel()
    stop.join()
    ui.root.destroy()
    del ui
    gc.collect()  # Hủy các biến của Tk trên chính luồng tạo ra chúng.
    assert len(seen) == 3


def test_closed_tray_is_reopened_before_the_service_gives_up(agent, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(runtime.time, "monotonic", lambda: clock[0])
    assert not agent.tray_needs_reopen()          # chưa từng kết nối: đang chờ trẻ đăng nhập
    agent.desktop(PACKET)
    clock[0] += 3
    assert not agent.tray_needs_reopen()          # một nhịp chậm chưa phải là mất
    tries = 0
    while not agent.tray_lost(1000.0):
        clock[0] += .5
        tries += agent.tray_needs_reopen()
    assert tries == 3                             # thử vài lần, không dồn dập, rồi mới để service dừng
    agent.desktop(PACKET)
    assert not agent.tray_lost(1000.0) and not agent.tray_needs_reopen()


def test_service_reopens_the_same_task_the_installer_creates():
    source = (ROOT / "agent" / "service.py").read_text(encoding="utf-8")
    installer = (ROOT / "agent" / "scripts" / "register_tray.ps1").read_text(encoding="utf-8-sig")
    assert '"OpenGuardKidsVisibleTray"' in source and '"OpenGuardKidsVisibleTray"' in installer
