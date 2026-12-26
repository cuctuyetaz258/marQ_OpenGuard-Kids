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
    5. Chưa khớp gì: đọc chữ ký số Authenticode (authenticode.py, có cache); chữ ký hợp lệ
       của nhà phát hành VPN trong data/vpn_signers.csv -> chặn (bắt được bản đổi tên).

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
from .categories import CategoryDB, default_db
from .domain_filter import SYSTEM_OWNER
from .pe_info import OriginalNameCache, version_strings
from .authenticode import SignerCache, SignerInfo, stats as signer_stats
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
    how: str           # "sha256" (dấu vân tay), "name" (tên tiến trình), "original_name" (tên gốc trong tệp)
                       # hoặc "signature" (chữ ký số của nhà phát hành VPN, xem authenticode.py)
    exe_name: str      # tên tệp đang chạy thực tế
    renamed: bool      # True nếu khớp mã băm nhưng tên tệp khác tên trong luật
    system: bool = False   # True nếu là luật hệ thống (danh sách VPN), không phải của phụ huynh


def is_protected(name: str, exe_path: Optional[str]) -> bool:
    if name.lower() not in PROTECTED_NAMES:
        return False
    if not exe_path:  # hệ thống không cho đọc đường dẫn -> tiến trình lõi
        return True
    return os.path.normcase(exe_path).startswith(WINDOWS_DIR + os.sep)


class AppMatcher:
    """Quyết định một tiến trình có bị chặn hay không (không đụng tới hệ điều hành)."""

    def __init__(self, policy: FilterPolicy, db: Optional[CategoryDB] = None):
        self.blocked_by_hash = {r.sha256: r for r in policy.blocked_apps if r.sha256}
        self.blocked_by_name = {r.name: r for r in policy.blocked_apps if r.name}
        self.allowed_hashes = {r.sha256 for r in policy.allowed_apps if r.sha256}
        self.allowed_names = {r.name for r in policy.allowed_apps if r.name and not r.sha256}
        # Luật hệ thống: ứng dụng VPN/vượt rào (data/vpn_apps.csv), bật cùng cờ chống đi vòng.
        # Luật của phụ huynh cùng tên được ưu tiên giữ nguyên.
        self.system_names: set[str] = set()
        self.db = db or default_db()
        self.check_signatures = bool(policy.block_doh and self.db.vpn_signers)
        if policy.block_doh:
            for name, label in self.db.vpn_apps.items():
                if name not in self.blocked_by_name:
                    self.blocked_by_name[name] = AppRule(name=name, label=label)
                    self.system_names.add(name)

    def match(self, name: str, exe_path: Optional[str], sha256: Optional[str],
              original_name: Optional[str] = None, signer: Optional[SignerInfo] = None,
              product: Optional[str] = None) -> Optional[AppMatch]:
        """``original_name``: OriginalFilename ghi bên trong tệp .exe (xem pe_info.py).
        ``signer``: chữ ký số của tệp (authenticode.signer_info); ``product``: ProductName trong tệp.
        Hai tham số này cho phép kiểm thử bước chữ ký số trên mọi máy (không cần Windows)."""
        name = (name or "").lower()
        orig = (original_name or "").lower()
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
            return AppMatch(rule, "name", name, False, system=name in self.system_names)
        # Tệp bị đổi tên: tên tiến trình khác, nhưng tên gốc do nhà phát hành ghi trong tệp
        # vẫn trùng một luật chặn. Bắt được cả phiên bản mới (mã SHA-256 khác).
        if orig and orig != name and orig not in self.allowed_names and orig in self.blocked_by_name:
            rule = self.blocked_by_name[orig]
            return AppMatch(rule, "original_name", name, True, system=orig in self.system_names)
        # Chữ ký số hợp lệ của một nhà phát hành VPN (data/vpn_signers.csv): bắt được cả tệp
        # bị đổi tên KHÔNG ghi tên gốc (vd warp-cli.exe, warp-svc.exe). Đổi tên không làm mất
        # chữ ký; sửa nội dung tệp thì chữ ký không còn hợp lệ (valid=False).
        if self.check_signatures and signer is not None and signer.valid:
            if orig and orig in self.allowed_names:
                return None
            srule = self.db.signer_match(signer.publisher, product or "")
            if srule:
                prod = (product or "").strip().lower()
                ref = orig or (prod if prod.endswith(".exe") else prod + ".exe" if prod else "")
                renamed = bool(ref) and ref != name and name not in self.system_names
                rule = AppRule(name=ref, label=srule.label)
                return AppMatch(rule, "signature", name, renamed, system=True)
        return None

    def needs_signature(self, name: str, exe_path: Optional[str]) -> bool:
        """Có cần đọc chữ ký số không (bước tốn thời gian nhất, chỉ làm khi thật sự cần)."""
        name = (name or "").lower()
        return (self.check_signatures and bool(exe_path) and name not in self.allowed_names
                and not is_protected(name, exe_path))


def explain(m: AppMatch) -> str:
    """Câu giải thích cho trẻ (nguyên tắc NT4)."""
    msg = f"Ứng dụng “{m.rule.display()}” chưa được phép dùng trên máy này nên đã được đóng lại."
    if m.how == "signature":
        msg += (f" Tệp “{m.exe_name}” được nhận ra qua chữ ký số của nhà phát hành "
                "(đổi tên tệp không làm thay đổi chữ ký này).")
        if m.renamed:
            msg += " Tệp này đã được đổi tên."
        return msg
    if m.renamed:
        msg += f" Tệp “{m.exe_name}” thực chất là “{m.rule.display()}” đã được đổi tên."
    return msg


# ---------------------------------------------------------------- giám sát tiến trình
class AppController:
    def __init__(self, policy: Optional[FilterPolicy] = None, interval: float = 1.0,
                 notice_sink: Optional[NoticeSink] = None, event_sink: Optional[EventSink] = None,
                 device_id: Optional[str] = None, child_id: Optional[str] = None,
                 dry_run: bool = False, username: Optional[str] = None):
        if psutil is None:
            raise RuntimeError("Cần cài psutil: pip install psutil")
        self.policy = policy or default_policy()
        self.matcher = AppMatcher(self.policy)
        self.interval = interval
        self.notice_sink = notice_sink
        self.event_sink = event_sink
        self.device_id, self.child_id = device_id, child_id
        self.dry_run = dry_run
        self.username = username
        self.hashes = HashCache()
        self.originals = OriginalNameCache()
        self.signers = SignerCache({r.publisher for r in self.matcher.db.vpn_signers})
        self._products: dict[tuple, str] = {}
        self._seen: set[tuple[int, float]] = set()
        # Tiến trình khớp luật nhưng KHÔNG đóng được (thường do chạy quyền cao hơn bộ
        # kiểm soát, vd dịch vụ LocalSystem). Không báo "đã đóng" cho những tiến trình này.
        self.failed: list[AppMatch] = []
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
            if self.username is not None:
                try:
                    if proc.username().casefold()!=self.username.casefold():
                        continue
                except (psutil.NoSuchProcess,psutil.AccessDenied):
                    continue
            key = (info["pid"], info.get("create_time") or 0.0)
            alive.add(key)
            if key in self._seen or info["pid"] in (0, 4, self._own_pid):
                continue
            self._seen.add(key)
            exe = info.get("exe")
            digest = self.hashes.sha256(exe) if exe else None
            orig = self.originals.get(exe) if exe else None
            m = self.matcher.match(info.get("name") or "", exe, digest, orig)
            # Bước tốn kém nhất (WinVerifyTrust băm lại cả tệp): chỉ làm khi các bước rẻ hơn
            # không khớp, bỏ qua tệp trong thư mục Windows; có cache theo (đường dẫn, kích thước, mtime).
            if m is None and self.matcher.needs_signature(info.get("name") or "", exe):
                signer = self.signers.get(exe)
                if signer is not None and signer.valid:
                    m = self.matcher.match(info.get("name") or "", exe, digest, orig,
                                           signer, self._product(exe))
            if m and self.dry_run:
                # Không đóng gì cả nên không được báo "đã đóng" cho trẻ hay ghi sự kiện blocked_app
                blocked.append(m)
                print(f"[app_control] (chạy thử, không đóng) {info.get('name')} "
                      f"(PID {info['pid']}), cách khớp: {m.how}", flush=True)
            elif m:
                if self._terminate(proc):
                    self._report(m)
                    blocked.append(m)
                    print(f"[app_control] đã đóng {info.get('name')} (PID {info['pid']}), cách khớp: {m.how}", flush=True)
                else:
                    self.failed.append(m)
                    print(f"[app_control] KHÔNG đóng được {info.get('name')} (PID {info['pid']}): "
                          "thiếu quyền. Không gửi thông báo \"đã đóng\".", flush=True)
        self._seen &= alive   # quên tiến trình đã thoát
        return blocked

    def _product(self, exe: str) -> str:
        """ProductName trong tệp (có cache theo đường dẫn, kích thước, mtime)."""
        try:
            st = os.stat(exe)
        except OSError:
            return ""
        key = (os.path.normcase(exe), st.st_size, st.st_mtime_ns)
        if key not in self._products:
            self._products[key] = version_strings(exe).get("ProductName", "")
        return self._products[key]

    @staticmethod
    def signature_timing() -> dict:
        """Số lần đọc chữ ký thật (không tính cache), tổng và trung bình ms/tệp,
        số lần gọi WinVerifyTrust (chỉ khi người ký thuộc vpn_signers.csv)."""
        calls, total = signer_stats["calls"], signer_stats["total_s"]
        return {"calls": calls, "total_ms": total * 1000, "verified": signer_stats["verified"],
                "avg_ms": (total * 1000 / calls) if calls else 0.0}

    def _terminate(self, proc) -> bool:
        """Đóng tiến trình. Trả về True nếu tiến trình đã dừng, False nếu không đóng được."""
        if self.dry_run:
            return True
        try:
            proc.terminate()
            proc.wait(timeout=3)
            return True
        except psutil.NoSuchProcess:
            return True            # tiến trình đã tự thoát
        except psutil.AccessDenied:
            return False           # chạy quyền cao hơn: không đóng được
        except psutil.TimeoutExpired:
            try:
                proc.kill()
                proc.wait(timeout=3)
                return True
            except psutil.NoSuchProcess:
                return True
            except (psutil.AccessDenied, psutil.TimeoutExpired):
                return False

    def _report(self, m: AppMatch) -> None:
        subject = m.rule.name or m.exe_name
        try:
            if self.event_sink:
                self.event_sink(make_event("blocked_app", subject, self.policy.policy_id,
                                           self.device_id, self.child_id))
            if self.notice_sink:
                self.notice_sink(BlockNotice(
                    kind="app", subject=subject, category="Ứng dụng", reason=explain(m),
                    rule_owner=SYSTEM_OWNER if m.system else self.policy.set_by,
                    policy_id=self.policy.policy_id,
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
    print(f"Đang giám sát ứng dụng ({len(policy.blocked_apps)} luật của phụ huynh, "
          f"{len(ctl.matcher.system_names)} luật hệ thống chặn VPN, "
          f"{len(ctl.matcher.db.vpn_signers) if ctl.matcher.check_signatures else 0} luật chữ ký số). "
          "Nhấn Ctrl+C để dừng.", flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        ctl.stop()
        t = ctl.signature_timing()
        print(f"Đọc chữ ký số: {t['calls']} tệp ({t['verified']} tệp kiểm tra WinVerifyTrust), "
              f"trung bình {t['avg_ms']:.1f} ms/tệp.")


if __name__ == "__main__":
    main()
