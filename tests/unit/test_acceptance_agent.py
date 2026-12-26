"""Hồi quy phần không cần server: chế độ không đóng ứng dụng, PTR loopback, thông báo của tray."""
from types import SimpleNamespace

import pytest

from agent.filters import app_control, dns_message as dm
from agent.filters.app_control import AppController, AppMatcher, explain
from agent.filters.dns_proxy import DNSProxy
from agent.filters.policy import FilterPolicy, default_policy


@pytest.mark.parametrize("dry_run", [True, False])
def test_dry_run_never_claims_an_app_was_closed(monkeypatch, dry_run):
    notices, events = [], []
    policy = FilterPolicy.from_dict({"blocked_apps": ["notepad.exe"], "block_doh": False})
    ctl = AppController(policy, dry_run=dry_run, notice_sink=notices.append, event_sink=events.append)
    proc = SimpleNamespace(info={"pid": 4321, "name": "notepad.exe", "exe": None, "create_time": 1.0})
    monkeypatch.setattr(app_control.psutil, "process_iter", lambda *_a, **_k: [proc])
    if not dry_run:
        monkeypatch.setattr(ctl, "_terminate", lambda _p: True)
    assert len(ctl.scan_once()) == 1          # vẫn nhận ra ứng dụng
    assert len(notices) == len(events) == (0 if dry_run else 1)


def test_vpn_labels_do_not_repeat_the_word_app():
    matcher = AppMatcher(default_policy())
    for name in matcher.db.vpn_apps:
        assert explain(matcher.match(name, None, None)).lower().count("ứng dụng") == 1


@pytest.mark.parametrize("name", ["1.0.0.127.in-addr.arpa", "1." + "0." * 31 + "ip6.arpa"])
def test_loopback_ptr_is_answered_locally(monkeypatch, name):
    proxy = DNSProxy(default_policy(), upstreams=["192.0.2.1"])
    monkeypatch.setattr(proxy, "forward", lambda *_a, **_k: pytest.fail("không được hỏi upstream"))
    reply = proxy.handle(dm.build_query(name, dm.QTYPE_PTR))
    assert reply[3] & 0x0F == dm.RCODE_NXDOMAIN


def test_tray_keeps_one_shot_notices_until_shown():
    pytest.importorskip("tkinter")
    from agent.tray import IPCBridge

    bridge = IPCBridge()
    bridge._receive({"reason": "Chặn A", "author": "Mẹ", "warnings": [600]})
    bridge._receive({"reason": "", "warnings": []})      # nhịp IPC sau, giao diện chưa kịp vẽ
    view = bridge.get_child_view()
    assert view["notices"] == [("Chặn A", "Mẹ")] and view["warnings"] == [600]
    view = bridge.get_child_view()
    assert view["notices"] == [] and view["warnings"] == []


def test_tray_thread_survives_missing_key(tmp_path):
    pytest.importorskip("tkinter")
    from agent.tray import IPCBridge

    bridge = IPCBridge(key_path=tmp_path / "chua-co.key")
    bridge.stop_event.wait = lambda _t: bridge.stop_event.set()
    bridge._loop()
    assert bridge.connected is False


@pytest.mark.parametrize("area, expected", [
    ((0, 0, 1920, 1040), (1352, 348)),      # taskbar ở dưới
    ((0, 0, 500, 400), (0, 0)),             # màn hình quá nhỏ: không tràn ra ngoài
])
def test_window_opens_at_the_bottom_right(area, expected):
    pytest.importorskip("tkinter")
    from agent.tray import _bottom_right

    assert _bottom_right(area, 556, 680) == expected
