"""DNS proxy cục bộ tại 127.0.0.1:53 — trái tim của bộ lọc website.

Cách hoạt động (xem sơ đồ M1 trong docs/BaoCaoKyThuatMang.md)::

    Trình duyệt ──hỏi "tiktok.com là IP nào?"──▶ Windows (stub resolver)
        ──▶ DNS proxy 127.0.0.1:53 ──▶ DomainFilter.decide()
              ├─ CHO PHÉP   : chuyển nguyên câu hỏi lên DNS thật (upstream), trả lại kết quả
              ├─ CHẶN       : tự trả lời 0.0.0.0 (IPv4) / :: (IPv6) -> trình duyệt không vào được
              ├─ SAFESEARCH : trả lời CNAME www.google.com -> forcesafesearch.google.com
              └─ NXDOMAIN   : báo "tên miền không tồn tại" (dùng cho canary DoH)
        Mỗi lần chặn: gửi BlockNotice cho giao diện TV1 + sự kiện blocked_domain.

Chạy thử độc lập (không cần quyền admin nếu dùng cổng khác 53)::

    python -m agent.filters.dns_proxy --port 15353
    python tests/network/dns_query.py tiktok.com --port 15353
    (không dùng nslookup -port: bản trên Windows 11 vẫn gửi tới cổng 53, đã bắt gói xác nhận)

TV1 tích hợp vào Windows Service::

    proxy = DNSProxy(policy, notice_sink=tray.show_block, event_sink=cache.enqueue_event,
                     device_id=..., child_id=...)
    proxy.start()            # chạy nền trong 2 luồng UDP + TCP
    proxy.update_policy(p)   # khi nhận luật mới
    proxy.stop()             # khi service dừng
"""

from __future__ import annotations

import argparse
import os
import socket
import socketserver
import struct
import threading
import time
from pathlib import Path
from typing import Iterable, Optional

from . import dns_message as dm
from .domain_filter import ALLOW, BLOCK_ACTION, NXDOMAIN, SAFESEARCH, Decision, DomainFilter
from .notices import (BlockNotice, EventSink, NoticeSink, Throttle, make_event,
                      print_event, print_notice)
from .policy import FilterPolicy, default_policy

# Tệp do scripts/dns_enable.ps1 ghi lại: DNS gốc của card mạng trước khi chuyển
# sang 127.0.0.1. Dùng DNS gốc (của nhà mạng/router) để không gửi dữ liệu cho
# bên thứ ba ngoài ý muốn; nếu không có thì dùng DNS công cộng dự phòng.
UPSTREAM_FILE = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "OpenGuardKids" / "upstream_dns.txt"
FALLBACK_UPSTREAMS = ("1.1.1.1", "8.8.8.8")

BLOCK_TTL = 10           # giây — TTL ngắn để khi phụ huynh mở chặn thì có hiệu lực nhanh
NOTICE_WINDOW = 30       # giây — cùng một trang chỉ báo cho trẻ 1 lần trong 30 giây
BLOCK_EVENT_WINDOW = 60  # giây — cùng một trang bị chặn chỉ ghi 1 sự kiện mỗi phút
QUERY_EVENT_WINDOW = 300 # giây — truy cập bình thường chỉ ghi 1 sự kiện mỗi 5 phút

# Không ghi sự kiện cho truy vấn nội bộ/tra ngược (không có ý nghĩa với phụ huynh)
# Tên ngược của chính máy này: nslookup hỏi trước mỗi lần tra để in tên máy chủ DNS
_LOOPBACK_PTR = {"1.0.0.127.in-addr.arpa", "1." + "0." * 31 + "ip6.arpa"}
_SILENT_SUFFIXES = (".arpa", ".local", ".lan", ".home", ".localdomain")


def load_upstreams(path: Path = UPSTREAM_FILE) -> list[str]:
    """Đọc danh sách DNS gốc; bỏ 127.x để tránh tự hỏi chính mình (vòng lặp)."""
    servers: list[str] = []
    try:
        # utf-8-sig: bỏ BOM mà PowerShell 5.1 (Set-Content -Encoding UTF8) ghi ở đầu tệp
        for line in path.read_text(encoding="utf-8-sig").split():
            line = line.lstrip("\ufeff")
            ip = line.strip()
            if ip and not ip.startswith("127.") and ip not in ("::1", "0.0.0.0"):
                servers.append(ip)
    except OSError:
        pass
    return servers or list(FALLBACK_UPSTREAMS)


def _stamp(path: Path) -> Optional[int]:
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return None


class DNSProxy:
    def __init__(self, policy: Optional[FilterPolicy] = None, host: str = "127.0.0.1",
                 port: int = 53, upstreams: Optional[Iterable[str]] = None,
                 timeout: float = 2.0, notice_sink: Optional[NoticeSink] = None,
                 event_sink: Optional[EventSink] = None, device_id: Optional[str] = None,
                 child_id: Optional[str] = None, log_queries: bool = True,
                 also_ipv6_loopback: bool = False):
        self.filter = DomainFilter(policy or default_policy())
        self.host, self.port = host, port
        # Windows có thể được đặt DNS IPv6 = ::1 (dns_enable.ps1). Khi bật, proxy nghe thêm
        # [::1]:port để `nslookup` (hỏi ::1 trước) không bị timeout.
        self.also_ipv6_loopback = also_ipv6_loopback
        self.listening: list[str] = []
        self.upstreams = list(upstreams) if upstreams else load_upstreams()
        self._watch_upstreams = not upstreams   # chỉ theo dõi tệp khi không chỉ định DNS gốc
        self._upstream_stamp = _stamp(UPSTREAM_FILE)
        self.timeout = timeout
        self.notice_sink = notice_sink
        self.event_sink = event_sink
        self.device_id = device_id
        self.child_id = child_id
        self.log_queries = log_queries
        self._notice_throttle = Throttle(NOTICE_WINDOW)
        self._block_throttle = Throttle(BLOCK_EVENT_WINDOW)
        self._query_throttle = Throttle(QUERY_EVENT_WINDOW)
        self._servers: list[socketserver.BaseServer] = []
        self._threads: list[threading.Thread] = []
        self.stats = {"queries": 0, "blocked": 0, "safesearch": 0, "forwarded": 0, "errors": 0}
        self._stats_lock = threading.Lock()

    # ================================================================ chính sách
    @property
    def policy(self) -> FilterPolicy:
        return self.filter.policy

    def update_policy(self, policy: FilterPolicy) -> None:
        self.filter.update_policy(policy)

    # ================================================================ xử lý 1 truy vấn
    def handle(self, query: bytes, via_tcp: bool = False) -> Optional[bytes]:
        """Nhận gói câu hỏi DNS, trả về gói trả lời (hoặc None nếu bỏ qua)."""
        self._count("queries")
        try:
            q = dm.parse_question(query)
        except dm.DNSError:
            self._count("errors")
            if len(query) >= 12:
                return dm.build_response(query, dm.RCODE_FORMERR)
            return None

        if q.qclass != dm.CLASS_IN or "." not in q.name:
            return self.forward(query, via_tcp)   # tên nội bộ: không lọc
        if q.qtype == dm.QTYPE_PTR and q.name.lower().rstrip(".") in _LOOPBACK_PTR:
            # Trả lời ngay tại máy: upstream không biết tên này, và nếu nó chậm thì nslookup hết giờ chờ
            return dm.build_response(query, dm.RCODE_NXDOMAIN)

        decision = self.filter.decide(q.name)
        self._report(decision)

        if decision.action == ALLOW:
            return self.forward(query, via_tcp)
        if decision.action == BLOCK_ACTION:
            self._count("blocked")
            return self._blocked_answer(query, q)
        if decision.action == NXDOMAIN:
            self._count("blocked")
            return dm.build_response(query, dm.RCODE_NXDOMAIN)
        if decision.action == SAFESEARCH:
            self._count("safesearch")
            return self._safesearch_answer(query, q, decision.target, via_tcp)
        return self.forward(query, via_tcp)

    @staticmethod
    def _blocked_answer(query: bytes, q: dm.Question) -> bytes:
        """Trả lời "địa chỉ rỗng" để trình duyệt thất bại ngay lập tức, không chờ."""
        if q.qtype == dm.QTYPE_A:
            answers = [dm.a_record(q.name, "0.0.0.0", BLOCK_TTL)]
        elif q.qtype == dm.QTYPE_AAAA:
            answers = [dm.aaaa_record(q.name, "::", BLOCK_TTL)]
        else:
            answers = []   # NODATA cho các loại khác (HTTPS, MX...)
        return dm.build_response(query, dm.RCODE_NOERROR, answers)

    def _safesearch_answer(self, query: bytes, q: dm.Question, target: str, via_tcp: bool) -> bytes:
        """www.google.com  CNAME  forcesafesearch.google.com  +  A  <IP thật của bản an toàn>."""
        if q.qtype not in (dm.QTYPE_A, dm.QTYPE_AAAA):
            # Không chuyển tiếp bản ghi HTTPS/SVCB vì chúng có thể chứa "gợi ý IP"
            # của bản thường, giúp trình duyệt né SafeSearch.
            return dm.build_response(query, dm.RCODE_NOERROR, [])
        upstream_reply = self.forward(dm.build_query(target, q.qtype), via_tcp, raw=True)
        if upstream_reply is None:
            return dm.build_response(query, dm.RCODE_SERVFAIL)
        try:
            records = [r for r in dm.parse_answers(upstream_reply)
                       if r.rtype == q.qtype and r.value]
        except dm.DNSError:
            return dm.build_response(query, dm.RCODE_SERVFAIL)
        answers = [dm.cname_record(q.name, target, 300)]
        make = dm.a_record if q.qtype == dm.QTYPE_A else dm.aaaa_record
        for r in records:
            answers.append(make(target, r.value, min(r.ttl, 300)))
        return dm.build_response(query, dm.RCODE_NOERROR, answers)

    # ================================================================ chuyển tiếp lên DNS thật
    def forward(self, query: bytes, via_tcp: bool = False, raw: bool = False) -> Optional[bytes]:
        """Gửi câu hỏi tới lần lượt từng upstream cho tới khi có trả lời."""
        if self._watch_upstreams and (stamp := _stamp(UPSTREAM_FILE)) != self._upstream_stamp:
            # dns_enable.ps1 vừa ghi DNS gốc mới. Không đọc lại thì tường lửa của chính nó chặn DNS cũ
            # và cả máy mất phân giải tên miền cho tới khi service khởi động lại.
            self._upstream_stamp, self.upstreams = stamp, load_upstreams(UPSTREAM_FILE)
        for server in list(self.upstreams):
            try:
                reply = (self._ask_tcp if via_tcp else self._ask_udp)(server, query)
                self._count("forwarded")
                return reply
            except (OSError, dm.DNSError):
                # Đưa server lỗi xuống cuối để lần sau thử server khác trước
                if len(self.upstreams) > 1 and self.upstreams[0] == server:
                    self.upstreams.append(self.upstreams.pop(0))
                continue
        self._count("errors")
        return None if raw else dm.build_response(query, dm.RCODE_SERVFAIL)

    def _ask_udp(self, server: str, query: bytes) -> bytes:
        family = socket.AF_INET6 if ":" in server else socket.AF_INET
        qid = query[:2]
        with socket.socket(family, socket.SOCK_DGRAM) as s:
            s.settimeout(self.timeout)
            s.sendto(query, (server, 53))
            deadline = time.monotonic() + self.timeout
            while time.monotonic() < deadline:
                data, _ = s.recvfrom(65535)
                if data[:2] == qid:          # chỉ nhận gói đúng ID (chống giả mạo đơn giản)
                    return data
        raise socket.timeout("upstream timeout")

    def _ask_tcp(self, server: str, query: bytes) -> bytes:
        with socket.create_connection((server, 53), timeout=self.timeout) as s:
            s.sendall(struct.pack("!H", len(query)) + query)
            length = struct.unpack("!H", _recv_exact(s, 2))[0]
            return _recv_exact(s, length)

    # ================================================================ báo cáo
    def _report(self, d: Decision) -> None:
        if not self.log_queries or d.domain.endswith(_SILENT_SUFFIXES):
            return
        pid = self.policy.policy_id
        try:
            if d.blocked:
                if self.event_sink and self._block_throttle.allow(d.subject):
                    self.event_sink(make_event("blocked_domain", d.subject, pid,
                                               self.device_id, self.child_id))
                # Không làm phiền trẻ với truy vấn nền của trình duyệt (DoH/canary)
                if (self.notice_sink and d.rule not in ("doh", "doh_canary")
                        and self._notice_throttle.allow(d.subject)):
                    self.notice_sink(BlockNotice(
                        kind="domain", subject=d.subject, category=d.category_label,
                        reason=d.reason, rule_owner=d.rule_owner, policy_id=pid,
                        policy_version=self.policy.version))
            elif self.event_sink and self._query_throttle.allow(d.subject):
                self.event_sink(make_event("domain_query", d.subject, pid,
                                           self.device_id, self.child_id))
        except Exception as exc:   # lỗi ở giao diện không được làm hỏng DNS
            print(f"[dns_proxy] lỗi khi gửi thông báo: {exc}")

    def _count(self, key: str) -> None:
        with self._stats_lock:
            self.stats[key] += 1

    # ================================================================ vòng đời
    def start(self) -> None:
        proxy = self

        class UDPHandler(socketserver.BaseRequestHandler):
            def handle(self):
                data, sock = self.request
                reply = proxy.handle(data, via_tcp=False)
                if reply:
                    sock.sendto(reply, self.client_address)

        class TCPHandler(socketserver.BaseRequestHandler):
            def handle(self):
                self.request.settimeout(10)
                try:
                    while True:   # một kết nối TCP có thể gửi nhiều câu hỏi
                        length = struct.unpack("!H", _recv_exact(self.request, 2))[0]
                        reply = proxy.handle(_recv_exact(self.request, length), via_tcp=True)
                        if reply:
                            self.request.sendall(struct.pack("!H", len(reply)) + reply)
                except (OSError, ConnectionError):
                    return

        # Bind TCP first: an ephemeral UDP port is not necessarily available for TCP
        # on Windows. Bind both before starting either listener; retry only port=0.
        for attempt in range(20 if self.port==0 else 1):
            tcp = udp = None
            try:
                tcp = _TCPServer((self.host,self.port),TCPHandler)
                port = tcp.server_address[1]
                udp = _UDPServer((self.host,port),UDPHandler)
            except OSError:
                if tcp is not None: tcp.server_close()
                if udp is not None: udp.server_close()
                if self.port!=0 or attempt==19: raise
                continue
            self._serve(udp)
            self._serve(tcp)
            break
        self.listening.append(f"{self.host}:{port}")
        if self.also_ipv6_loopback and self.host == "127.0.0.1":
            try:
                for server_cls, handler in ((_UDPServer6, UDPHandler), (_TCPServer6, TCPHandler)):
                    self._serve(server_cls(("::1", port), handler))
                self.listening.append(f"[::1]:{port}")
            except OSError as exc:   # máy tắt IPv6: vẫn chạy IPv4, chỉ cảnh báo
                print(f"[dns_proxy] Không mở được [::1]:{port} ({exc}); chỉ nghe IPv4.")

    def _serve(self, server: socketserver.BaseServer) -> None:
        t = threading.Thread(target=server.serve_forever, name=f"dns-{type(server).__name__}",
                             daemon=True)
        t.start()
        self._servers.append(server)
        self._threads.append(t)

    def stop(self) -> None:
        for s in self._servers:
            s.shutdown()
            s.server_close()
        self._servers.clear()
        self._threads.clear()
        self.listening.clear()


class _UDPServer(socketserver.ThreadingUDPServer):
    daemon_threads = True
    allow_reuse_address = False   # trên Windows, reuse cho phép tiến trình khác chiếm cổng


class _TCPServer(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = False


class _UDPServer6(_UDPServer):
    address_family = socket.AF_INET6


class _TCPServer6(_TCPServer):
    address_family = socket.AF_INET6


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("Kết nối đóng giữa chừng")
        buf += chunk
    return buf


def main(argv: Optional[list[str]] = None) -> None:
    ap = argparse.ArgumentParser(description="DNS proxy lọc nội dung của OpenGuard Kids")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=53)
    ap.add_argument("--policy", help="Tệp JSON chính sách (mặc định: chính sách 6–11 tuổi)")
    ap.add_argument("--upstream", action="append", help="DNS thật, có thể lặp lại")
    ap.add_argument("--quiet", action="store_true", help="Không in sự kiện domain_query")
    args = ap.parse_args(argv)

    policy = FilterPolicy.from_file(args.policy) if args.policy else default_policy()
    events = None if args.quiet else print_event
    proxy = DNSProxy(policy, args.host, args.port, args.upstream,
                     notice_sink=print_notice, event_sink=events)
    proxy.start()
    print(f"DNS proxy đang chạy tại {args.host}:{args.port} | upstream: {proxy.upstreams} | "
          f"chính sách: {policy.policy_id} v{policy.version}. Nhấn Ctrl+C để dừng.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        proxy.stop()
        print("Đã dừng. Thống kê:", proxy.stats)


if __name__ == "__main__":
    main()
