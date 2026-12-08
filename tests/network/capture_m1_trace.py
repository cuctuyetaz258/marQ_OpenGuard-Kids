"""Tạo bản ghi gói tin DNS (.pcap) cho mục M1 từ chính DNS proxy của dự án.

    python tests/network/capture_m1_trace.py

Chạy được không cần quyền quản trị, Wireshark hay Npcap: script khởi động DNSProxy,
gửi 3 truy vấn như hướng dẫn ở docs/BaoCaoKyThuatMang.md (mục 1.2) và ghi lại mọi gói
DNS đi qua proxy (client -> proxy, proxy -> upstream, upstream -> proxy, proxy -> client).
Mở file .pcap bằng Wireshark với bộ lọc `dns`.

LƯU Ý TRUNG THỰC: đây là bản ghi ở tầng ứng dụng (tiêu đề IP/UDP được dựng lại quanh các
gói DNS thật), và upstream là bộ trả lời giả lập cố định để kết quả lặp lại được. Nó minh họa
đường đi của truy vấn, KHÔNG thay cho ảnh chụp Wireshark trên giao diện loopback của Windows.
Kết quả: tests/evidence/m1_dns_flow.pcap và tests/evidence/m1_dns_flow.md
"""

from __future__ import annotations

import socket
import struct
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent.filters import dns_message as dm  # noqa: E402
from agent.filters.dns_proxy import DNSProxy  # noqa: E402
from dns_query import describe, query  # noqa: E402

PORT = 15353
CLIENT = ("127.0.0.1", 50001)
PROXY = ("127.0.0.1", 53)          # cổng 53 là cổng triển khai thật; thử nghiệm dùng PORT
UPSTREAM = ("1.1.1.1", 53)
OUT = ROOT / "tests" / "evidence"

# Trả lời giả lập của DNS thật (cố định để lặp lại được)
FAKE_UPSTREAM = {"hcmus.edu.vn": "123.21.32.1", "forcesafesearch.google.com": "216.239.38.120"}

packets: list[tuple[float, tuple, tuple, bytes, str]] = []


def log(src, dst, payload: bytes, note: str) -> None:
    packets.append((time.time(), src, dst, payload, note))


def ip_udp(src, dst, payload: bytes) -> bytes:
    udp = struct.pack("!HHHH", src[1], dst[1], 8 + len(payload), 0) + payload
    head = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(udp), 0, 0, 64, 17, 0,
                       socket.inet_aton(src[0]), socket.inet_aton(dst[0]))
    s = sum(struct.unpack("!10H", head))
    s = (s & 0xFFFF) + (s >> 16)
    head = head[:10] + struct.pack("!H", ~s & 0xFFFF) + head[12:]
    return head + udp


def write_pcap(path: Path) -> None:
    with open(path, "wb") as f:
        f.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 101))  # LINKTYPE_RAW
        for ts, src, dst, payload, _ in packets:
            pkt = ip_udp(src, dst, payload)
            f.write(struct.pack("<IIII", int(ts), int((ts % 1) * 1e6), len(pkt), len(pkt)) + pkt)


def main() -> None:
    proxy = DNSProxy(port=PORT, upstreams=[UPSTREAM[0]], timeout=2.0)

    def fake_ask(server: str, q: bytes) -> bytes:
        log(PROXY, UPSTREAM, q, "proxy -> upstream (chuyển tiếp)")
        name = dm.parse_question(q).name
        ip = FAKE_UPSTREAM.get(name)
        if ip is None:
            reply = dm.build_response(q, dm.RCODE_NXDOMAIN)
        else:
            reply = dm.build_response(q, dm.RCODE_NOERROR, [dm.a_record(name, ip, 300)])
        log(UPSTREAM, PROXY, reply, "upstream -> proxy")
        return reply

    proxy._ask_udp = fake_ask  # type: ignore[method-assign]
    proxy.start()
    time.sleep(0.3)
    rows = []
    cases = [("www.tiktok.com", dm.QTYPE_A), ("www.tiktok.com", dm.QTYPE_AAAA),
             ("www.google.com", dm.QTYPE_A), ("hcmus.edu.vn", dm.QTYPE_A)]
    try:
        for name, qt in cases:
            q = dm.build_query(name, qt)
            log(CLIENT, PROXY, q, "client -> proxy (truy vấn)")
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.settimeout(3)
                s.sendto(q, ("127.0.0.1", PORT))
                reply, _ = s.recvfrom(65535)
            log(PROXY, CLIENT, reply, "proxy -> client (trả lời)")
            rows.append((name, dm.parse_question(q).qtype_name, describe(reply).replace(" | ", "; ")))
    finally:
        proxy.stop()

    OUT.mkdir(parents=True, exist_ok=True)
    write_pcap(OUT / "m1_dns_flow.pcap")
    t0 = packets[0][0]
    lines = ["# M1 — Bản ghi luồng gói tin DNS", "",
             "File `m1_dns_flow.pcap` mở bằng Wireshark (bộ lọc `dns`). Ghi ở tầng ứng dụng, upstream giả lập; "
             "xem ghi chú trung thực trong `tests/network/capture_m1_trace.py`.", "",
             "## Kết quả từng truy vấn", "", "| Tên miền | Loại | Trả lời của proxy |", "| --- | --- | --- |"]
    lines += [f"| {n} | {t} | {d} |" for n, t, d in rows]
    lines += ["", "## Danh sách gói", "", "| # | t (ms) | Từ | Tới | Gói DNS | Ghi chú |", "| --- | --- | --- | --- | --- | --- |"]
    for i, (ts, src, dst, payload, note) in enumerate(packets, 1):
        qq = dm.parse_question(payload)
        kind = "response" if payload[2] & 0x80 else "query"
        lines.append(f"| {i} | {(ts - t0) * 1000:.1f} | {src[0]}:{src[1]} | {dst[0]}:{dst[1]} | "
                     f"{kind} {qq.qtype_name} {qq.name} | {note} |")
    (OUT / "m1_dns_flow.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
