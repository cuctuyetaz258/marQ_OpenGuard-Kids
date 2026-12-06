"""Kịch bản chịu lỗi của bộ lọc DNS (M5) — đo hành vi khi DNS upstream gặp sự cố.

    python tests/network/fault_dns_upstream.py

Kịch bản A: upstream thứ nhất "chết" (192.0.2.1 — địa chỉ dành cho tài liệu, không phản hồi),
            upstream thứ hai sống -> proxy phải tự chuyển sang server sống.
Kịch bản B: mọi upstream đều chết (mất Internet) -> miền được phép trả SERVFAIL nhanh,
            miền bị chặn và miền miễn chặn-được-quyết-định-tại-chỗ vẫn trả lời ngay.
Kết quả ghi vào tests/evidence/fault_dns_upstream.md.
"""

from __future__ import annotations

import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent.filters import dns_message as dm  # noqa: E402
from agent.filters.dns_proxy import DNSProxy  # noqa: E402
from dns_query import query  # noqa: E402

PORT = 15354
NAMES = ["khanacademy.org", "vi.wikipedia.org", "duolingo.com", "code.org", "example.com"]


def run(upstreams: list[str], label: str, lines: list[str]) -> None:
    proxy = DNSProxy(port=PORT, upstreams=upstreams, timeout=2.0)
    proxy.start()
    time.sleep(0.3)
    lines += [f"## {label}", "", f"Upstream cấu hình: `{upstreams}`", "",
              "| Lần | Tên miền | Kết quả | Độ trễ (ms) |", "| --- | --- | --- | --- |"]
    try:
        for i in range(10):
            name = NAMES[i % len(NAMES)]
            reply, ms = query(name, "127.0.0.1", PORT, timeout=6)
            rc = {0: "NOERROR", 2: "SERVFAIL", 3: "NXDOMAIN"}.get(dm.get_rcode(reply))
            lines.append(f"| {i + 1} | {name} | {rc} | {ms:.1f} |")
        reply, ms = query("tiktok.com", "127.0.0.1", PORT, timeout=6)
        lines.append(f"| chặn | tiktok.com | {dm.parse_answers(reply)[0].value} | {ms:.1f} |")
    finally:
        proxy.stop()
    lines += ["", f"Thứ tự upstream sau kịch bản: `{proxy.upstreams}` · Thống kê: `{proxy.stats}`", ""]


def main() -> None:
    lines = ["# Chịu lỗi của DNS proxy khi upstream gặp sự cố (M5)", "",
             f"Thời điểm: {datetime.now().isoformat(timespec='seconds')}", ""]
    run(["192.0.2.1", "1.1.1.1"], "Kịch bản A — upstream thứ nhất ngừng hoạt động", lines)
    run(["192.0.2.1", "192.0.2.2"], "Kịch bản B — mất toàn bộ upstream (mô phỏng mất Internet)", lines)
    out = ROOT / "tests" / "evidence" / "fault_dns_upstream.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
