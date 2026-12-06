"""Kiểm soát ứng dụng: đối chiếu tên tiến trình và mã băm SHA-256 với chính sách.

Vì sao cần SHA-256? Nếu chỉ chặn theo tên, trẻ đổi "notepad.exe" thành
"game.exe" là vượt rào. SHA-256 là "dấu vân tay" của nội dung tệp: đổi tên
không làm thay đổi dấu vân tay, nên tệp vẫn bị nhận ra.

Quy trình mỗi chu kỳ (mặc định 1 giây/lần):

    1. Liệt kê tiến trình đang chạy (psutil).
    2. Bỏ qua tiến trình đã kiểm tra, tiến trình hệ thống thật, chính agent.
    3. Tính SHA-256 của tệp .exe (có bộ nhớ đệm, không băm lại tệp không đổi).
    4. So với luật: khớp mã băm HOẶC khớp tên -> kết thúc tiến trình,
       gửi BlockNotice cho TV1 hiện cửa sổ giải thích + sự kiện blocked_app.

Dòng lệnh hữu ích::

    python -m agent.filters.app_control --hash "C:\\Windows\\System32\\notepad.exe"
    python -m agent.filters.app_control --policy agent/filters/data/sample_policy.json
"""

from __future__ import annotations

import argparse
import hashlib
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .notices import (BlockNotice, EventSink, NoticeSink, make_event, print_event,
                      print_notice)
from .policy import AppRule, FilterPolicy, default_policy

try:
    import psutil
except ImportError:  # cho phép chạy unit test phần so khớp khi chưa cài psutil
    psutil = None

# Tiến trình lõi của Windows — kết thúc chúng có thể làm treo máy hoặc mất
# quyền gọi khẩn cấp. Chỉ được bảo vệ khi tệp thực sự nằm trong thư mục Windows,
# để trẻ không thể đổi tên game thành "explorer.exe" mà thoát.
PROTECTED_NAMES = {
    "system", "registry", "idle", "smss.exe", "csrss.exe", "wininit.exe", "winlogon.exe",
    "services.exe", "lsass.exe", "lsaiso.exe", "svchost.exe", "explorer.exe", "dwm.exe",
    "fontdrvhost.exe", "sihost.exe", "ctfmon.exe", "taskhostw.exe", "runtimebroker.exe",
    "searchhost.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe",
    "lockapp.exe", "logonui.exe", "conhost.exe", "taskmgr.exe", "securityhealthservice.exe",
    "msmpeng.exe", "audiodg.exe", "spoolsv.exe", "userinit.exe",
}
WINDOWS_DIR = os.path.normcase(os.environ.get("SystemRoot", r"C:\Windows"))

_HASH_CHUNK = 1024 * 1024


# ---------------------------------------------------------------- băm tệp
class HashCache:
    """Nhớ mã băm theo (đường dẫn, kích thước, thời điểm sửa) để khỏi băm lại."""

    def __init__(self):
        self._cache: dict[tuple, str] = {}
        self._lock = threading.Lock()

    def sha256(self, path: str) -> Optional[str]:
        try:
            st = os.stat(path)
        except OSError:
            return None
        key = (os.path.normcase(path), st.st_size, st.st_mtime_ns)
        with self._lock:
            if key in self._cache:
                return self._cache[key]
        digest = sha256_file(path)
        if digest:
            with self._lock:
                self._cache[key] = digest
        return digest


def sha256_file(path: str | Path) -> Optional[str]:
    """Tính SHA-256 của tệp, đọc từng khối 1 MB để không tốn RAM."""
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(_HASH_CHUNK), b""):
                h.update(chunk)
    except OSError:
        return None
    return h.hexdigest()


# ---------------------------------------------------------------- so khớp
@dataclass
class AppMatch:
    rule: AppRule
    how: str           # "sha256" (khớp dấu vân tay) hoặc "name" (khớp tên)
    exe_name: str      # tên tệp đang chạy thực tế
    renamed: bool      # True nếu khớp mã băm nhưng tên tệp khác tên trong luật


def is_protected(name: str, exe_path: Optional[str]) -> bool:
    if name.lower() not in PROTECTED_NAMES:
        return False
    if not exe_path:  # hệ thống không cho đọc đường dẫn -> tiến trình lõi
        return True
    return os.path.normcase(exe_path).startswith(WINDOWS_DIR + os.sep)


class AppMatcher:
    """Quyết định một tiến trình có bị chặn hay không (không đụng tới hệ điều hành)."""

    def __init__(self, policy: FilterPolicy):
        self.blocked_by_hash = {r.sha256: r for r in policy.blocked_apps if r.sha256}
        self.blocked_by_name = {r.name: r for r in policy.blocked_apps if r.name}
        self.allowed_hashes = {r.sha256 for r in policy.allowed_apps if r.sha256}
        self.allowed_names = {r.name for r in policy.allowed_apps if r.name and not r.sha256}

    def match(self, name: str, exe_path: Optional[str], sha256: Optional[str]) -> Optional[AppMatch]:
        name = (name or "").lower()
        if is_protected(name, exe_path):
            return None
        if sha256 and sha256 in self.allowed_hashes:       # phụ huynh cho phép đích danh
            return None
        if sha256 and sha256 in self.blocked_by_hash:      # khớp dấu vân tay: đổi tên vẫn bị bắt
            rule = self.blocked_by_hash[sha256]
            return AppMatch(rule, "sha256", name, bool(rule.name) and rule.name != name)
        if name in self.allowed_names:
            return None
        if name in self.blocked_by_name:
            rule = self.blocked_by_name[name]
            # Luật có cả tên và mã băm nhưng mã băm khác: vẫn chặn theo tên (thận trọng)
            return AppMatch(rule, "name", name, False)
        return None


def explain(m: AppMatch) -> str:
    """Câu giải thích cho trẻ (nguyên tắc NT4)."""
    msg = f"Ứng dụng “{m.rule.display()}” chưa được phép dùng trên máy này nên đã được đóng lại."
    if m.renamed:
        msg += f" Tệp “{m.exe_name}” thực chất là “{m.rule.display()}” đã được đổi tên."
    return msg


# ---------------------------------------------------------------- giám sát tiến trình
class AppController:
    def __init__(self, policy: Optional[FilterPolicy] = None, interval: float = 1.0,
                 notice_sink: Optional[NoticeSink] = None, event_sink: Optional[EventSink] = None,
                 device_id: Optional[str] = None, child_id: Optional[str] = None,
                 dry_run: bool = False):
        if psutil is None:
            raise RuntimeError("Cần cài psutil: pip install psutil")
        self.policy = policy or default_policy()
        self.matcher = AppMatcher(self.policy)
        self.interval = interval
        self.notice_sink = notice_sink
        self.event_sink = event_sink
        self.device_id, self.child_id = device_id, child_id
        self.dry_run = dry_run
        self.hashes = HashCache()
        self._seen: set[tuple[int, float]] = set()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._own_pid = os.getpid()

    def update_policy(self, policy: FilterPolicy) -> None:
        self.policy = policy
        self.matcher = AppMatcher(policy)
        self._seen.clear()   # xét lại cả tiến trình đang chạy theo luật mới

    def scan_once(self) -> list[AppMatch]:
        """Quét một lượt; trả về danh sách tiến trình đã chặn (để kiểm thử/đo)."""
        blocked = []
        alive = set()
        for proc in psutil.process_iter(["pid", "name", "exe", "create_time"]):
            info = proc.info
            key = (info["pid"], info.get("create_time") or 0.0)
            alive.add(key)
            if key in self._seen or info["pid"] in (0, 4, self._own_pid):
                continue
            self._seen.add(key)
            exe = info.get("exe")
            digest = self.hashes.sha256(exe) if exe else None
            m = self.matcher.match(info.get("name") or "", exe, digest)
            if m:
                self._terminate(proc)
                self._report(m)
                blocked.append(m)
        self._seen &= alive   # quên tiến trình đã thoát
        return blocked

    def _terminate(self, proc) -> None:
        if self.dry_run:
            return
        try:
            proc.terminate()
            proc.wait(timeout=3)
        except psutil.TimeoutExpired:
            proc.kill()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    def _report(self, m: AppMatch) -> None:
        subject = m.rule.name or m.exe_name
        try:
            if self.event_sink:
                self.event_sink(make_event("blocked_app", subject, self.policy.policy_id,
                                           self.device_id, self.child_id))
            if self.notice_sink:
                self.notice_sink(BlockNotice(
                    kind="app", subject=subject, category="Ứng dụng", reason=explain(m),
                    rule_owner=self.policy.set_by, policy_id=self.policy.policy_id,
                    policy_version=self.policy.version))
        except Exception as exc:
            print(f"[app_control] lỗi khi gửi thông báo: {exc}")

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.scan_once()
            except Exception as exc:  # không để một lỗi làm dừng cả bộ kiểm soát
                print(f"[app_control] lỗi khi quét: {exc}")
            self._stop.wait(self.interval)

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="app-control", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)


def main(argv: Optional[list[str]] = None) -> None:
    ap = argparse.ArgumentParser(description="Kiểm soát ứng dụng của OpenGuard Kids")
    ap.add_argument("--hash", metavar="EXE", help="In mã SHA-256 của một tệp rồi thoát")
    ap.add_argument("--policy", help="Tệp JSON chính sách")
    ap.add_argument("--interval", type=float, default=1.0)
    ap.add_argument("--dry-run", action="store_true", help="Chỉ báo, không kết thúc tiến trình")
    args = ap.parse_args(argv)

    if args.hash:
        print(sha256_file(args.hash) or "Không đọc được tệp")
        return
    policy = FilterPolicy.from_file(args.policy) if args.policy else default_policy()
    ctl = AppController(policy, args.interval, print_notice, print_event, dry_run=args.dry_run)
    ctl.start()
    print(f"Đang giám sát ứng dụng ({len(policy.blocked_apps)} luật chặn). Nhấn Ctrl+C để dừng.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        ctl.stop()


if __name__ == "__main__":
    main()
