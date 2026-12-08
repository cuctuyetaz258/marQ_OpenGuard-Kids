"""Lý do chặn (gửi cho giao diện của TV1) và sự kiện F3 (gửi lên server của TV3).

Nguyên tắc NT4 của đề: khi chặn phải nói rõ *lý do* và *ai đặt luật*, không
được im lặng hay giả vờ lỗi mạng. Vì vậy mỗi lần chặn, bộ lọc tạo ra:

1. Một ``BlockNotice`` — thông điệp thân thiện cho trẻ, TV1 hiển thị ở khay.
2. Một sự kiện F3 — chỉ gồm 7 trường được phép (tối thiểu dữ liệu, NT2).
"""

from __future__ import annotations

import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Callable, Optional

# Các loại sự kiện hợp lệ theo F3 của đề.
EVENT_TYPES = {
    "app_start", "app_stop", "domain_query", "blocked_app", "blocked_domain",
    "quota_warning", "locked", "unlock_request", "override_granted",
}

# Đúng 7 trường của lược đồ sự kiện F3 — không thêm URL, tiêu đề cửa sổ...
EVENT_FIELDS = ("ts", "device_id", "child_id", "type", "subject", "duration_sec", "policy_id")


@dataclass
class BlockNotice:
    """Thông tin để TV1 hiện cửa sổ/thông báo giải thích cho trẻ."""

    kind: str                 # "domain" hoặc "app"
    subject: str              # tên miền cấp hai hoặc tên ứng dụng
    category: str             # nhóm nội dung (tiếng Việt) hoặc "Ứng dụng"
    reason: str               # câu giải thích dễ hiểu cho học sinh cấp 1
    rule_owner: str           # ai đặt luật: "Mẹ", "Mặc định an toàn cho trẻ 6–11 tuổi"...
    policy_id: str
    policy_version: int = 0
    can_report: bool = True   # hiện nút "Em nghĩ trang này bị chặn nhầm"
    ts: str = field(default_factory=lambda: utc_now_iso())

    def to_dict(self) -> dict:
        return asdict(self)

    def message_for_child(self) -> str:
        """Chuỗi ngắn gọn để hiện trong thông báo khay."""
        return f"{self.reason}\nNgười đặt luật: {self.rule_owner}."


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def make_event(event_type: str, subject: str, policy_id: str,
               device_id: Optional[str] = None, child_id: Optional[str] = None,
               duration_sec: int = 0, ts: Optional[str] = None) -> dict:
    """Tạo sự kiện đúng lược đồ F3 (7 trường)."""
    if event_type not in EVENT_TYPES:
        raise ValueError(f"Loại sự kiện không hợp lệ: {event_type}")
    return {
        "ts": ts or utc_now_iso(),
        "device_id": device_id,
        "child_id": child_id,
        "type": event_type,
        "subject": subject,
        "duration_sec": int(duration_sec),
        "policy_id": policy_id,
    }


class Throttle:
    """Chống "spam": cùng một khóa chỉ được phát lại sau ``window`` giây.

    Trình duyệt có thể hỏi cùng một tên miền hàng chục lần mỗi phút. Nếu mỗi lần
    đều bật thông báo hay ghi sự kiện thì trẻ bị làm phiền và báo cáo bị phình to.
    """

    def __init__(self, window_sec: float = 60.0, clock: Callable[[], float] = time.monotonic):
        self.window = window_sec
        self.clock = clock  # đồng hồ đơn điệu: không bị ảnh hưởng khi đổi giờ hệ thống
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = self.clock()
        with self._lock:
            last = self._last.get(key)
            if last is not None and now - last < self.window:
                return False
            self._last[key] = now
            if len(self._last) > 5000:  # dọn bớt để không tốn bộ nhớ
                cutoff = now - self.window
                self._last = {k: v for k, v in self._last.items() if v >= cutoff}
            return True


# Kiểu hàm nhận (callback) mà TV1 truyền vào bộ lọc.
NoticeSink = Callable[[BlockNotice], None]
EventSink = Callable[[dict], None]


def print_notice(notice: BlockNotice) -> None:
    """Sink mặc định khi chạy thử độc lập: in ra màn hình."""
    print(f"[CHẶN] {notice.kind}: {notice.subject} | {notice.category} | "
          f"{notice.reason} | Người đặt luật: {notice.rule_owner}", flush=True)


def print_event(event: dict) -> None:
    print(f"[SỰ KIỆN] {event}", flush=True)
