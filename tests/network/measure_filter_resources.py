"""Đo CPU/RAM của tiến trình bộ lọc (DNS proxy + kiểm soát ứng dụng) lúc rảnh và lúc cao điểm (M4).

    python tests/network/measure_filter_resources.py --seconds 30

Cách đo: chạy bộ lọc thành tiến trình riêng ở cổng thử 15353, lấy mẫu psutil mỗi giây.
* Rảnh: không có truy vấn nào (chỉ vòng quét ứng dụng 1 giây/lần).
* Cao điểm: 8 luồng liên tục gửi truy vấn (một nửa bị chặn, một nửa chuyển tiếp).
Kết quả: tests/evidence/filter_resources_raw.csv và filter_resources_summary.md.
"""

from __future__ import annotations

import argparse
import csv
import statistics
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from dns_query import query  # noqa: E402

EVIDENCE = ROOT / "tests" / "evidence"
PORT = 15353
NAMES = ["tiktok.com", "khanacademy.org", "roblox.com", "vi.wikipedia.org",
         "facebook.com", "duolingo.com", "poki.com", "example.com"]


def sample(proc: psutil.Process, seconds: int, phase: str, rows: list) -> None:
    proc.cpu_percent(None)
    for i in range(seconds):
        time.sleep(1)
        cpu = proc.cpu_percent(None) / psutil.cpu_count()   # % của toàn bộ máy
        rss = proc.memory_info().rss / 1024 / 1024
        rows.append([phase, i, f"{cpu:.2f}", f"{rss:.2f}"])


def load(stop: threading.Event, counter: list) -> None:
    i = 0
    while not stop.is_set():
        try:
            query(NAMES[i % len(NAMES)], "127.0.0.1", PORT, timeout=2)
            counter[0] += 1
        except OSError:
            pass
        i += 1


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=int, default=30)
    ap.add_argument("--upstream", default="1.1.1.1")
    args = ap.parse_args()

    child = subprocess.Popen([sys.executable, "-m", "agent.filters", "--port", str(PORT),
                              "--upstream", args.upstream, "--quiet", "--dry-run"],
                             cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(3)
        proc = psutil.Process(child.pid)
        rows: list = []
        sample(proc, args.seconds, "ranh", rows)
        stop, counter = threading.Event(), [0]
        workers = [threading.Thread(target=load, args=(stop, counter), daemon=True) for _ in range(8)]
        for w in workers:
            w.start()
        t0 = time.monotonic()
        sample(proc, args.seconds, "cao_diem", rows)
        stop.set()
        qps = counter[0] / (time.monotonic() - t0)
    finally:
        child.terminate()

    EVIDENCE.mkdir(parents=True, exist_ok=True)
    with open(EVIDENCE / "filter_resources_raw.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["phase", "second", "cpu_percent_of_machine", "rss_mb"])
        w.writerows(rows)

    lines = ["# CPU/RAM của tiến trình bộ lọc (M4)", "",
             f"- Thời điểm: {datetime.now().isoformat(timespec='seconds')} · "
             f"CPU: {psutil.cpu_count()} luồng logic · Python {sys.version.split()[0]}",
             f"- Tải cao điểm: 8 luồng gửi liên tục, đạt trung bình **{qps:.0f} truy vấn/giây**.", "",
             "| Giai đoạn | Số mẫu | CPU TB (%) | CPU max (%) | RAM TB (MB) | RAM max (MB) |",
             "| --- | --- | --- | --- | --- | --- |"]
    for phase, label in (("ranh", "Rảnh"), ("cao_diem", "Cao điểm")):
        cpu = [float(r[2]) for r in rows if r[0] == phase]
        ram = [float(r[3]) for r in rows if r[0] == phase]
        lines.append(f"| {label} | {len(cpu)} | {statistics.fmean(cpu):.2f} | {max(cpu):.2f} | "
                     f"{statistics.fmean(ram):.1f} | {max(ram):.1f} |")
    lines += ["", "Số liệu thô: `filter_resources_raw.csv`"]
    (EVIDENCE / "filter_resources_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
