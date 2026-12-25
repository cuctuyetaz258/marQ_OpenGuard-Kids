"""Kiểm thử tích hợp phần bộ lọc (TV2) — chạy socket thật trên máy, không cần Internet.

1. DNS proxy thật (UDP + TCP) + một "DNS upstream giả" chạy cục bộ.
2. Đổi tên tệp thực thi (PING.EXE -> game.exe), chạy lên, agent vẫn nhận ra và kết thúc.
"""

import os
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time

import pytest

from agent.filters import dns_message as dm
from agent.filters.dns_proxy import DNSProxy
from agent.filters.policy import FilterPolicy, default_policy


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class FakeUpstream:
    """DNS giả: trả mọi câu hỏi A bằng 203.0.113.7 (dải địa chỉ dành cho tài liệu)."""

    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.seen = []
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            try:
                data, addr = self.sock.recvfrom(4096)
            except OSError:
                return
            q = dm.parse_question(data)
            self.seen.append(q.name)
            self.sock.sendto(dm.build_response(data, 0, [dm.a_record(q.name, "203.0.113.7", 60)]), addr)


def ask_udp(name, port, qtype=dm.QTYPE_A):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(3)
        s.sendto(dm.build_query(name, qtype), ("127.0.0.1", port))
        return s.recvfrom(4096)[0]


def ask_tcp(name, port):
    q = dm.build_query(name)
    with socket.create_connection(("127.0.0.1", port), timeout=3) as s:
        s.sendall(struct.pack("!H", len(q)) + q)
        n = struct.unpack("!H", s.recv(2))[0]
        data = b""
        while len(data) < n:
            data += s.recv(n - len(data))
        return data


@pytest.fixture
def proxy_env(monkeypatch):
    up = FakeUpstream()
    port = 0
    notices, events = [], []
    proxy = DNSProxy(default_policy(), port=port, upstreams=["127.0.0.1"],
                     notice_sink=notices.append, event_sink=events.append)
    # Upstream giả không chạy ở cổng 53 nên thay hàm hỏi UDP/TCP cho đúng cổng
    monkeypatch.setattr(proxy, "_ask_udp", lambda server, q: _udp_to(up.port, q))
    monkeypatch.setattr(proxy, "_ask_tcp", lambda server, q: _udp_to(up.port, q))
    try:
        proxy.start()
        port=int(proxy.listening[0].rsplit(':',1)[1])
        yield proxy, up, port, notices, events
    finally:
        proxy.stop()
        up.sock.close()


def _udp_to(port, q):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(2)
        s.sendto(q, ("127.0.0.1", port))
        return s.recvfrom(4096)[0]


def test_end_to_end_dns_filtering_over_udp_and_tcp(proxy_env):
    proxy, up, port, notices, events = proxy_env
    allowed = dm.parse_answers(ask_udp("khanacademy.org", port))
    assert allowed[0].value == "203.0.113.7"
    blocked = dm.parse_answers(ask_udp("m.facebook.com", port))
    assert blocked[0].value == "0.0.0.0"
    assert "m.facebook.com" not in up.seen, "miền bị chặn không được gửi ra ngoài"
    assert dm.parse_answers(ask_tcp("www.roblox.com", port))[0].value == "0.0.0.0"
    assert {n.subject for n in notices} == {"facebook.com", "roblox.com"}

    # Phụ huynh đổi luật: mở roblox -> có hiệu lực ngay ở truy vấn kế tiếp
    proxy.update_policy(FilterPolicy.from_dict({"set_by": "Bố", "allowed_domains": ["roblox.com"]}))
    assert dm.parse_answers(ask_udp("www.roblox.com", port))[0].value == "203.0.113.7"


@pytest.mark.skipif(sys.platform != "win32", reason="Chỉ chạy trên Windows")
def test_renamed_executable_is_detected_and_terminated(tmp_path):
    psutil = pytest.importorskip("psutil")
    from agent.filters.app_control import AppController, sha256_file

    src = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "PING.EXE")
    game = tmp_path / "game.exe"
    shutil.copy(src, game)
    # block_doh=False: tắt luật hệ thống chặn VPN, để bài test chỉ xét đúng luật của nó và
    # KHÔNG đóng nhầm ứng dụng VPN thật đang chạy trên máy người chạy test.
    policy = FilterPolicy.from_dict({"set_by": "Mẹ", "block_doh": False, "blocked_apps": [
        {"name": "ping.exe", "sha256": sha256_file(src), "label": "Ping (ứng dụng thử)"}]})
    notices = []
    ctl = AppController(policy, notice_sink=notices.append)
    proc = subprocess.Popen([str(game), "-n", "30", "127.0.0.1"], stdout=subprocess.DEVNULL)
    try:
        time.sleep(0.5)
        matches = ctl.scan_once()
        assert any(m.exe_name == "game.exe" and m.renamed for m in matches)
        proc.wait(timeout=5)
        assert not psutil.pid_exists(proc.pid) or proc.poll() is not None
        assert any("game.exe" in n.reason and "đổi tên" in n.reason for n in notices)
    finally:
        if proc.poll() is None:
            proc.kill()
