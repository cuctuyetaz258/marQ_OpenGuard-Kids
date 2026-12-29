"""TV1: không chạy bộ cài, không khóa máy, không thay đổi đồng hồ Windows."""
import json
import socket
import subprocess
import sys
import threading
from datetime import datetime, timedelta
from multiprocessing import AuthenticationError
from multiprocessing.connection import Listener
from pathlib import Path
from types import SimpleNamespace

import pytest

from agent import desktop_ipc, emergency
from agent.screen_time import tick

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.skipif(sys.platform != "win32", reason="Cần Windows PowerShell")
def test_installer_checks_target_before_installing():
    # Chỉ trích hàm kiểm tra bằng AST. Các lệnh tài khoản trả dữ liệu giả.
    script = r"""
    $ErrorActionPreference = 'Stop'
    $parser = [System.Management.Automation.Language.Parser]
    foreach ($name in 'register_tray.ps1','install.ps1') {
        $errors = $null
        $ast = $parser::ParseFile((Resolve-Path "agent/scripts/$name").Path, [ref]$null, [ref]$errors)
        if ($errors) { throw $errors[0] }
    }
    $fn = $ast.Find({param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and
                                   $node.Name -eq 'Assert-StandardChildAccount'}, $true)
    . ([scriptblock]::Create($fn.Extent.Text))
    function Get-LocalUser($SID) { [pscustomobject]@{ Enabled = $SID -ne 'disabled' } }
    function Get-LocalGroupMember($SID) {
        if ($SID -ne 'S-1-5-32-544' -or $unavailable) { throw 'unavailable' }
        foreach ($id in 'parent','admin') { [pscustomobject]@{ SID = [pscustomobject]@{Value = $id} } }
    }
    Assert-StandardChildAccount 'child'
    foreach ($id in 'admin','disabled','unknown') {
        $unavailable = $id -eq 'unknown'
        try { Assert-StandardChildAccount $id } catch { continue }
        throw "Should reject $id"
    }
    exit 0
    """
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                   cwd=ROOT, check=True, timeout=20)
    install = (ROOT / "agent/scripts/install.ps1").read_text(encoding="utf-8-sig")
    assert install.index("Assert-StandardChildAccount $sid") < install.index("copy_python.ps1")
    assert install.index("register_tray.ps1") < install.index("Start-ScheduledTask -TaskName OpenGuardKidsVisibleTray")
    assert "$sid -eq $me" not in install
    register = (ROOT / "agent/scripts/register_tray.ps1").read_text(encoding="utf-8-sig")
    assert register.count("-Trigger $triggers") == 2 and "-MultipleInstances IgnoreNew" in register


def test_ipc_recovers_after_silent_connection_and_rejects_wrong_key():
    results = []
    with Listener(("127.0.0.1", 0)) as server:
        def serve():
            for _ in range(3):
                try:
                    with desktop_ipc.accept(server, b"lab-only", timeout=0.5) as peer:
                        results.append(peer.recv_bytes(128))
                        peer.send_bytes(b"ok")
                except AuthenticationError:
                    results.append("bad key")
                except OSError:
                    results.append("timeout")

        worker = threading.Thread(target=serve, daemon=True)
        worker.start()
        with socket.create_connection(server.address, timeout=3) as stalled:
            while stalled.recv(512):
                pass
        with pytest.raises(AuthenticationError):
            with desktop_ipc.connect(server.address, b"wrong"):
                pytest.fail("Wrong key accepted")
        with desktop_ipc.connect(server.address, b"lab-only") as peer:
            peer.send_bytes(b"ready")
            assert peer.recv_bytes(128) == b"ok"
        worker.join(2)
        assert not worker.is_alive() and results == ["timeout", "bad key", b"ready"]


def test_three_minutes_grace_counts_wall_time_even_while_idle():
    p = dict(weekday_minutes=3, weekend_minutes=3, slots=["1" * 48] * 7, author="Lab")
    start = datetime(2026, 12, 7, 12)
    state = {}
    assert tick(p, state, start, 120, 0, False)["warnings"] == [60]
    end = start + timedelta(seconds=60)
    assert tick(p, state, end, 60, 300, False)["grace"] == 60
    state = json.loads(json.dumps(state))  # khôi phục state
    assert tick(p, state, end + timedelta(seconds=59), 59, 359, False)["grace"] == 1
    assert tick(p, state, end + timedelta(seconds=60), 1, 360, False)["lock"]
    assert state["used"] == 180
    state["bonus"] = 900
    assert not tick(p, state, end + timedelta(seconds=61), 1, 0, False)["lock"]
    assert "grace_until" not in state


def test_phone_audio_holds_lock_in_background_across_device_change(monkeypatch):
    samples = iter([True, True, None, False, True, False, False])
    monkeypatch.setattr(emergency, "phone_audio_active", lambda: next(samples))
    guard = emergency.PhoneCallGuard()
    assert guard.defer_lock("PhoneExperienceHost.exe", 0)
    for now in (305, 310, 311, 312, 320):
        assert guard.defer_lock("study.exe", now)
    assert not guard.defer_lock("study.exe", 324)


def test_phone_sensor_unavailable_does_not_exempt_unrelated_apps(monkeypatch):
    monkeypatch.setattr(emergency, "phone_audio_active", lambda: None)
    guard = emergency.PhoneCallGuard()
    assert guard.defer_lock("YourPhone.exe", 600)
    assert not guard.defer_lock("study.exe", 602)


@pytest.mark.skipif(sys.platform != "win32", reason="Core Audio chỉ có trên Windows")
def test_only_active_phone_sessions_count_on_any_endpoint(monkeypatch):
    import psutil
    from pycaw.utils import AudioUtilities

    def device(pid, state):
        session = SimpleNamespace(GetProcessId=lambda: pid, GetState=lambda: state)
        entry = SimpleNamespace(QueryInterface=lambda _interface: session)
        sessions = SimpleNamespace(GetCount=lambda: 1, GetSession=lambda _n: entry)
        return SimpleNamespace(AudioSessionManager=SimpleNamespace(GetSessionEnumerator=lambda: sessions))

    endpoints = [device(1, 1), device(2, 0)]
    monkeypatch.setattr(AudioUtilities, "GetAllDevices", lambda **_k: endpoints)
    monkeypatch.setattr(psutil, "Process", lambda pid: SimpleNamespace(
        name=lambda: "PhoneExperienceHost.exe" if pid == 2 else "Other.exe"))
    assert emergency.phone_audio_active() is False
    endpoints.append(device(2, 1))
    assert emergency.phone_audio_active() is True
    endpoints.clear()
    assert emergency.phone_audio_active() is None


@pytest.mark.parametrize("identifier, match", [
    ("endpoint|Microsoft.YourPhone_8wekyb3d8bbwe!App%b{abc}", True),
    (r"endpoint|\Device\Disk\WindowsApps\Microsoft.YourPhone_1.26112.114.0_x64__8wekyb3d8bbwe"
     r"\PhoneExperienceHost.exe%b{abc}", True),
    ("endpoint|MicrosoftWindows.CrossDevice_cw5n1h2txyewy!App%b{abc}", True),
    (r"endpoint|\Device\Disk\WindowsApps\MicrosoftWindows.CrossDevice_1.2601.0.0_x64__cw5n1h2txyewy"
     r"\CrossDeviceExperienceHost.exe%b{abc}", True),
    ("endpoint|BthHFAud_PhoneSvc_Session", True),
    ("endpoint|Other.Microsoft.YourPhone_8wekyb3d8bbwe!App", False),
    (r"endpoint|C:\Temp\PhoneExperienceHost.exe", False),
    (r"endpoint|\Device\HarddiskVolume3\Users\kid\AppData\Local\Discord\Discord.exe", False),
    ("", False),
])
def test_phone_session_id_is_scoped_to_package(identifier, match):
    assert emergency._phone_session_id(identifier) is match


def test_duck_monitor_accepts_telephony_and_rejects_non_phone_voip():
    mon = emergency.CallDuckMonitor()
    # Ứng dụng gọi/chat khác không được né khóa.
    mon.on_duck(r"{0.0.0.00000000}|C:\Users\kid\AppData\Local\Discord\Discord.exe", 1, phone_running=True)
    mon.on_duck(r"{0.0.0.00000000}|C:\Program Files\Google\Chrome\Application\chrome.exe", 1, phone_running=True)
    assert mon.is_active(phone_running=True) is False
    # Phiên hệ thống trống chỉ có hiệu lực khi Phone Link đang chạy.
    mon.on_duck("", 1, phone_running=False)
    assert mon.is_active(phone_running=False) is False
    mon.on_duck("", 1, phone_running=True)
    assert mon.is_active(phone_running=True) is True
    # Khi Phone Link tắt hẳn, phiên hệ thống trống phải tự giải phóng.
    assert mon.is_active(phone_running=False) is False
    # Phiên PhoneSvc / Phone Link được chấp nhận và tự giải phóng khi unduck.
    mon.on_duck("endpoint|Microsoft.YourPhone_8wekyb3d8bbwe!App%b{1}", 1, phone_running=False)
    assert mon.is_active(phone_running=False) is True
    mon.on_unduck("endpoint|Microsoft.YourPhone_8wekyb3d8bbwe!App%b{1}")
    assert mon.is_active(phone_running=False) is False


def test_phone_call_guard_defers_via_duck_even_in_background_and_respects_session0_mode(monkeypatch):
    monkeypatch.setattr(emergency, "phone_audio_active", lambda: False)
    mon = emergency.CallDuckMonitor()
    guard = emergency.PhoneCallGuard(duck_monitor=mon)
    assert guard.defer_lock("notepad.exe", 10.0) is False
    # Bắt đầu cuộc gọi iPhone HFP (ducking), dù đang mở Notepad vẫn phải hoãn khóa.
    mon.on_duck(r"endpoint|\Device\HarddiskVolume3\Windows\System32\svchost.exe", 1, phone_running=True)
    monkeypatch.setattr(emergency, "_phone_app_running", lambda: True)
    assert guard.defer_lock("notepad.exe", 12.0) is True
    assert guard.defer_lock("notepad.exe", 400.0) is True  # Vượt 300s vẫn giữ cuộc gọi.
    # Cúp máy -> chờ tối thiểu 3 giây rồi mới khóa.
    mon.on_unduck(r"endpoint|\Device\HarddiskVolume3\Windows\System32\svchost.exe")
    assert guard.defer_lock("notepad.exe", 401.0) is True
    assert guard.defer_lock("notepad.exe", 403.5) is True
    assert guard.defer_lock("notepad.exe", 404.1) is False

    # Chế độ Session 0 (defer_on_unknown=False) không kéo dài vô hạn khi không đọc được âm thanh.
    monkeypatch.setattr(emergency, "phone_audio_active", lambda: None)
    svc_guard = emergency.PhoneCallGuard(defer_on_unknown=False)
    assert svc_guard.defer_lock("PhoneExperienceHost.exe", 500.0) is False


def test_hfp_phone_endpoint_distinguishes_phone_from_bluetooth_headset():
    assert emergency._is_phone_hfp_endpoint(SimpleNamespace(FriendlyName="Paired iPhone Hands-Free HF Audio", id="x"))
    assert emergency._is_phone_hfp_endpoint(SimpleNamespace(FriendlyName="Audio", id=r"{0.0.0}\BTHHFENUM\BTHHFPAUDIO"))
    assert not emergency._is_phone_hfp_endpoint(SimpleNamespace(FriendlyName="Headset (EDIFIER W820NB Hands-Free)", id="x"))
    assert not emergency._is_phone_hfp_endpoint(SimpleNamespace(FriendlyName="Speakers (Realtek(R) Audio)", id="x"))


@pytest.mark.skipif(sys.platform != "win32", reason="Core Audio chỉ có trên Windows")
def test_phone_session_behind_broker_or_vanishing_session(monkeypatch):
    import psutil
    from pycaw.utils import AudioUtilities

    def missing(index):
        if index == 0:
            raise OSError("session removed")
        return SimpleNamespace(QueryInterface=lambda _: session)

    session = SimpleNamespace(GetState=lambda: 1, GetProcessId=lambda: 0,
                              GetSessionIdentifier=lambda: "ep|Microsoft.YourPhone_8wekyb3d8bbwe!App")
    sessions = SimpleNamespace(GetCount=lambda: 2, GetSession=missing)
    endpoint = SimpleNamespace(AudioSessionManager=SimpleNamespace(GetSessionEnumerator=lambda: sessions))
    monkeypatch.setattr(AudioUtilities, "GetAllDevices", lambda **_k: [endpoint])
    assert emergency.phone_audio_active() is True
    session.GetState = lambda: 0
    assert emergency.phone_audio_active() is None  # Chỉ còn một phiên không đọc được.
    session.GetState = lambda: 1
    session.GetProcessId = lambda: 77
    session.GetSessionIdentifier = lambda: ""
    monkeypatch.setattr(psutil, "Process", lambda pid: SimpleNamespace(name=lambda: "YourPhoneAppProxyHost.exe"))
    assert emergency.phone_audio_active() is True
    assert not emergency.is_emergency_process("YourPhoneAppProxyHost.exe")


@pytest.mark.parametrize("control,expected", [
    ("CallControl_EndCallButton", "end"), ("HangUpButton", "end"),
    ("ToggleMute", "mute"), ("MuteNotifications", None),
    ("StartCallButton", None), ("RecentCalls", None), (None, None),
])
def test_nt6_diagnostic_recognizes_only_call_controls(control, expected):
    from tests.network.check_phone_link import button_kind

    assert button_kind(control) == expected


def test_nt6_summary_preserves_unknown_and_changes():
    from tests.network.check_phone_link import summarize

    first = (False, True, None, True, None, "1/34", "0/0")
    last = (False, True, None, False, False, "2/40", "1/1")
    assert summarize([first, first, last]).split() == [
        "KHÔNG", "CÓ", "?", "ĐỔI", "ĐỔI", "1/34,2/40", "0/0,1/1"]


def test_nt6_idle_button_only(monkeypatch, capsys):
    from tests.network import check_phone_link as check

    calls = []
    monkeypatch.setattr(check.sys, "argv", ["check_phone_link.py"])
    monkeypatch.setattr(check.sys, "platform", "win32")
    monkeypatch.setenv("ProgramFiles", "test")
    monkeypatch.setattr(check, "load_sensor", lambda _: None)
    monkeypatch.setattr(check, "CallButtons", lambda: SimpleNamespace(
        pointed_button=lambda: calls.append("point") or "Phone Link"))
    monkeypatch.setattr("builtins.input", lambda _: calls.append("enter"))
    monkeypatch.setattr(check, "sample", lambda *_: (False, False, False, False, None, "1/33", "0/0"))
    check.main()
    assert calls == ["enter", "point", "enter"]
    assert "Điểm Trước: Phone Link" in capsys.readouterr().out
    assert check.owner_type("PhoneExperienceHost.exe") == "Phone Link"
    assert check.owner_type("other.exe") == "Khác"
    assert check.control_type("DialPadButton") == "Bàn phím gọi"
    assert check.control_type("CallContact_1234") == "Gọi"
    assert check.control_type("private_1234") is None


def test_nt6_manual_stages(monkeypatch, capsys):
    from tests.network import check_phone_link as check

    prompts, samples = [], []
    monkeypatch.setattr(check.sys, "argv", ["check_phone_link.py", "--stages"])
    monkeypatch.setattr(check.sys, "platform", "win32")
    monkeypatch.setenv("ProgramFiles", "test")
    monkeypatch.setattr(check, "load_sensor", lambda _: None)
    monkeypatch.setattr(check, "CallButtons", lambda: None)
    monkeypatch.setattr(check.time, "sleep", lambda _: None)
    monkeypatch.setattr("builtins.input", prompts.append)

    def sample(*_):
        samples.append(len(prompts))
        return False, len(prompts) == 2, False, False, None, "1/34", "0/0"

    monkeypatch.setattr(check, "sample", sample)
    check.main()
    rows = capsys.readouterr().out.splitlines()[-3:]
    assert samples == [1] * 4 + [2] * 4 + [3] * 4
    assert [line.split()[0] for line in rows] == ["Trước", "Đang", "Sau"]
    assert [line.split()[3] for line in rows] == ["KHÔNG", "CÓ", "KHÔNG"]


def test_tray_final_check_prevents_lock_and_false_locked_event(monkeypatch, tmp_path):
    pytest.importorskip("tkinter")
    from agent import tray

    key = tmp_path / "desktop.key"
    key.write_text("ab" * 32)
    packets = []

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

        def send_bytes(self, data):
            packets.append(json.loads(data))

        def recv_bytes(self, _limit):
            return b'{"lock": true}'

    monkeypatch.setattr(tray, "Client", lambda *a, **k: Connection())
    monkeypatch.setattr(tray, "_lock_workstation", lambda: pytest.fail("Lock attempted during call"))
    monkeypatch.setattr(tray, "_get_foreground_app_basename", lambda: "study.exe")
    monkeypatch.setattr(emergency, "phone_audio_active", lambda: True)
    bridge = tray.IPCBridge(key)
    bridge.stop_event.wait = lambda _t: len(packets) >= 2 and bridge.stop_event.set()
    bridge._loop()
    assert bridge.connected and not any(p["lock_applied"] for p in packets)
    assert "gọi điện" in bridge.get_child_view()["notices"][0][0]


def test_child_can_read_both_chart_periods_and_all_items():
    pytest.importorskip("tkinter")
    from agent import tray

    bars, lines = [], []
    ui = SimpleNamespace(
        _draw_bar_chart=lambda title, data, *_args: bars.append((title, data)),
        _card=lambda title: title,
        _line=lambda card, line, *a, **k: lines.append((card, line)),
    )
    for tab, label in [("today", "hôm nay"), ("week", "7 ngày qua")]:
        ui.tab = tab
        tray.ChildTrayUI._draw_report(ui, {
            "apps": [{"subject": f"app{i}.exe", "seconds": 60} for i in range(10)],
            "domains": [{"subject": f"d{i}.example", "count": 7} for i in range(10)],
            "usage_by_day": [{"date": "2026-12-07", "seconds": 60}] * 7,
            "usage_by_week": [{"week_start": "2026-12-07", "seconds": 90}] * 4,
        })
        assert label in bars[-4][0]
        assert [len(rows) for _, rows in bars[-4:]] == [10, 10, 7, 4]
    tray.ChildTrayUI._draw_rules(ui, [{"type": "more_time"}] * 7, [{"action": "lock"}] * 10,
                                 {"subject": "lab.example", "reason": "Giờ học", "author": "Mẹ"})
    assert sum(card == "Yêu cầu của em" for card, _ in lines) == 7
    assert sum(card.startswith("Quy tắc") for card, _ in lines) == 10
    assert any("Mẹ" in text for _, text in lines)
