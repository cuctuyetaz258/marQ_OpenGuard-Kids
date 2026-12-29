"""Ứng dụng gọi khẩn cấp và số cần gọi (NT6). Tên miền miễn chặn: filters/data/exempt_domains.txt."""
from __future__ import annotations

import re
import sys
import threading

# Chỉ ứng dụng GỌI ĐIỆN của Windows (Phone Link). Không đưa explorer.exe, taskmgr.exe... vào đây:
# khóa Windows không tắt chương trình nào, còn miễn khóa cho chúng thì trẻ chỉ cần bấm ra desktop
# là máy không bao giờ khóa. Bàn phím ảo, kính lúp, trình đọc có sẵn ở màn hình khóa của Windows.
EMERGENCY_PROCESSES = {
    "yourphone.exe",
    "phoneexperiencehost.exe",
}
# Thành phần phụ của gói Microsoft.YourPhone và CrossDevice chỉ dùng để nhận diện phiên âm thanh.
# Không cấp thời gian quay số cho cửa sổ của tiến trình phụ.
_PHONE_AUDIO_PROCESSES = EMERGENCY_PROCESSES | {
    "yourphoneappproxyhost.exe",
    "crossdeviceexperiencehost.exe",
    "crossdeviceservice.exe",
}
_TELEPHONY_KEYWORDS = (
    "phonesvc",
    "bthhfaud",
    "bthhfenum",
    "btagservice",
    "hands-free hf audio",
)
# Khoảng chờ mở ứng dụng và quay số. Khi có phiên âm thanh đang hoạt động hoặc luồng
# giao tiếp điện thoại (ducking), khay còn kiểm tra riêng ngay trước LockWorkStation,
# kể cả khi ứng dụng ở nền.
EMERGENCY_CALL_SECONDS = 300

EMERGENCY_NUMBERS_INFO = (
    "Nếu em cần giúp đỡ khẩn cấp, hãy gọi ngay:\n"
    "• Tổng đài Bảo vệ Trẻ em: 111 (miễn phí, 24/7)\n"
    "• Cấp cứu: 115  |  Cảnh sát: 113  |  Cứu hỏa: 114"
)


def is_emergency_process(name: str) -> bool:
    return isinstance(name, str) and name.strip().lower() in EMERGENCY_PROCESSES


def _phone_app_running() -> bool:
    try:
        import psutil
    except ImportError:
        return False
    try:
        for proc in psutil.process_iter(["name"]):
            name = (proc.info.get("name") or "").lower()
            if name in EMERGENCY_PROCESSES:
                return True
    except Exception:
        return False
    return False


def phone_audio_active() -> bool | None:
    """Chỉ đọc trạng thái phiên Core Audio, không mở luồng, không đọc nội dung hay số gọi."""
    if sys.platform != "win32":
        return False

    try:
        from _ctypes import COMError
        import pythoncom
    except ImportError:
        return None
    try:
        pythoncom.CoInitialize()
        try:
            return _scan_phone_sessions()
        finally:
            pythoncom.CoUninitialize()
    except (ImportError, COMError, pythoncom.com_error, OSError, AttributeError):
        return None


def _phone_session_id(identifier: str) -> bool:
    """Nhận diện gói Phone Link / CrossDevice / telephony của phiên Core Audio, không lưu định danh."""
    raw = (identifier or "").lower()
    if not raw:
        return False
    if any(token in raw for token in _TELEPHONY_KEYWORDS):
        return True
    app = raw.split("|", 1)[-1].split("%b{", 1)[0]
    if app == "microsoft.yourphone_8wekyb3d8bbwe!app":
        return True
    if re.match(r"^microsoftwindows\.crossdevice_[a-z0-9]+![a-z0-9_.-]+$", app):
        return True
    folder, _, name = app.rpartition("\\")
    if name not in _PHONE_AUDIO_PROCESSES:
        return False
    return bool(
        re.search(
            r"\\windowsapps\\microsoft\.yourphone_[0-9.]+_(?:x64|x86|arm64|neutral)__8wekyb3d8bbwe$",
            folder,
        )
        or re.search(
            r"\\windowsapps\\microsoftwindows\.crossdevice_[0-9.]+_(?:x64|x86|arm64|neutral)__[a-z0-9]+$",
            folder,
        )
    )


def _is_system_telephony_session_id(identifier: str) -> bool:
    """Phiên giao tiếp trống hoặc do svchost/hệ thống phát sinh khi PhoneSvc/HFP chạy ở Session 0."""
    raw = (identifier or "").strip().lower()
    if not raw:
        return True
    app = raw.split("|", 1)[-1].split("%b{", 1)[0]
    if not app or app == "{00000000-0000-0000-0000-000000000000}":
        return True
    return app.endswith(r"\windows\system32\svchost.exe") or app.endswith(r"\windows\system32\audiodg.exe")


def classify_duck_session(identifier: str) -> str:
    """Phân loại ẩn danh nguồn sự kiện ducking, không xuất đường dẫn hay thông tin riêng."""
    raw = (identifier or "").lower()
    if any(token in raw for token in _TELEPHONY_KEYWORDS):
        return "Telephony"
    if _phone_session_id(raw):
        return "PhoneLink"
    if _is_system_telephony_session_id(raw):
        return "System"
    return "Other"


def _is_phone_duck_session(identifier: str, phone_running: bool | None = None) -> bool:
    """Chỉ chấp nhận luồng giao tiếp từ Phone Link / HFP / PhoneSvc, chặn ứng dụng khác né khóa."""
    if _phone_session_id(identifier):
        return True
    if _is_system_telephony_session_id(identifier):
        return _phone_app_running() if phone_running is None else bool(phone_running)
    return False


def _is_phone_hfp_endpoint(device) -> bool:
    """Phân biệt thiết bị Hands-Free HF Audio của điện thoại với tai nghe Bluetooth thông thường."""
    friendly = str(getattr(device, "FriendlyName", "") or "").lower()
    dev_id = str(getattr(device, "id", "") or "").lower()
    return "hands-free hf audio" in friendly or "bthhfenum" in dev_id


def _phone_session_active(session, is_hfp_phone_endpoint: bool = False) -> bool | None:
    import psutil
    from _ctypes import COMError
    from pycaw.constants import AudioSessionState

    if session.GetState() != AudioSessionState.Active:
        return False
    if is_hfp_phone_endpoint:
        return True
    unknown = False
    try:
        pid = session.GetProcessId()
        if pid and psutil.Process(pid).name().lower() in _PHONE_AUDIO_PROCESSES:
            return True
    except (psutil.AccessDenied, COMError, OSError):
        unknown = True
    except psutil.NoSuchProcess:
        pass
    # Phiên dùng chung có thể trả về tiến trình trung gian hoặc không có PID.
    try:
        if _phone_session_id(session.GetSessionIdentifier()):
            return True
    except (COMError, OSError, AttributeError):
        pass
    return None if unknown else False


def _scan_phone_sessions() -> bool | None:
    from _ctypes import COMError
    from pycaw.api.audiopolicy import IAudioSessionControl2
    from pycaw.constants import DEVICE_STATE
    from pycaw.utils import AudioUtilities

    # Tai nghe Bluetooth và đầu ra cuộc gọi có thể khác loa mặc định.
    devices = AudioUtilities.GetAllDevices(device_state=DEVICE_STATE.ACTIVE.value)
    unknown = not devices
    for device in devices:
        is_hfp_phone = _is_phone_hfp_endpoint(device)
        try:
            sessions = device.AudioSessionManager.GetSessionEnumerator()
            count = sessions.GetCount()
        except (COMError, OSError, AttributeError):
            unknown = True
            continue
        for index in range(count):
            try:
                session = sessions.GetSession(index).QueryInterface(IAudioSessionControl2)
                active = _phone_session_active(session, is_hfp_phone_endpoint=is_hfp_phone)
                if active is True:
                    return True
                if active is None:
                    unknown = True
            except (COMError, OSError, AttributeError):
                # Một phiên biến mất không được làm mất các phiên sau trên cùng thiết bị.
                unknown = True
    return None if unknown else False


class CallDuckMonitor:
    """Lắng nghe IAudioVolumeDuckNotification cho luồng cuộc gọi Windows (gồm Bluetooth HFP/PhoneSvc).

    Chỉ giữ khóa phân loại tạm trong RAM; không ghi âm, không lưu số điện thoại hay tên liên hệ.
    """

    def __init__(self, refresh_seconds: float = 10.0):
        self._refresh_seconds = refresh_seconds
        self._lock = threading.Lock()
        self._active_sessions: dict[str, bool] = {}  # session_key -> requires_phone_running
        self._any_duck_kinds: set[str] = set()
        self._registered_count = 0
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if sys.platform != "win32":
            return
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop.clear()
            self._ready.clear()
            self._thread = threading.Thread(target=self._run, name="nt6-duck-monitor", daemon=True)
            self._thread.start()
        self._ready.wait(1.5)

    def stop(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread and thread.is_alive():
            thread.join(2.0)

    def on_duck(self, session_id: str, count_comm: int = 1, phone_running: bool | None = None) -> None:
        key = (session_id or "").strip().lower()
        kind = classify_duck_session(key)
        with self._lock:
            self._any_duck_kinds.add(kind)
            if _is_phone_duck_session(key, phone_running=phone_running):
                requires_phone = _is_system_telephony_session_id(key) and not _phone_session_id(key)
                self._active_sessions[key] = requires_phone

    def on_unduck(self, session_id: str) -> None:
        key = (session_id or "").strip().lower()
        with self._lock:
            if key in self._active_sessions:
                del self._active_sessions[key]
            elif not key or len(self._active_sessions) == 1:
                self._active_sessions.clear()

    def is_active(self, phone_running: bool | None = None) -> bool:
        with self._lock:
            if not self._active_sessions:
                return False
            entries = list(self._active_sessions.items())
        if any(not req for _, req in entries):
            return True
        running = _phone_app_running() if phone_running is None else bool(phone_running)
        if not running:
            with self._lock:
                for key, req in entries:
                    if req:
                        self._active_sessions.pop(key, None)
            return False
        return True

    def diagnostic_snapshot(self) -> tuple[bool, int, tuple[str, ...]]:
        """Chỉ dùng cho công cụ kiểm tra cục bộ: (phone_active, endpoints_registered, duck_kinds)."""
        active = self.is_active()
        with self._lock:
            return active, self._registered_count, tuple(sorted(self._any_duck_kinds))

    def _run(self) -> None:
        try:
            import comtypes
            from comtypes import COMObject
            import pythoncom
            from pycaw.api.audiopolicy import IAudioSessionManager2, IAudioVolumeDuckNotification
            from pycaw.api.mmdeviceapi import IMMDeviceEnumerator
            from pycaw.constants import CLSID_MMDeviceEnumerator, DEVICE_STATE, EDataFlow
        except ImportError:
            self._ready.set()
            return

        monitor = self

        class _DuckSink(COMObject):
            _com_interfaces_ = [IAudioVolumeDuckNotification]

            def OnVolumeDuckNotification(self, session_id, count_comm):
                try:
                    monitor.on_duck(session_id or "", int(count_comm))
                except Exception:
                    pass
                return 0

            def OnVolumeUnduckNotification(self, session_id):
                try:
                    monitor.on_unduck(session_id or "")
                except Exception:
                    pass
                return 0

        try:
            pythoncom.CoInitializeEx(pythoncom.COINIT_MULTITHREADED)
        except Exception:
            self._ready.set()
            return

        registered: dict[str, tuple[object, object, object]] = {}
        try:
            enumerator = comtypes.CoCreateInstance(
                CLSID_MMDeviceEnumerator, IMMDeviceEnumerator, comtypes.CLSCTX_INPROC_SERVER
            )
            while not self._stop.is_set():
                self._sync_endpoints(enumerator, registered, _DuckSink, IAudioSessionManager2,
                                     IAudioVolumeDuckNotification, DEVICE_STATE, EDataFlow)
                self._ready.set()
                self._stop.wait(self._refresh_seconds)
        except Exception:
            self._ready.set()
        finally:
            for mgr, _sink, ptr in list(registered.values()):
                try:
                    mgr.UnregisterDuckNotification(ptr)
                except Exception:
                    pass
            registered.clear()
            with self._lock:
                self._registered_count = 0
            try:
                pythoncom.CoUninitialize()
            except Exception:
                pass

    def _sync_endpoints(self, enumerator, registered, sink_cls, mgr_iface, duck_iface,
                        device_state, data_flow) -> None:
        import comtypes

        current_ids: set[str] = set()
        try:
            collection = enumerator.EnumAudioEndpoints(data_flow.eRender.value, device_state.ACTIVE.value)
            count = collection.GetCount()
        except Exception:
            return
        for idx in range(count):
            try:
                dev = collection.Item(idx)
                dev_id = dev.GetId()
                current_ids.add(dev_id)
                if dev_id in registered:
                    continue
                mgr = dev.Activate(mgr_iface._iid_, comtypes.CLSCTX_ALL, None).QueryInterface(mgr_iface)
                sink = sink_cls()
                ptr = sink.QueryInterface(duck_iface)
                mgr.RegisterDuckNotification(None, ptr)
                registered[dev_id] = (mgr, sink, ptr)
            except Exception:
                continue
        for stale_id in [k for k in registered if k not in current_ids]:
            mgr, _sink, ptr = registered.pop(stale_id)
            try:
                mgr.UnregisterDuckNotification(ptr)
            except Exception:
                pass
        with self._lock:
            self._registered_count = len(registered)


class PhoneCallGuard:
    """Giữ quyết định tại khay hoặc dịch vụ. Không lưu hoặc gửi trạng thái âm thanh qua IPC."""

    def __init__(self, duck_monitor: CallDuckMonitor | None = None, defer_on_unknown: bool = True):
        self.active = False
        self.inactive_since: float | None = None
        self._duck = duck_monitor
        self._owns_duck = False
        self._defer_on_unknown = defer_on_unknown

    def start(self) -> None:
        if self._duck is None and sys.platform == "win32":
            self._duck = CallDuckMonitor()
            self._owns_duck = True
        if self._duck is not None:
            self._duck.start()

    def stop(self) -> None:
        if self._owns_duck and self._duck is not None:
            self._duck.stop()

    def clear_if_idle(self) -> None:
        if self._duck is not None and self._duck.is_active():
            return
        self.active = False
        self.inactive_since = None

    def defer_lock(self, foreground: str, now: float) -> bool:
        if self._duck is not None and self._duck.is_active():
            self.active = True
            self.inactive_since = None
            return True
        audio = phone_audio_active()
        if audio is True:
            self.active = True
            self.inactive_since = None
        elif audio is None:
            if not self._defer_on_unknown:
                return self.active
            # Giữ cuộc gọi đã phát hiện khi mất thiết bị hoặc không đọc được trạng thái.
            self.inactive_since = None
            return self.active or is_emergency_process(foreground)
        elif self.active:
            # Tránh khóa giữa lúc chuyển tai nghe. Phải thấy âm thanh ngừng liên tục.
            if self.inactive_since is None:
                self.inactive_since = now
            if now - self.inactive_since >= 3:
                self.active = False
        return self.active
