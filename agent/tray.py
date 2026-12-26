"""OpenGuard Kids - Windows Tray UI thân thiện cho trẻ (NT1, NT5, NT6) + IPC Client."""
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
from multiprocessing.connection import Client
from pathlib import Path
from tkinter import messagebox
from typing import Callable

# Hỗ trợ chạy trực tiếp: python agent/tray.py
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from agent.emergency import EMERGENCY_NUMBERS_INFO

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
            millis = ctypes.windll.kernel32.GetTickCount() - lii.dwTime
            return max(0.0, millis / 1000.0)
    except Exception:
        pass
    return 0.0


def _is_workstation_locked() -> bool:
    """Kiểm tra nhanh màn hình Windows có đang bị khóa không."""
    if sys.platform != "win32":
        return False
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        return hwnd == 0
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


class IPCBridge:
    """Kết nối bền bỉ với Windows Service tại 127.0.0.1:49723 bằng desktop.key."""

    def __init__(self, key_path: Path = PROGRAM_DATA / "desktop.key", address=IPC_ADDRESS):
        self.key_path = key_path
        self.address = address
        self.pending_requests: queue.Queue[dict] = queue.Queue()
        self.latest_status: dict = {}
        self.connected = False
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self.stop_event.set()

    def enqueue_request(self, req_type: str) -> str:
        """Đưa yêu cầu ('extra_time' hoặc 'wrong_block') vào hàng đợi gửi service."""
        req_id = str(uuid.uuid4())
        self.pending_requests.put({"request": req_type, "request_id": req_id})
        return req_id

    def get_child_view(self) -> dict:
        with self.lock:
            status = dict(self.latest_status)
        report = status.get("report") or {}
        if not isinstance(report, dict):
            report = {}
        view = dict(report)
        view.setdefault("online", status.get("online", False))
        view["connected_service"] = self.connected
        view["remaining"] = status.get("remaining")
        view["grace"] = status.get("grace", 0)
        view["block_reason"] = status.get("reason", "")
        view["block_author"] = status.get("author", "")
        view["warnings"] = status.get("warnings", [])
        return view

    def _read_authkey(self) -> bytes:
        return bytes.fromhex(self.key_path.read_text(encoding="utf-8").strip())

    def _loop(self) -> None:
        while not self.stop_event.is_set():
            try:
                authkey = self._read_authkey()
                packet = {
                    "idle": _get_idle_seconds(),
                    "locked": _is_workstation_locked(),
                    "app": _get_foreground_app_basename(),
                }
                req = None
                try:
                    req = self.pending_requests.get_nowait()
                    packet.update(req)
                except queue.Empty:
                    pass

                with Client(self.address, authkey=authkey) as conn:
                    conn.send_bytes(json.dumps(packet).encode("utf-8"))
                    reply = json.loads(conn.recv_bytes(65536).decode("utf-8"))

                if isinstance(reply, dict):
                    with self.lock:
                        self.latest_status = reply
                    self.connected = True
                    if reply.get("lock"):
                        _lock_workstation()
            except Exception:
                self.connected = False
                # Nếu gửi request thất bại, đưa lại vào hàng đợi để không mất yêu cầu
                if req is not None:
                    self.pending_requests.put(req)
            self.stop_event.wait(1.5)


class ChildTrayUI:
    def __init__(
        self,
        get_child_view: Callable[[], dict],
        on_request_more_time: Callable[[str], None] | None = None,
        on_report_wrong_block: Callable[[str], None] | None = None,
        show_privacy_on_start: bool = True,
        auto_refresh_ms: int = 3000,
    ):
        self.get_child_view = get_child_view
        self.on_request_more_time = on_request_more_time
        self.on_report_wrong_block = on_report_wrong_block
        self.auto_refresh_ms = auto_refresh_ms
        self._last_block_shown = ""
        self._last_warning_shown = set()

        self.root = tk.Tk()
        self.root.title("OpenGuard Kids · Góc của em")
        self.root.geometry("540x640")
        self.root.configure(bg=BG)

        self._build_header()
        self.body = tk.Frame(self.root, bg=BG)
        self.body.pack(fill="both", expand=True, padx=16, pady=8)
        self._build_footer()

        self.refresh()
        if show_privacy_on_start:
            self.root.after(200, self.show_privacy_dialog)
        if self.auto_refresh_ms > 0:
            self.root.after(self.auto_refresh_ms, self._tick_refresh)

    def _build_header(self):
        bar = tk.Frame(self.root, bg=GREEN, height=58)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        tk.Label(
            bar,
            text="OpenGuard Kids · Hôm nay em đã dùng gì?",
            bg=GREEN,
            fg="white",
            font=("Segoe UI", 13, "bold"),
            padx=16,
        ).pack(side="left", fill="y")

    def _build_footer(self):
        footer = tk.Frame(self.root, bg=BG, pady=10, padx=16)
        footer.pack(fill="x")

        tk.Button(
            footer,
            text="Xin thêm 15 phút",
            bg=GREEN,
            fg="white",
            relief="flat",
            padx=10,
            pady=6,
            command=self._ask_more_time,
        ).pack(side="left", padx=(0, 6))

        tk.Button(
            footer,
            text="Báo chặn nhầm",
            bg=GREEN_LIGHT,
            fg=GREEN,
            relief="flat",
            padx=10,
            pady=6,
            command=self._report_wrong,
        ).pack(side="left", padx=(0, 6))

        tk.Button(
            footer,
            text="Ứng dụng ghi nhận gì?",
            bg=CARD,
            fg=TEXT,
            relief="solid",
            bd=1,
            padx=10,
            pady=6,
            command=self.show_privacy_dialog,
        ).pack(side="right")

        tk.Button(
            footer,
            text="Khẩn cấp 111",
            bg="#fff0ed",
            fg=RED,
            relief="flat",
            padx=10,
            pady=6,
            command=self.show_emergency_dialog,
        ).pack(side="right", padx=(0, 6))

    def _ask_more_time(self):
        if self.on_request_more_time:
            self.on_request_more_time("Em xin thêm 15 phút để học bài")
            messagebox.showinfo("Đã gửi yêu cầu", "Yêu cầu xin thêm giờ đã được gửi tới bố mẹ.")

    def _report_wrong(self):
        if self.on_report_wrong_block:
            self.on_report_wrong_block("Trang học tập bị chặn nhầm")
            messagebox.showinfo("Đã gửi báo cáo", "Bố mẹ sẽ kiểm tra giúp em nhé!")

    def show_privacy_dialog(self):
        """NT1: Hộp thoại minh bạch tách riêng."""
        win = tk.Toplevel(self.root)
        win.title("Ứng dụng này ghi nhận gì về em?")
        win.geometry("460x300")
        win.configure(bg=CARD)
        win.transient(self.root)
        win.grab_set()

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
            "✓ Số lần chặn và lý do bố mẹ đặt quy tắc.",
            "✗ KHÔNG chụp ảnh màn hình.",
            "✗ KHÔNG ghi lại phím bấm hay mật khẩu.",
            "✗ KHÔNG đọc tin nhắn riêng tư của em.",
        ]
        for line in items:
            color = GREEN if line.startswith("✓") else RED
            tk.Label(
                win,
                text=line,
                bg=CARD,
                fg=color,
                anchor="w",
                justify="left",
                font=("Segoe UI", 10),
                padx=24,
                pady=4,
            ).pack(fill="x")

        tk.Button(
            win,
            text="Em đã hiểu",
            bg=GREEN,
            fg="white",
            relief="flat",
            padx=20,
            pady=6,
            command=win.destroy,
        ).pack(pady=16)

    def show_emergency_dialog(self):
        """NT6: Thông tin trợ giúp khẩn cấp luôn truy cập được."""
        messagebox.showinfo("Trợ giúp khẩn cấp (Luôn mở)", EMERGENCY_NUMBERS_INFO)

    def _draw_bar_chart(self, parent, title: str, data: list[tuple[str, float]], unit: str, color: str):
        card = tk.Frame(parent, bg=CARD, bd=1, relief="solid", padx=12, pady=10)
        card.pack(fill="x", pady=6)

        tk.Label(
            card, text=title, bg=CARD, fg=TEXT, font=("Segoe UI", 11, "bold"), anchor="w"
        ).pack(fill="x", pady=(0, 6))

        if not data:
            tk.Label(card, text="Hôm nay chưa có dữ liệu.", bg=CARD, fg=MUTED, anchor="w").pack(fill="x")
            return

        top = data[:5]
        max_val = max(1.0, *(v for _, v in top))
        canvas = tk.Canvas(card, bg=CARD, height=max(36, len(top) * 30), highlightthickness=0)
        canvas.pack(fill="x")

        for i, (label, val) in enumerate(top):
            y = i * 30 + 6
            short = label if len(label) <= 22 else label[:20] + "…"
            canvas.create_text(4, y + 9, text=short, anchor="w", fill=TEXT, font=("Segoe UI", 9))
            bar_x = 165
            bar_w = int((val / max_val) * 230)
            canvas.create_rectangle(bar_x, y + 2, bar_x + 230, y + 18, fill="#ebf2ee", outline="")
            canvas.create_rectangle(bar_x, y + 2, bar_x + max(6, bar_w), y + 18, fill=color, outline="")
            canvas.create_text(
                bar_x + 238,
                y + 9,
                text=f"{round(val)} {unit}",
                anchor="w",
                fill=TEXT,
                font=("Segoe UI", 9, "bold"),
            )

    def _handle_notifications(self, view: dict):
        # NT4: Thông báo lý do và tác giả khi có chặn mới
        block_reason = view.get("block_reason") or ""
        block_author = view.get("block_author") or "hệ thống"
        if block_reason and block_reason != self._last_block_shown:
            self._last_block_shown = block_reason
            messagebox.showwarning(
                "Đã chặn theo quy tắc",
                f"{block_reason}\n\nNgười đặt luật: {block_author}",
            )

        # F1: Cảnh báo mốc thời gian 10/5/1/0 phút
        for w in view.get("warnings") or []:
            if w not in self._last_warning_shown:
                self._last_warning_shown.add(w)
                if w == 0:
                    msg = "Hết giờ sử dụng! Em có 60 giây để lưu bài trước khi khóa máy."
                else:
                    msg = f"Em còn {max(1, int(w // 60))} phút sử dụng máy hôm nay."
                messagebox.showinfo("Nhắc nhở thời gian", msg)

    def _tick_refresh(self):
        self.refresh()
        self.root.after(self.auto_refresh_ms, self._tick_refresh)

    def refresh(self):
        for w in self.body.winfo_children():
            w.destroy()

        view = self.get_child_view() or {}
        daily = view.get("daily", {})
        policy = view.get("policy", {})

        # Thẻ tóm tắt + trạng thái kết nối + thời gian còn lại
        summary_card = tk.Frame(self.body, bg=GREEN_LIGHT, padx=14, pady=10)
        summary_card.pack(fill="x", pady=(4, 8))

        remaining = view.get("remaining")
        if remaining is not None:
            mins, secs = divmod(int(remaining), 60)
            time_text = f"Thời gian còn lại: {mins} phút {secs:02d} giây"
        else:
            time_text = "Đang chờ kết nối dịch vụ OpenGuard Kids..."

        tk.Label(
            summary_card,
            text=time_text,
            bg=GREEN_LIGHT,
            fg=GREEN,
            font=("Segoe UI", 11, "bold"),
            anchor="w",
        ).pack(fill="x")

        tk.Label(
            summary_card,
            text=view.get("summary", "Chúc em có một ngày học tập thật vui!"),
            bg=GREEN_LIGHT,
            fg=GREEN,
            font=("Segoe UI", 10),
            anchor="w",
        ).pack(fill="x", pady=(2, 0))

        reason = policy.get("reason", "Quy định mặc định")
        author = policy.get("set_by") or policy.get("author") or "bố mẹ"
        tk.Label(
            summary_card,
            text=f"Lý do từ {author}: {reason}",
            bg=GREEN_LIGHT,
            fg=TEXT,
            font=("Segoe UI", 9),
            anchor="w",
            wraplength=470,
            justify="left",
        ).pack(fill="x", pady=(4, 0))

        # Biểu đồ ứng dụng & tên miền (NT5)
        apps = [(a.get("subject") or "Không rõ", round(a.get("seconds", 0) / 60, 1)) for a in daily.get("apps", [])]
        domains = [(d.get("subject") or "Không rõ", float(d.get("count", 0))) for d in daily.get("domains", [])]
        self._draw_bar_chart(self.body, "Ứng dụng em dùng hôm nay", apps, "phút", GREEN)
        self._draw_bar_chart(self.body, "Trang web em truy cập nhiều nhất", domains, "lượt", AMBER)

        # Phản hồi gần nhất từ bố mẹ
        responses = view.get("responses", [])
        if responses:
            resp_card = tk.Frame(self.body, bg=CARD, bd=1, relief="solid", padx=12, pady=8)
            resp_card.pack(fill="x", pady=6)
            tk.Label(
                resp_card, text="Lời nhắn từ bố mẹ", bg=CARD, fg=TEXT, font=("Segoe UI", 10, "bold"), anchor="w"
            ).pack(fill="x")
            for msg in responses[:3]:
                tk.Label(resp_card, text="• " + msg, bg=CARD, fg=MUTED, anchor="w").pack(fill="x")

        self._handle_notifications(view)

    def run(self):
        self.root.mainloop()


def main():
    bridge = IPCBridge()
    bridge.start()
    ui = ChildTrayUI(
        get_child_view=bridge.get_child_view,
        on_request_more_time=lambda _msg: bridge.enqueue_request("extra_time"),
        on_report_wrong_block=lambda _msg: bridge.enqueue_request("wrong_block"),
        show_privacy_on_start=True,
    )
    try:
        ui.run()
    finally:
        bridge.stop()


if __name__ == "__main__":
    main()