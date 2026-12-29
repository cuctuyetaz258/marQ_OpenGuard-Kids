"""M4.3: tải DNS cục bộ có giới hạn cho Agent thử nghiệm đang chạy trên Windows.

Chạy từ repo: python tests/network/measure_agent_local.py OUT.csv SERVICE_PID TRAY_PID LAUNCHER_PID
Chỉ hỏi PTR của 127.0.0.1. DNSProxy trả NXDOMAIN ngay tại máy, trước khi ghi sự kiện.
"""
import argparse
import json
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psutil
from dns_query import dm, query

ROOT = Path(__file__).resolve().parents[2]
PORT = 15353
WORKERS = 8


def check_reply():
    data, _ = query("1.0.0.127.in-addr.arpa", "127.0.0.1", PORT, dm.QTYPE_PTR, timeout=1)
    return dm.get_rcode(data) == dm.RCODE_NXDOMAIN


def worker(stop, deadline):
    counts = dict(nxdomain=0, unexpected=0, errors=0)
    while not stop.is_set() and time.monotonic() < deadline:
        start = time.monotonic()
        try:
            if not check_reply():
                counts["unexpected"] += 1
                stop.set()
                break
            counts["nxdomain"] += 1
        except OSError:
            counts["errors"] += 1
        # Mỗi luồng gửi tối đa 50 truy vấn/giây, không bù nhịp đã trễ.
        stop.wait(max(0, 0.02 - (time.monotonic() - start)))
    return counts


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("service", type=int)
    parser.add_argument("tray", type=int)
    parser.add_argument("launcher", type=int)
    args = parser.parse_args()
    meta = args.output.with_suffix(".json")
    if args.output.exists() or meta.exists() or args.output.suffix.lower() != ".csv":
        parser.error("Chọn tên CSV mới, chưa có tệp CSV hoặc JSON cùng tên.")
    if psutil.win_service_get("OpenGuardKids").pid() != args.service:
        parser.error("PID dịch vụ không khớp.")
    if psutil.Process(args.tray).ppid() != args.launcher:
        parser.error("Kiểm tra lại PID khay và tiến trình cha.")
    if not any(c.pid == args.service and c.laddr == ("127.0.0.1", PORT)
               for c in psutil.net_connections(kind="udp4")) or not check_reply():
        parser.error("Chưa xác nhận DNS cục bộ của OpenGuardKids.")
    pids = [args.service, args.tray, args.launcher]
    processes = [psutil.Process(pid) for pid in pids]
    stop = threading.Event()
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        start = time.monotonic()
        jobs = [pool.submit(worker, stop, start + 45) for _ in range(WORKERS)]
        try:
            subprocess.run([sys.executable, "-B", str(ROOT / "agent" / "measure.py"),
                            str(args.output), "peak", *map(str, pids), "--samples", "30"],
                           check=True, timeout=44)
        finally:
            stop.set()
        results = [job.result() for job in jobs]
        elapsed = time.monotonic() - start
    report = {k: sum(r[k] for r in results) for k in results[0]}
    report.update(service=args.service, tray=args.tray, launcher=args.launcher,
                  logical_cpus=psutil.cpu_count(), workers=WORKERS, seconds=elapsed,
                  valid_per_second=report["nxdomain"] / elapsed,
                  same_processes=all(p.is_running() for p in processes))
    with meta.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
    print(report)
    if report["unexpected"] or not report["nxdomain"] or not report["same_processes"]:
        raise SystemExit("Tải hoặc tiến trình thay đổi, kiểm tra trước khi dùng kết quả.")


if __name__ == "__main__":
    main()
