"""Gửi một truy vấn DNS tới máy chủ bất kỳ và in kết quả (thay cho nslookup khi cần cổng khác 53).

    python tests/network/dns_query.py tiktok.com --server 127.0.0.1 --port 53
    python tests/network/dns_query.py www.google.com --type A
"""

from __future__ import annotations

import argparse
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from agent.filters import dns_message as dm  # noqa: E402

TYPES = {"A": dm.QTYPE_A, "AAAA": dm.QTYPE_AAAA, "HTTPS": dm.QTYPE_HTTPS, "MX": dm.QTYPE_MX}


def query(name: str, server: str = "127.0.0.1", port: int = 53, qtype: int = dm.QTYPE_A,
          timeout: float = 3.0) -> tuple[bytes, float]:
    """Trả về (gói trả lời, độ trễ mili-giây)."""
    packet = dm.build_query(name, qtype)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(timeout)
        t0 = time.perf_counter()
        s.sendto(packet, (server, port))
        while True:
            data, _ = s.recvfrom(65535)
            if data[:2] == packet[:2]:
                return data, (time.perf_counter() - t0) * 1000


def describe(reply: bytes) -> str:
    rcode = dm.get_rcode(reply)
    names = {0: "NOERROR", 2: "SERVFAIL", 3: "NXDOMAIN", 5: "REFUSED"}
    parts = [names.get(rcode, str(rcode))]
    for r in dm.parse_answers(reply):
        parts.append(f"{r.name} {dm.QTYPE_NAMES.get(r.rtype, r.rtype)} {r.value}")
    return " | ".join(parts)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--server", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=53)
    ap.add_argument("--type", default="A", choices=sorted(TYPES))
    a = ap.parse_args()
    reply, ms = query(a.name, a.server, a.port, TYPES[a.type])
    print(f"{a.name} ({a.type}) -> {describe(reply)}  [{ms:.1f} ms]")


if __name__ == "__main__":
    main()
