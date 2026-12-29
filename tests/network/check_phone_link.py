"""Thử NT6 thủ công trong phiên ChildLab (v3). Không gọi khóa, không ghi file, không đọc số/tên liên hệ."""
import importlib.util
import os
from pathlib import Path
import sys
import time


PHONE_APPS = {
    "phoneexperiencehost.exe",
    "yourphone.exe",
    "yourphoneappproxyhost.exe",
    "crossdeviceexperiencehost.exe",
    "crossdeviceservice.exe",
}
WINDOW_HOSTS = {
    "applicationframehost.exe": "Khung Windows",
    "shellexperiencehost.exe": "Thông báo Windows",
    "shellhost.exe": "Giao diện Windows",
    "crossdeviceservice.exe": "CrossDevice",
    "crossdeviceexperiencehost.exe": "CrossDevice",
}


def owner_type(name):
    name = (name or "").lower()
    if name in PHONE_APPS:
        return "Phone Link"
    return WINDOW_HOSTS.get(name, "Khác")


def control_type(automation_id):
    """Chỉ xuất loại điều khiển đã biết, không xuất mã giao diện gốc."""
    kind = button_kind(automation_id)
    if kind:
        return {"end": "Cúp", "mute": "Mic"}[kind]
    key = "".join(c for c in (automation_id or "").lower() if c.isalpha())
    if "dial" in key or "keypad" in key:
        return "Bàn phím gọi"
    if "call" in key:
        return "Gọi"
    return None


def button_kind(automation_id):
    """Chỉ trả về loại nút. Không in ID hoặc lấy nội dung cửa sổ."""
    key = "".join(c for c in (automation_id or "").lower() if c.isalpha())
    if any(word in key for word in ("endcall", "callend", "hangup", "hangoff",
                                     "disconnectcall", "terminatecall", "dropcall")):
        return "end"
    if "mute" in key and "notification" not in key and "message" not in key:
        return "mute"
    return None


def _sanitize_aid_token(automation_id):
    """Chỉ giữ nhãn chữ ASCII ngắn của điều khiển giao diện, bỏ số/nội dung riêng."""
    token = "".join(c for c in (automation_id or "") if c.isascii() and (c.isalpha() or c in "_-"))
    return token[:32] if token else ""


class CallButtons:
    """Chỉ kiểm tra nút của cửa sổ Phone Link trong phiên Windows hiện tại."""

    def __init__(self):
        import comtypes
        from comtypes import client, gen

        # Bản Python trong Program Files có thể không có thư mục gen ghi được.
        gen.__path__ = [str(Path(comtypes.__file__).parent / "gen")]
        client.gen_dir = None
        api = client.GetModule(str(Path(os.environ["SystemRoot"]) / "System32/UIAutomationCore.dll"))
        self.ui = client.CreateObject(api.CUIAutomation, interface=api.IUIAutomation)
        self.api = api
        self.scope = api.TreeScope_Descendants
        self.buttons = self.ui.CreatePropertyCondition(api.UIA_ControlTypePropertyId, api.UIA_ButtonControlTypeId)
        # So khớp nhãn cố định tại Windows, không lấy tên liên hệ hoặc tên cửa sổ.
        self.targets = {}
        for kind, labels in (
            ("end", ("End call", "End Call", "Hang up", "Kết thúc cuộc gọi", "Cúp máy", "Gác máy")),
            ("mute", ("Mute", "Unmute", "Mute microphone", "Tắt tiếng", "Bật tiếng", "Tắt micrô")),
        ):
            cond = self.ui.CreatePropertyCondition(api.UIA_NamePropertyId, labels[0])
            for label in labels[1:]:
                cond = self.ui.CreateOrCondition(cond, self.ui.CreatePropertyCondition(api.UIA_NamePropertyId, label))
            self.targets[kind] = self.ui.CreateAndCondition(self.buttons, cond)

    def inspect_point(self, x, y):
        """Kiểm tra một vị trí do người thử chỉ định. Không bấm hoặc đọc văn bản."""
        import psutil
        import win32gui
        import win32process

        def owner(pid):
            return owner_type(psutil.Process(pid).name()) if pid else "Khác"

        hwnd = win32gui.WindowFromPoint((x, y))
        if not hwnd:
            return "Không thấy cửa sổ"
        host = owner(win32process.GetWindowThreadProcessId(hwnd)[1])
        if host == "Khác":
            return "Khác | Hãy đặt chuột trên Phone Link"
        item = self.ui.ElementFromPoint(self.api.tagPOINT(x, y))
        walker = self.ui.RawViewWalker
        trail = []
        for _ in range(7):
            if not item:
                break
            app = owner(item.CurrentProcessId)
            if app == "Khác":
                break
            if not trail or app != trail[-1]:
                trail.append(app)
            kind = control_type(item.CurrentAutomationId)
            if item.CurrentControlType == self.api.UIA_ButtonControlTypeId:
                status = "bật" if item.CurrentIsEnabled else "mờ"
                return f"{host} | {'/'.join(trail)} | Nút {status} | {kind or 'Chưa rõ loại'}"
            if kind:
                return f"{host} | {'/'.join(trail)} | Điều khiển {kind}"
            item = walker.GetParentElement(item)
        return f"{host} | Không tìm thấy nút tại điểm này"

    def pointed_button(self):
        import win32gui

        return self.inspect_point(*win32gui.GetCursorPos())

    def sample(self, collect_tokens=False):
        import psutil
        import win32gui
        import win32process

        pids = {p.pid for p in psutil.process_iter(["name"])
                if (p.info["name"] or "").lower() in PHONE_APPS}
        handles = []

        def collect(hwnd, _):
            if win32gui.IsWindowVisible(hwnd) and win32process.GetWindowThreadProcessId(hwnd)[1] in pids:
                handles.append(hwnd)
            return True

        win32gui.EnumWindows(collect, None)
        found = set()
        tokens = set()
        total = 0
        for hwnd in handles:
            root = self.ui.ElementFromHandle(hwnd)
            buttons = root.FindAll(self.scope, self.buttons)
            total += buttons.Length
            for i in range(buttons.Length):
                button = buttons.GetElement(i)
                if button.CurrentIsEnabled:
                    aid = button.CurrentAutomationId
                    found.add(button_kind(aid))
                    if collect_tokens:
                        tok = _sanitize_aid_token(aid)
                        if tok:
                            tokens.add(tok)
            for kind, target in self.targets.items():
                if kind not in found:
                    button = root.FindFirst(self.scope, target)
                    if button and button.CurrentIsEnabled:
                        found.add(kind)
        if not total:
            res = (len(handles), total, None, None)
        else:
            res = (len(handles), total, "end" in found, "mute" in found)
        return (*res, tokens) if collect_tokens else res


def load_sensor(path):
    spec = importlib.util.spec_from_file_location("phone_sensor", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _classify_consent_subkey(name):
    low = (name or "").lower()
    if "yourphone" in low or "phoneexperience" in low:
        return "PhoneLink"
    if "crossdevice" in low:
        return "CrossDevice"
    if "phonesvc" in low or "bthhf" in low:
        return "Telephony"
    return "Other"


def active_consent_apps():
    """Đọc các mục đang dùng micro/cuộc gọi trong HKCU và HKLM (ẩn danh theo nhóm)."""
    import winreg

    active = set()
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for cap in ("microphone", "phoneCall"):
            base = rf"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\{cap}"
            for suffix in ("", r"\NonPackaged"):
                try:
                    with winreg.OpenKey(root, base + suffix, 0, winreg.KEY_READ) as parent:
                        count = winreg.QueryInfoKey(parent)[0]
                        for idx in range(count):
                            sub = winreg.EnumKey(parent, idx)
                            if sub == "NonPackaged":
                                continue
                            try:
                                with winreg.OpenKey(parent, sub, 0, winreg.KEY_QUERY_VALUE) as h:
                                    start = winreg.QueryValueEx(h, "LastUsedTimeStart")[0]
                                    stop = winreg.QueryValueEx(h, "LastUsedTimeStop")[0]
                                    if start and not stop:
                                        active.add(f"{cap}:{_classify_consent_subkey(sub)}")
                            except OSError:
                                continue
                except OSError:
                    continue
    return sorted(active)


def mic_indicator():
    """Tín hiệu đối chiếu riêng cho Phone Link của chính người chạy, chỉ trong bài thử."""
    import winreg

    key = (r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager"
           r"\ConsentStore\microphone\Microsoft.YourPhone_8wekyb3d8bbwe")
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_QUERY_VALUE) as handle:
            start = winreg.QueryValueEx(handle, "LastUsedTimeStart")[0]
            stop = winreg.QueryValueEx(handle, "LastUsedTimeStop")[0]
            return bool(start and not stop)
    except OSError:
        return None


def active_hfp_endpoints():
    """Chỉ đếm thiết bị âm thanh đang hoạt động theo nhóm Bluetooth/HFP (không in tên thiết bị cá nhân)."""
    try:
        import pythoncom
        from pycaw.constants import DEVICE_STATE, EDataFlow
        from pycaw.utils import AudioUtilities
    except ImportError:
        return set()

    found = set()
    pythoncom.CoInitialize()
    try:
        for flow_name, flow_val in (("Render", EDataFlow.eRender.value), ("Capture", EDataFlow.eCapture.value)):
            try:
                devices = AudioUtilities.GetAllDevices(data_flow=flow_val, device_state=DEVICE_STATE.ACTIVE.value)
            except Exception:
                continue
            for dev in devices:
                name = str(getattr(dev, "FriendlyName", "") or "").lower()
                dev_id = str(getattr(dev, "id", "") or "").lower()
                if "hands-free hf audio" in name or "bthhfenum" in dev_id:
                    found.add(f"{flow_name}:HFP-Phone")
                elif "hands-free" in name or "bluetooth" in name:
                    found.add(f"{flow_name}:BT-Audio")
    finally:
        pythoncom.CoUninitialize()
    return found


def audio_counts():
    """Đếm phiên đang hoạt động trên máy, không lấy tên ứng dụng hay dữ liệu âm thanh."""
    from pycaw.constants import AudioSessionState, DEVICE_STATE, EDataFlow
    from pycaw.utils import AudioUtilities

    counts = []
    for direction in (EDataFlow.eCapture, EDataFlow.eRender):
        try:
            devices = AudioUtilities.GetAllDevices(data_flow=direction.value,
                                                    device_state=DEVICE_STATE.ACTIVE.value)
            total = 0
            for device in devices:
                items = device.AudioSessionManager.GetSessionEnumerator()
                total += sum(items.GetSession(i).GetState() == AudioSessionState.Active
                             for i in range(items.GetCount()))
            counts.append(str(total) if devices else "?")
        except Exception:
            counts.append("?")
    return "/".join(counts)


def sample(installed, candidate, monitor, duck=None):
    old = installed.phone_audio_active()
    new_audio = candidate.phone_audio_active()
    duck_active = duck.is_active() if duck is not None else False
    new = True if duck_active else new_audio
    windows, count, hangup, mute = "?", "?", None, None
    if monitor:
        try:
            windows, count, hangup, mute = monitor.sample()
        except Exception:
            pass  # Cửa sổ có thể đã đổi trong lúc đọc.
    return old, new, hangup, mute, mic_indicator(), f"{windows}/{count}", audio_counts()


def summarize(rows):
    def label(values):
        states = set(values)
        if states == {None}:
            return "?"
        if states == {True}:
            return "CÓ"
        if states == {False}:
            return "KHÔNG"
        return "ĐỔI"

    columns = list(zip(*rows))
    flags = [label(values) for values in columns[:5]]
    counts = [",".join(dict.fromkeys(values)) for values in columns[5:]]
    return " ".join(f"{v:5}" for v in flags) + f" {counts[0]:10} {counts[1]}"


def main():
    if sys.platform != "win32":
        raise SystemExit("Cần chạy trên Windows.")
    installed = load_sensor(Path(os.environ["ProgramFiles"]) / "OpenGuardKids/agent/emergency.py")
    candidate = load_sensor(Path(__file__).resolve().parents[2] / "agent/emergency.py")
    print("NT6 v3 | Không bấm Khóa. Không ghi âm, không lưu số điện thoại hay kết quả.")
    try:
        monitor = CallButtons()
    except Exception as exc:
        print("Không khởi tạo được bộ kiểm tra nút:", type(exc).__name__)
        monitor = None
    once = "--once" in sys.argv
    if not once and "--stages" not in sys.argv:
        print("Kiểm tra khi chưa gọi. Mở Phone Link > Cuộc gọi, để trống ô số.")
        print("Đặt hai cửa sổ cạnh nhau. Bấm vào cửa sổ đen để bàn phím ở đây.")
        print("Chỉ di chuột lên nút gọi dưới bàn phím số. KHÔNG nhấp chuột.")
        input("Nhấn Enter để kiểm tra đúng vị trí đó một lần.")
        try:
            point = monitor.pointed_button() if monitor else "Không có bộ đọc nút"
        except Exception as exc:
            point = f"Chưa đọc được ({type(exc).__name__})"
        print("Điểm Trước:", point, flush=True)
        print("Cài   Thử   Cúp   Tắt   Mic   Cửa/nút    Vào/ra")
        print(summarize([sample(installed, candidate, monitor)]))
        input("Đã xong. Chụp riêng cửa sổ đen rồi nhấn Enter để đóng.")
        return

    duck = None
    if candidate is not None and hasattr(candidate, "CallDuckMonitor"):
        try:
            duck = candidate.CallDuckMonitor()
            duck.start()
        except Exception:
            duck = None

    steps = [
        ("Trước", "1. Mở Phone Link > Cuộc gọi, chưa gọi. Nhấn Enter rồi đợi bước 2."),
        ("Đang", "2. Gọi thử có đồng ý qua PC. Khi nghe và nói được qua PC, nhấn Enter. Giữ đến bước 3."),
        ("Sau", "3. Cúp máy, đợi 10 giây rồi nhấn Enter."),
    ]
    if once:
        steps = [("Thử", "")]

    result = []
    stage_tokens = {}
    stage_hfp = {}
    stage_consent = {}
    stage_duck = {}
    try:
        for phase, prompt in steps:
            if not once:
                input(prompt)
                print("Đang đo, giữ nguyên trạng thái...", flush=True)
            start = time.strftime("%H:%M:%S")
            rows = [sample(installed, candidate, monitor, duck) if duck is not None else sample(installed, candidate, monitor)]
            if not once:
                for _ in range(3):
                    time.sleep(1)
                    rows.append(sample(installed, candidate, monitor, duck) if duck is not None else sample(installed, candidate, monitor))
            result.append(f"{phase:6} {start} {summarize(rows)}")
            if duck is not None:
                stage_duck[phase] = duck.diagnostic_snapshot()
            stage_hfp[phase] = active_hfp_endpoints()
            stage_consent[phase] = active_consent_apps()
            if monitor:
                try:
                    stage_tokens[phase] = monitor.sample(collect_tokens=True)[-1]
                except Exception:
                    stage_tokens[phase] = set()
    finally:
        if duck is not None:
            duck.stop()

    if stage_duck:
        print("\nDuckNotification (phone_active, endpoints_reg, kinds_seen):")
        for phase, info in stage_duck.items():
            print(f"  {phase:6}: active={info[0]} | endpoints={info[1]} | kinds={','.join(info[2]) or '-'}")
    if "Trước" in stage_hfp and "Đang" in stage_hfp:
        new_hfp = sorted(stage_hfp["Đang"] - stage_hfp["Trước"])
        print("HFP/BT mới lúc Đang:", ", ".join(new_hfp) if new_hfp else "Không đổi")
    if "Đang" in stage_consent:
        print("ConsentStore đang bật lúc Đang:", ", ".join(stage_consent["Đang"]) if stage_consent["Đang"] else "Không có")
    if "Trước" in stage_tokens and "Đang" in stage_tokens:
        added_ui = sorted(stage_tokens["Đang"] - stage_tokens["Trước"])
        print("UIA button mới lúc Đang:", ", ".join(added_ui[:12]) if added_ui else "Không đổi")
    print("\nNT6 v3 | Cài = bản trong Program Files, Thử = bản repo (WASAPI + DuckNotification).")
    print("Cúp, Tắt = nút UIA. ? = thiếu dữ liệu. ĐỔI = các mẫu khác nhau.")
    print("Mốc    Giờ      Cài   Thử   Cúp   Tắt   Mic   Cửa/nút    Vào/ra")
    print("\n".join(result))
    if not once:
        input("Chụp bảng trên. Nhấn Enter để đóng.")


if __name__ == "__main__":
    main()
