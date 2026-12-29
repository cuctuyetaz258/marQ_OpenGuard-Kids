"""OpenGuard Kids - giao diện cho trẻ (NT1, NT5, NT6): biểu tượng khay, cửa sổ thông tin, IPC.

Biểu tượng khay hệ thống là bắt buộc: nếu không hiện được, chương trình thoát mà không kết nối
service, và service tự dừng (đề bài F5: "Nếu không thể hiển thị biểu tượng, agent phải tự dừng").
"""
from __future__ import annotations

import ctypes
import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
import uuid
from pathlib import Path
from tkinter import messagebox
from typing import Callable

# Hỗ trợ chạy trực tiếp: python agent/tray.py
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from agent.audit_text import answers, describe, number, reason_line, who
from agent.desktop_ipc import connect as Client
from agent.emergency import EMERGENCY_NUMBERS_INFO, PhoneCallGuard

BG = "#f2f6f4"
CARD = "#ffffff"
GREEN = "#146c56"
GREEN_LIGHT = "#d9efe6"
AMBER = "#c87a19"
RED = "#b83b33"
TEXT = "#20323a"
MUTED = "#61716d"

PROGRAM_DATA = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "OpenGuardKids"
IPC_ADDRESS = ("127.0.0.1", 49723)
MAX_REPLY = 1 << 20
ICON_WAIT_SECONDS = 90  # lần đăng nhập đầu, Windows dựng thanh taskbar chậm; phải ngắn hơn TRAY_START_SECONDS
ICON_TOOLTIP = "OpenGuard Kids đang chạy"
POPUP_REPEAT_SECONDS = 30  # cùng một thông báo không bật lại dồn dập


def _get_idle_seconds() -> float:
    """Trả về số giây không có thao tác bàn phím/chuột trên Windows."""
    if sys.platform != "win32":
        return 0.0
    try:
        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

        lii = LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
            # Hai mốc đều là DWORD, kể cả khi GetTickCount đã quay về 0.
            millis = (ctypes.windll.kernel32.GetTickCount() - lii.dwTime) & 0xFFFFFFFF
            return millis / 1000.0
    except Exception:
        pass
    return 0.0


def _session_info() -> tuple[int, int] | None:
    """(trạng thái phiên, cờ khóa) của phiên hiện tại, hỏi Windows qua WTSSessionInfoEx."""
    wts = ctypes.windll.wtsapi32
    buffer, size = ctypes.c_void_p(), ctypes.c_ulong()
    if not wts.WTSQuerySessionInformationW(None, -1, 25, ctypes.byref(buffer), ctypes.byref(size)):
        return None
    try:
        if size.value < 20:
            return None
        # WTSINFOEXW: Level (0), đệm (4), SessionId (8), SessionState (12), SessionFlags (16)
        level, _, _, state, flags = (ctypes.c_long * 5).from_address(buffer.value)
        return (state, flags) if level == 1 else None
    finally:
        wts.WTSFreeMemory(buffer)


def _is_workstation_locked() -> bool:
    """Máy đang khóa, hoặc trẻ đã chuyển sang tài khoản Windows khác.

    Không thể chỉ xem cửa sổ đang mở: khi màn hình khóa của Windows 11 vừa hiện và chưa ai bấm phím,
    nó cũng là một cửa sổ bình thường (LockApp.exe).
    """
    if sys.platform != "win32":
        return False
    try:
        info = _session_info()
        if info and info[1] in (0, 1):    # 0: đang khóa, 1: đang mở
            return info[1] == 0 or info[0] != 0  # trạng thái 0: phiên đang được dùng
        return ctypes.windll.user32.GetForegroundWindow() == 0
    except Exception:
        return False


def _get_foreground_app_basename() -> str:
    """Chỉ lấy tên tệp thực thi (basename .exe), KHÔNG lấy tiêu đề cửa sổ hay đường dẫn (NT2)."""
    if sys.platform != "win32":
        return ""
    try:
        import psutil

        hwnd = ctypes.windll.user32.GetForegroundWindow()
        if not hwnd:
            return ""
        pid = ctypes.c_ulong()
        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return ""
        name = psutil.Process(pid.value).name()
        return name[:100] if isinstance(name, str) else ""
    except Exception:
        return ""


def _lock_workstation() -> bool:
    """Yêu cầu Windows khóa màn hình khi hết hạn mức / ngoài khung giờ."""
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.user32.LockWorkStation())
    except Exception:
        return False


def _work_area(root) -> tuple[int, int, int, int]:
    """Vùng màn hình không tính taskbar: (trái, trên, phải, dưới)."""
    if sys.platform == "win32":
        try:
            rect = (ctypes.c_long * 4)()
            if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, rect, 0):  # SPI_GETWORKAREA
                return tuple(rect)
        except Exception:
            pass
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


def _bottom_right(area, width: int, height: int, gap: int = 12) -> tuple[int, int]:
    """Góc trên bên trái của cửa sổ khi đặt sát góc dưới bên phải, không tràn ra ngoài màn hình."""
    left, top, right, bottom = area
    return max(left, right - width - gap), max(top, bottom - height - gap)


class IPCBridge:
    """Kết nối bền bỉ với Windows Service tại 127.0.0.1:49723 bằng desktop.key."""

    def __init__(self, key_path: Path = PROGRAM_DATA / "desktop.key", address=IPC_ADDRESS):
        self.key_path = key_path
        self.address = address
        self.pending_requests: queue.Queue[dict] = queue.Queue()
        self.latest_status: dict = {}
        self.connected = False
        self.lock = threading.Lock()
        # Service chỉ gửi mỗi thông báo MỘT lần, còn giao diện vẽ lại chậm hơn nhịp IPC.
        # Phải giữ lại ở đây cho tới khi giao diện lấy, nếu không sẽ mất thông báo.
        self._notices: list[tuple[str, str, str]] = []  # lý do, người đặt, mục bị chặn
        self._warnings: list[int] = []
        self._last_reason = ""
        self._lock_applied = False  # đã khóa máy, cần báo lại để service ghi sự kiện "locked"
        self._calls = PhoneCallGuard()
        self.stop_event = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def start(self) -> None:
        self._calls.start()
        self._thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        self._calls.stop()

    def enqueue_request(self, req_type: str, subject: str = "") -> str:
        """Đưa yêu cầu ('more_time' hoặc 'wrong_block' kèm mục bị chặn) vào hàng đợi gửi service."""
        req_id = str(uuid.uuid4())
        self.pending_requests.put({"request": req_type, "request_id": req_id, "subject": subject})
        return req_id

    def _receive(self, reply: dict) -> None:
        reason = reply.get("reason") or ""
        with self.lock:
            self.latest_status = reply
            if reason and reason != self._last_reason:
                self._notices.append((reason, reply.get("author") or "hệ thống", reply.get("subject") or ""))
            self._last_reason = reason
            self._warnings.extend(reply.get("warnings") or [])

    def get_child_view(self) -> dict:
        """Dữ liệu cho giao diện. Thông báo và cảnh báo chỉ được trả ra một lần."""
        with self.lock:
            status = dict(self.latest_status)
            notices, self._notices = self._notices, []
            warnings, self._warnings = self._warnings, []
        report = status.get("report") or {}
        if not isinstance(report, dict):
            report = {}
        view = dict(report)
        view.setdefault("online", status.get("online", False))
        view["connected_service"] = self.connected
        view["remaining"] = status.get("remaining")
        view["grace"] = status.get("grace", 0)
        view["notices"] = notices
        view["warnings"] = warnings
        view["queued"] = status.get("queued") or []
        view["last_block"] = status.get("last_block") or ""
        view["block_detail"] = status.get("block_detail") or {}
        return view

    def _read_authkey(self) -> bytes:
        return bytes.fromhex(self.key_path.read_text(encoding="utf-8").strip())

    def _loop(self) -> None:
        while not self.stop_event.is_set():
            req = None
            try:
                authkey = self._read_authkey()
                packet = {
                    "idle": _get_idle_seconds(),
                    "locked": _is_workstation_locked(),
                    "app": _get_foreground_app_basename(),
                    "lock_applied": self._lock_applied,
                }
                try:
                    req = self.pending_requests.get_nowait()
                    packet.update(req)
                except queue.Empty:
                    pass

                with Client(self.address, authkey=authkey) as conn:
                    conn.send_bytes(json.dumps(packet).encode("utf-8"))
                    reply = json.loads(conn.recv_bytes(MAX_REPLY).decode("utf-8"))

                if isinstance(reply, dict):
                    self._lock_applied = False
                    if reply.get("lock"):
                        if self._calls.defer_lock(packet["app"], time.monotonic()):
                            reply["reason"] = "Máy sẽ chờ em gọi điện xong rồi mới khóa."
                            reply["author"] = "OpenGuard Kids"
                        else:
                            self._lock_applied = _lock_workstation()
                    else:
                        self._calls.clear_if_idle()
                    self._receive(reply)
                    self.connected = True
            except Exception:
                self.connected = False
                # Nếu gửi request thất bại, đưa lại vào hàng đợi để không mất yêu cầu
                if req is not None:
                    self.pending_requests.put(req)
            self.stop_event.wait(1.5)


def _pin_icon(tries: int = 10) -> bool:
    """Windows 11 giấu biểu tượng mới sau dấu ^. Đặt cho biểu tượng này luôn hiện để trẻ thấy (F5).

    Chỉ đặt khi chưa có lựa chọn nào: người dùng đã tự ẩn hay hiện thì giữ nguyên.
    """
    try:
        import winreg
    except ImportError:
        return False
    for attempt in range(tries):
        if attempt:
            time.sleep(1)  # Windows ghi mục này chậm hơn lúc biểu tượng hiện ra một chút
        found = False
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\NotifyIconSettings") as root:
                names = [winreg.EnumKey(root, i) for i in range(winreg.QueryInfoKey(root)[0])]
                for name in names:
                    with winreg.OpenKey(root, name, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
                        values = dict(winreg.EnumValue(key, i)[:2] for i in range(winreg.QueryInfoKey(key)[1]))
                        if values.get("InitialTooltip") != ICON_TOOLTIP:
                            continue
                        found = True
                        if "IsPromoted" not in values:
                            winreg.SetValueEx(key, "IsPromoted", 0, winreg.REG_DWORD, 1)
        except OSError:
            continue  # Windows 10 không có khóa này, hoặc mục đang được ghi
        if found:
            return True
    return False


class TrayIcon:
    """Biểu tượng ở khay hệ thống Windows. Lệnh trong menu được đưa qua ``actions`` cho luồng Tk."""

    def __init__(self, actions: queue.Queue):
        self.actions = actions
        self.icon = None

    @staticmethod
    def _image():
        from PIL import Image, ImageDraw

        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle((2, 2, 61, 61), radius=14, fill=GREEN)
        draw.line((17, 33, 28, 45, 48, 20), fill="white", width=8, joint="curve")
        return img

    def start(self, timeout: float = ICON_WAIT_SECONDS) -> bool:
        """Hiện biểu tượng, thử lại tới khi có taskbar. Trả về False nếu quá ``timeout`` giây vẫn chưa hiện."""
        try:
            import pystray

            def item(text, action, default=False):
                return pystray.MenuItem(text, lambda: self.actions.put(action), default=default)

            self.icon = pystray.Icon(
                "OpenGuardKids",
                self._image(),
                ICON_TOOLTIP,
                pystray.Menu(
                    item("Mở OpenGuard Kids", "open", default=True),
                    item("Ứng dụng này ghi nhận gì về em?", "privacy"),
                    item("Trợ giúp khẩn cấp 111", "emergency"),
                ),
            )
            ready = threading.Event()
            deadline = time.monotonic() + timeout

            def setup(icon):
                while True:
                    try:
                        icon.visible = True
                        break
                    except Exception:  # vừa đăng nhập, khay hệ thống chưa sẵn sàng
                        if time.monotonic() >= deadline:
                            return
                    try:
                        icon._hide()  # Windows có thể báo lỗi dù đã thêm biểu tượng: gỡ đi rồi mới thêm lại
                    except Exception:
                        pass
                    time.sleep(1)
                ready.set()
                try:
                    icon.notify("OpenGuard Kids đang hỗ trợ em trên máy này.", "OpenGuard Kids đã khởi động")
                except Exception:
                    pass  # máy tắt thông báo: biểu tượng vẫn hiện, cửa sổ giới thiệu vẫn mở
                _pin_icon()

            self.icon.run_detached(setup)
            return ready.wait(timeout)
        except Exception as exc:
            print(f"[tray] Không hiện được biểu tượng khay: {exc!r}", file=sys.stderr)
            return False

    def stop(self) -> None:
        if self.icon is not None:
            try:
                self.icon.stop()
            except Exception:
                pass


class ChildTrayUI:
    def __init__(
        self,
        get_child_view: Callable[[], dict],
        on_request_more_time: Callable[[str], None] | None = None,
        on_report_wrong_block: Callable[[str], None] | None = None,
        show_privacy_on_start: bool = True,
        auto_refresh_ms: int = 3000,
        actions: queue.Queue | None = None,
    ):
        self.get_child_view = get_child_view
        self.on_request_more_time = on_request_more_time
        self.on_report_wrong_block = on_report_wrong_block
        self.auto_refresh_ms = auto_refresh_ms
        self.actions = actions if actions is not None else queue.Queue()
        self._popup_times: dict[str, float] = {}
        self._drawn = None  # dữ liệu đã vẽ, để chỉ vẽ lại khi có thay đổi
        self.tab = "rules"
        self._just_sent: dict[tuple, float] = {}  # yêu cầu vừa bấm, server chưa kịp phản ánh
        self._waiting: set[tuple] = set()  # (loại, mục) đang chờ phụ huynh trả lời
        self._audit_seen = None  # id mục nhật ký mới nhất trẻ đã xem, để đếm số tin mới

        self.root = tk.Tk()
        self.root.title("OpenGuard Kids")
        self.root.configure(bg=BG)

        self._build_header()
        self._build_footer()  # ghim ở đáy trước, để hàng nút luôn thấy được
        self._build_body()
        self.root.update_idletasks()
        # Màn hình 1080p phóng 150% chỉ còn cao 720: chừa chỗ cho thanh tiêu đề và taskbar
        width = max(540, self.footer.winfo_reqwidth())
        height = min(640, self.root.winfo_screenheight() - 130)
        # Mở ở góc dưới bên phải, cạnh khay hệ thống. 16 và 40: viền và thanh tiêu đề của Windows
        x, y = _bottom_right(_work_area(self.root), width + 16, height + 40)
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        self.root.minsize(width, 320)

        self.refresh()
        self._next_refresh = time.monotonic() + self.auto_refresh_ms / 1000
        if show_privacy_on_start:
            self.actions.put("privacy")
        # after() của Tk hẹn theo đồng hồ Windows: lùi đồng hồ 3 giờ thì giao diện và lời nhắc đứng 3 giờ.
        # Nhịp dưới đây chờ bằng đồng hồ đơn điệu nên không bị ảnh hưởng (M6).
        self._closed = threading.Event()
        self.root.bind("<<Tick>>", self._tick)

    # ------------------------------------------------------------ khung cửa sổ
    def _build_header(self):
        bar = tk.Frame(self.root, bg=GREEN, height=58)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        tk.Label(
            bar,
            text="OpenGuard Kids · Thông tin sử dụng máy",
            bg=GREEN,
            fg="white",
            font=("Segoe UI", 13, "bold"),
            padx=16,
        ).pack(side="left", fill="y")

    def _build_footer(self):
        footer = tk.Frame(self.root, bg=BG, pady=10, padx=16)
        footer.pack(side="bottom", fill="x")
        self.footer = footer

        def add(text, command, side, gap, **style):
            b = tk.Button(footer, text=text, padx=10, pady=6, command=command, **style)
            b.pack(side=side, padx=gap)
            return b

        self.more_button = add("Xin thêm 15 phút", self._ask_more_time, "left", (0, 6), bg=GREEN, fg="white", relief="flat")
        add("Ứng dụng ghi nhận gì?", self.show_privacy_dialog, "right", 0, bg=CARD, fg=TEXT, relief="solid", bd=1)
        add("Khẩn cấp 111", self.show_emergency_dialog, "right", (0, 6), bg="#fff0ed", fg=RED, relief="flat")

    def _build_body(self):
        summary = tk.Frame(self.root, bg=GREEN_LIGHT, padx=14, pady=10)
        summary.pack(fill="x", padx=16, pady=(12, 4))
        self.time_text, self.summary_text, self.reason_text = tk.StringVar(), tk.StringVar(), tk.StringVar()
        for var, color, font in (
            (self.time_text, GREEN, ("Segoe UI", 11, "bold")),
            (self.summary_text, GREEN, ("Segoe UI", 10)),
            (self.reason_text, TEXT, ("Segoe UI", 9)),
        ):
            tk.Label(
                summary, textvariable=var, bg=GREEN_LIGHT, fg=color, font=font, anchor="w", wraplength=490, justify="left"
            ).pack(fill="x", pady=1)

        tabs = tk.Frame(self.root, bg=BG)
        tabs.pack(fill="x", padx=16, pady=(6, 0))
        self.tab_buttons = {}
        for column, name in enumerate(("rules", "today", "week")):
            tabs.columnconfigure(column, weight=1, uniform="tab")
            b = tk.Button(tabs, relief="flat", bd=0, pady=7, command=lambda n=name: self.select_tab(n))
            b.grid(row=0, column=column, sticky="ew", padx=(0, 4) if column == 0 else (4, 0))
            self.tab_buttons[name] = b
        # Chấm đỏ kèm số, như các ứng dụng quen thuộc
        self.badge = tk.Canvas(self.tab_buttons["rules"], width=22, height=22, highlightthickness=0, cursor="hand2")
        self.badge.create_oval(1, 1, 20, 20, fill="#e02424", outline="")
        self.badge.create_text(11, 11, tags="count", fill="white", font=("Segoe UI", 8, "bold"))
        self.badge.bind("<Button-1>", lambda _e: self.select_tab("rules"))

        area = tk.Frame(self.root, bg=BG)
        area.pack(fill="both", expand=True, padx=(16, 0), pady=4)
        canvas = tk.Canvas(area, bg=BG, highlightthickness=0)
        bar = tk.Scrollbar(area, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(canvas, bg=BG)
        inner = canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(inner, width=e.width - 12))

        def wheel(event):
            if canvas.yview() != (0.0, 1.0):
                canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

        self.root.bind("<MouseWheel>", wheel)
        self.canvas = canvas

    def select_tab(self, name: str):
        self.tab = name
        self._drawn = None
        self.refresh()
        self.canvas.yview_moveto(0)

    def _paint_tabs(self, news: int):
        labels = {"today": "Hôm nay", "week": "7 ngày qua", "rules": "Quy tắc và yêu cầu"}
        for name, b in self.tab_buttons.items():
            active = name == self.tab
            b.configure(
                text=labels[name], bg=GREEN if active else GREEN_LIGHT, fg="white" if active else GREEN,
                font=("Segoe UI", 10, "bold" if active else "normal"),
            )
        if news:
            self.badge.configure(bg=self.tab_buttons["rules"]["bg"])
            self.badge.itemconfigure("count", text=str(news) if news < 10 else "9+")
            self.badge.place(relx=1, x=-10, rely=0.5, anchor="e")
        else:
            self.badge.place_forget()

    # ------------------------------------------------------------ ẩn/hiện và menu khay
    def hide_to_tray_on_close(self):
        """Nút X chỉ ẩn cửa sổ; biểu tượng khay vẫn hiện và service vẫn chạy."""
        self.root.protocol("WM_DELETE_WINDOW", self.root.withdraw)

    def show_window(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _poll_actions(self):
        handlers = {
            "open": self.show_window,
            "privacy": self.show_privacy_dialog,
            "emergency": self.show_emergency_dialog,
        }
        try:
            while True:
                handlers[self.actions.get_nowait()]()
        except queue.Empty:
            pass

    def _tick(self, _event=None):
        self._poll_actions()
        if self.auto_refresh_ms > 0 and time.monotonic() >= self._next_refresh:
            self._next_refresh = time.monotonic() + self.auto_refresh_ms / 1000
            self.refresh()

    def _metronome(self):
        while not self._closed.wait(0.2):
            try:
                self.root.event_generate("<<Tick>>", when="tail")
            except (tk.TclError, RuntimeError):  # cửa sổ đã đóng
                return

    # ------------------------------------------------------------ hộp thoại
    def _popup(self, title: str, message: str, color: str = GREEN, blocked: str = ""):
        """Thông báo KHÔNG chặn: thời gian còn lại và cảnh báo vẫn cập nhật khi nó đang mở.

        ``blocked`` là trang hoặc ứng dụng vừa bị chặn: có thì cửa sổ thêm nút "Báo chặn nhầm" cho đúng mục đó.
        """
        others = sum(w.winfo_class() == "Toplevel" for w in self.root.winfo_children())
        win = tk.Toplevel(self.root)
        win.title(title)
        win.configure(bg=CARD, padx=20, pady=16)
        win.attributes("-topmost", True)
        win.resizable(False, False)
        tk.Label(win, text=title, bg=CARD, fg=color, font=("Segoe UI", 12, "bold"), anchor="w").pack(fill="x")
        tk.Label(
            win, text=message, bg=CARD, fg=TEXT, font=("Segoe UI", 10), wraplength=380, justify="left", anchor="w"
        ).pack(fill="x", pady=(8, 14))
        row = tk.Frame(win, bg=CARD)
        row.pack(fill="x")
        tk.Button(row, text="Em đã hiểu", bg=GREEN, fg="white", relief="flat", padx=16, pady=5, command=win.destroy).pack(
            side="right"
        )
        if blocked:
            busy = ("wrong_block", blocked.lower()) in self._waiting
            tk.Button(
                row, text="Đang chờ trả lời" if busy else "Báo chặn nhầm", state="disabled" if busy else "normal",
                bg=GREEN_LIGHT, fg=GREEN, relief="flat", padx=12, pady=5, command=lambda: self._report_wrong(blocked, win),
            ).pack(side="left")
        win.update_idletasks()
        x = (win.winfo_screenwidth() - win.winfo_reqwidth()) // 2
        y = 40 + (others % 3) * 210  # xếp dưới nhau để không che thông báo trước
        win.geometry(f"+{x}+{y}")
        return win

    def _ask_more_time(self):
        if self.on_request_more_time:
            self.on_request_more_time("Em xin thêm 15 phút để học bài")
            self._mark_sent(("more_time", ""))
            self._popup("Đã ghi nhận yêu cầu", "Yêu cầu xin thêm giờ sẽ được gửi tới phụ huynh ngay khi máy có kết nối.")

    def _report_wrong(self, blocked: str, win: tk.Toplevel):
        """Trẻ bấm trong cửa sổ báo chặn, nên báo đúng mục ghi trong cửa sổ đó."""
        if self.on_report_wrong_block:
            win.destroy()
            self.on_report_wrong_block(blocked)
            self._mark_sent(("wrong_block", blocked.lower()))
            self._popup("Đã ghi nhận báo cáo", f"Phụ huynh sẽ xem lại việc chặn {blocked}.")

    def _mark_sent(self, key: tuple):
        self._just_sent[key] = time.monotonic()
        self.refresh()

    def _paint_request_buttons(self, view: dict, requests: list):
        """Mỗi loại chỉ gửi một lần cho tới khi phụ huynh trả lời."""
        waiting = {(kind, subject.lower()) for kind, subject in view.get("queued") or []}
        waiting |= {(r.get("type"), r.get("subject") or "") for r in requests if r.get("state") == "pending"}
        waiting |= {key for key, sent in self._just_sent.items() if time.monotonic() - sent < 25}
        self._waiting = waiting
        busy = ("more_time", "") in waiting
        self.more_button.configure(
            text="Đang chờ trả lời" if busy else "Xin thêm 15 phút", state="disabled" if busy else "normal"
        )

    def show_privacy_dialog(self):
        """NT1: Hộp thoại minh bạch tách riêng."""
        win = tk.Toplevel(self.root)
        win.title("Ứng dụng này ghi nhận gì về em?")
        win.configure(bg=CARD)
        win.attributes("-topmost", True)

        tk.Label(
            win,
            text="Ứng dụng này ghi nhận gì về em?",
            bg=CARD,
            fg=GREEN,
            font=("Segoe UI", 13, "bold"),
            pady=12,
        ).pack()

        items = [
            "✓ Tên ứng dụng và thời gian em sử dụng mỗi ngày.",
            "✓ Tên miền trang web (chỉ tên trang, không lưu đường dẫn đầy đủ).",
            "✓ Số lần chặn và lý do phụ huynh đặt quy tắc.",
            "✓ Trước khi khóa, máy kiểm tra Phone Link có dùng âm thanh.",
            "✗ KHÔNG ghi âm hay lưu số điện thoại.",
            "✗ KHÔNG chụp ảnh màn hình.",
            "✗ KHÔNG ghi lại phím bấm hay mật khẩu.",
            "✗ KHÔNG đọc tin nhắn riêng tư của em.",
        ]
        for line in items:
            color = GREEN if line.startswith("✓") else RED
            tk.Label(
                win, text=line, bg=CARD, fg=color, anchor="w", justify="left", font=("Segoe UI", 10), padx=24, pady=4
            ).pack(fill="x")

        tk.Button(
            win, text="Em đã hiểu", bg=GREEN, fg="white", relief="flat", padx=20, pady=6, command=win.destroy
        ).pack(pady=16)
        # Đặt bên trái cửa sổ chính để không che nội dung
        win.update_idletasks()
        left, top, _, bottom = _work_area(self.root)
        area = (left, top, self.root.winfo_x(), bottom)
        x, y = _bottom_right(area, win.winfo_reqwidth() + 16, win.winfo_reqheight() + 40)
        win.geometry(f"+{x}+{y}")
        return win

    def show_emergency_dialog(self):
        """NT6: Thông tin trợ giúp khẩn cấp luôn truy cập được."""
        self._popup("Trợ giúp khẩn cấp", EMERGENCY_NUMBERS_INFO, RED)

    # ------------------------------------------------------------ nội dung
    def _card(self, title: str):
        card = tk.Frame(self.body, bg=CARD, bd=1, relief="solid", padx=12, pady=10)
        card.pack(fill="x", pady=6)
        tk.Label(card, text=title, bg=CARD, fg=TEXT, font=("Segoe UI", 11, "bold"), anchor="w").pack(
            fill="x", pady=(0, 6)
        )
        return card

    def _line(self, card, text: str, color: str = MUTED, bold: bool = False):
        font = ("Segoe UI", 9, "bold") if bold else ("Segoe UI", 9)
        tk.Label(card, text=text, bg=CARD, fg=color, font=font, anchor="w", justify="left", wraplength=440).pack(
            fill="x"
        )

    def _draw_bar_chart(
        self, title: str, data: list[tuple[str, float]], unit: str, color: str,
        limit: int = 10, empty: str = "Chưa có dữ liệu trong khoảng thời gian này.",
    ):
        card = self._card(title)
        if not data:
            self._line(card, empty)
            return

        top = data[:limit]
        max_val = max(v for _, v in top) or 1.0
        canvas = tk.Canvas(card, bg=CARD, height=max(36, len(top) * 30), highlightthickness=0)
        canvas.pack(fill="x")

        for i, (label, val) in enumerate(top):
            y = i * 30 + 6
            short = label if len(label) <= 22 else label[:20] + "…"
            canvas.create_text(4, y + 9, text=short, anchor="w", fill=TEXT, font=("Segoe UI", 9))
            bar_x = 165
            bar_w = int((val / max_val) * 200)
            canvas.create_rectangle(bar_x, y + 2, bar_x + 200, y + 18, fill="#ebf2ee", outline="")
            if val:
                canvas.create_rectangle(bar_x, y + 2, bar_x + max(6, bar_w), y + 18, fill=color, outline="")
            canvas.create_text(
                bar_x + 208, y + 9, text=f"{number(val)} {unit}", anchor="w", fill=TEXT, font=("Segoe UI", 9, "bold")
            )

    def _handle_notifications(self, view: dict):
        now = time.monotonic()

        def show(title, message, color, blocked=""):
            if now - self._popup_times.get(message, float("-inf")) >= POPUP_REPEAT_SECONDS:
                self._popup_times[message] = now
                self._popup(title, message, color, blocked)

        # NT4: Thông báo lý do và tác giả khi có chặn mới
        for reason, author, subject in view.get("notices") or []:
            show("Đã chặn theo quy tắc", f"{reason}\n\nNgười đặt quy tắc: {who(author)}", RED, subject)

        # F1: Cảnh báo mốc thời gian 10/5/1/0 phút
        for w in view.get("warnings") or []:
            if w == 0:
                msg = "Hết giờ sử dụng! Em có 60 giây để lưu bài trước khi khóa máy."
            else:
                msg = f"Em còn {max(1, int(w // 60))} phút sử dụng máy hôm nay."
            show("Nhắc nhở thời gian", msg, AMBER)

    def refresh(self):
        view = self.get_child_view() or {}
        daily = view.get("daily") or {}
        policy = view.get("policy") or {}

        remaining = view.get("remaining")
        if view.get("connected_service") is False:
            self.time_text.set("Đang chờ kết nối dịch vụ OpenGuard Kids...")
        elif view.get("grace"):
            self.time_text.set(f"Em còn {view['grace']} giây để lưu bài trước khi máy khóa.")
        elif remaining is not None:
            mins, secs = divmod(int(remaining), 60)
            hours = f"{mins // 60} giờ " if mins >= 60 else ""
            self.time_text.set(f"Em còn {hours}{mins % 60} phút {secs:02d} giây dùng máy hôm nay")
        else:
            self.time_text.set("Đang chờ kết nối dịch vụ OpenGuard Kids...")
        weekly = view.get("weekly") or {}
        today, week = daily.get("blocked", 0), weekly.get("blocked", 0)
        self.summary_text.set(
            f"Hôm nay có {today} lần bị chặn, cả tuần có {week} lần." if week else "Tuần này chưa có gì bị chặn. Giỏi lắm!"
        )
        self.reason_text.set(reason_line(policy.get("set_by") or policy.get("author"), policy.get("reason")))

        requests, audit = weekly.get("requests") or [], view.get("audit") or []
        self._paint_request_buttons(view, requests)
        # Mọi lần đổi quy tắc hay trả lời yêu cầu đều có một mục nhật ký với id tăng dần.
        # Cửa sổ đang ẩn dưới khay thì chưa tính là trẻ đã xem.
        newest = max((a.get("id", 0) for a in audit), default=0)
        if (self.tab == "rules" and self.root.winfo_viewable()) or (self._audit_seen is None and "audit" in view):
            self._audit_seen = newest
        self._paint_tabs(news=sum(a.get("id", 0) > (self._audit_seen or 0) for a in audit) if self._audit_seen is not None else 0)

        detail = view.get("block_detail") or {}
        period = weekly if self.tab == "week" else daily
        content = [self.tab, requests, audit, detail] if self.tab == "rules" else [self.tab, period]
        if content != self._drawn:
            self._drawn = content
            position = self.canvas.yview()[0]
            for w in self.body.winfo_children():
                w.destroy()
            if self.tab == "rules":
                self._draw_rules(requests, audit, detail)
            else:
                self._draw_report(period)
            self.root.update_idletasks()
            self.canvas.yview_moveto(position)

        self._handle_notifications(view)

    def _draw_report(self, report: dict):
        # Hai kỳ do server tổng hợp theo cùng múi giờ với dashboard phụ huynh.
        period = "7 ngày qua" if self.tab == "week" else "hôm nay"
        apps = [(a["subject"], round(a["seconds"] / 60, 1)) for a in report.get("apps", [])]
        domains = [(d["subject"], d["count"]) for d in report.get("domains", [])]
        self._draw_bar_chart(f"Ứng dụng em dùng {period}", apps, "phút", GREEN)
        self._draw_bar_chart(f"Trang web em truy cập {period}", domains, "lượt", AMBER)
        for title, series, field, prefix in (
            ("Thời gian dùng máy 7 ngày qua", "usage_by_day", "date", ""),
            ("Thời gian dùng máy 4 tuần qua", "usage_by_week", "week_start", "Từ "),
        ):
            points = []
            for item in report.get(series, []):
                _, month, day = item[field].split("-")
                points.append((f"{prefix}{day}/{month}", round(item["seconds"] / 60, 1)))
            self._draw_bar_chart(title, points, "phút", GREEN)

    def _draw_rules(self, requests: list, audit: list, detail: dict):
        if detail.get("reason"):
            card = self._card("Lần chặn gần nhất")
            self._line(card, detail.get("subject", ""), TEXT, bold=True)
            self._line(card, detail["reason"])
            self._line(card, f"Người đặt quy tắc: {who(detail.get('author'))}")

        card = self._card("Yêu cầu của em")
        if not requests:
            self._line(card, "Em chưa gửi yêu cầu nào.")
        for result, reason in answers(requests):
            self._line(card, result, TEXT, bold=True)
            if reason:
                self._line(card, "   " + reason)

        card = self._card("Quy tắc của em thay đổi thế nào?")
        if not audit:
            self._line(card, "Chưa có thay đổi nào.")
        for entry in audit:
            title, lines = describe(entry)
            self._line(card, title, TEXT, bold=True)
            for line in lines:
                self._line(card, "   " + line)

    def run(self):
        metronome = threading.Thread(target=self._metronome, daemon=True)
        metronome.start()
        try:
            self.root.mainloop()
        finally:
            self._closed.set()
            metronome.join(timeout=1.5)


def main():
    actions: queue.Queue[str] = queue.Queue()
    bridge = IPCBridge()
    icon = TrayIcon(actions)
    # Chờ biểu tượng trước rồi mới mở cửa sổ, để cửa sổ không bị đơ trong lúc chờ
    if sys.platform == "win32" and not icon.start():
        icon.stop()
        messagebox.showerror(
            "OpenGuard Kids",
            "Không hiện được biểu tượng ở khay hệ thống nên ứng dụng sẽ dừng.\n"
            "Hãy cài đủ thư viện trong agent/requirements.txt rồi mở lại.",
        )
        sys.exit(1)
    ui = ChildTrayUI(
        get_child_view=bridge.get_child_view,
        on_request_more_time=lambda _msg: bridge.enqueue_request("more_time"),
        on_report_wrong_block=lambda subject: bridge.enqueue_request("wrong_block", subject),
        show_privacy_on_start=True,
        actions=actions,
    )
    if sys.platform == "win32":
        ui.hide_to_tray_on_close()
    bridge.start()
    try:
        ui.run()
    finally:
        bridge.stop()
        icon.stop()


if __name__ == "__main__":
    main()
