"""Đo độ trễ phân giải DNS khi CÓ và KHÔNG CÓ agent (mục M4).

Phương pháp:
* "Không có agent": hỏi thẳng DNS thật (upstream), giống máy chưa cài OpenGuard.
* "Có agent": hỏi 127.0.0.1:53 — proxy nhận, lọc, rồi chuyển tiếp cho cùng upstream.
* Mỗi mẫu hỏi cả hai đường liền nhau, đổi thứ tự xen kẽ để công bằng về bộ nhớ đệm.
* Đo thêm đường "bị chặn" (proxy tự trả lời, không cần ra Internet).
* Mặc định 30 tên miền x 2 vòng = 60 mẫu cho mỗi đường (yêu cầu tối thiểu 30).

    python tests/network/measure_dns_latency.py --proxy-port 53 --upstream 1.1.1.1

Kết quả: tests/evidence/dns_latency_raw.csv (số liệu thô) và dns_latency_summary.md.
"""

from __future__ import annotations

import argparse
import csv
import math
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent.filters import dns_message as dm  # noqa: E402
from dns_query import query  # noqa: E402

EVIDENCE = ROOT / "tests" / "evidence"

ALLOWED = [
    "hcmus.edu.vn", "vnu.edu.vn", "moet.gov.vn", "olm.vn", "hocmai.vn", "vietjack.com",
    "loigiaihay.com", "violympic.vn", "ioe.vn", "khanacademy.org", "vi.wikipedia.org",
    "duolingo.com", "scratch.mit.edu", "code.org", "coursera.org", "quizlet.com",
    "dictionary.cambridge.org", "geogebra.org", "nasa.gov", "example.com", "vnexpress.net",
    "tuoitre.vn", "github.com", "stackoverflow.com", "britannica.com", "ted.com",
    "desmos.com", "wolframalpha.com", "zoom.us", "office.com",
]
BLOCKED = ["tiktok.com", "facebook.com", "roblox.com", "poki.com", "khongphuhop-01.ogk.test",
           "instagram.com", "discord.com", "y8.com", "friv.com", "reddit.com"]


def percentile(values: list[float], p: float) -> float:
    """Phân vị theo phương pháp nearest-rank."""
    s = sorted(values)
    k = max(1, math.ceil(p / 100 * len(s)))
    return s[k - 1]


def summarize(values: list[float]) -> dict:
    return {"n": len(values), "p50": percentile(values, 50), "p95": percentile(values, 95),
            "mean": statistics.fmean(values), "min": min(values), "max": max(values)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--proxy", default="127.0.0.1")
    ap.add_argument("--proxy-port", type=int, default=53)
    ap.add_argument("--upstream", default="1.1.1.1")
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--tag", default="", help="Ghi chú cấu hình máy đo")
    args = ap.parse_args()

    rows = []
    i = 0
    for rnd in range(args.rounds):
        for name in ALLOWED:
            order = [("khong_agent", args.upstream, 53), ("co_agent", args.proxy, args.proxy_port)]
            if i % 2:
                order.reverse()
            for mode, server, port in order:
                try:
                    reply, ms = query(name, server, port, dm.QTYPE_A)
                    rows.append([i, rnd, mode, name, f"{ms:.3f}", dm.get_rcode(reply)])
                except OSError as exc:
                    rows.append([i, rnd, mode, name, "", f"error:{exc}"])
            i += 1
            time.sleep(0.05)
        for name in BLOCKED * 3:
            try:
                reply, ms = query(name, args.proxy, args.proxy_port, dm.QTYPE_A)
                rows.append([i, rnd, "co_agent_bi_chan", name, f"{ms:.3f}", dm.get_rcode(reply)])
            except OSError as exc:
                rows.append([i, rnd, "co_agent_bi_chan", name, "", f"error:{exc}"])
            i += 1

    EVIDENCE.mkdir(parents=True, exist_ok=True)
    raw = EVIDENCE / "dns_latency_raw.csv"
    with open(raw, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sample", "round", "mode", "domain", "latency_ms", "rcode"])
        w.writerows(rows)

    stats = {}
    for mode in ("khong_agent", "co_agent", "co_agent_bi_chan"):
        vals = [float(r[4]) for r in rows if r[2] == mode and r[4]]
        if vals:
            stats[mode] = summarize(vals)
            stats[mode]["err"] = sum(1 for r in rows if r[2] == mode and not r[4])

    labels = {"khong_agent": "Không có agent (hỏi thẳng DNS thật)",
              "co_agent": "Có agent — miền được phép (chuyển tiếp)",
              "co_agent_bi_chan": "Có agent — miền bị chặn (trả lời tại chỗ)"}
    lines = [
        "# Độ trễ phân giải DNS (M4)",
        "",
        f"- Thời điểm: {datetime.now().isoformat(timespec='seconds')}",
        f"- Proxy: {args.proxy}:{args.proxy_port} · Upstream: {args.upstream} · {args.tag}",
        "- Đơn vị: mili-giây (ms). Phân vị theo phương pháp nearest-rank.",
        "",
        "| Đường đi | Số mẫu | Lỗi/timeout | p50 | p95 | Trung bình | Nhỏ nhất | Lớn nhất |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for mode, s in stats.items():
        lines.append(f"| {labels[mode]} | {s['n']} | {s['err']} | {s['p50']:.1f} | {s['p95']:.1f} | "
                     f"{s['mean']:.1f} | {s['min']:.1f} | {s['max']:.1f} |")
    if "khong_agent" in stats and "co_agent" in stats:
        lines += ["", f"Chênh lệch p50 do agent: "
                      f"**{stats['co_agent']['p50'] - stats['khong_agent']['p50']:+.1f} ms**; "
                      f"p95: **{stats['co_agent']['p95'] - stats['khong_agent']['p95']:+.1f} ms**."]
    lines += ["", f"Số liệu thô: `{raw.name}`"]
    (EVIDENCE / "dns_latency_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
