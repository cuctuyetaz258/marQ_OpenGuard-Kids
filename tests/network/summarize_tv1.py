"""Tính lại M4.3, đối chiếu các mốc M5 và M6 từ CSV gốc, không sửa dữ liệu."""
import argparse
import csv
import json
import math
from datetime import datetime
from pathlib import Path
from statistics import fmean, median

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"
PREVIOUS = EVIDENCE / "nghiem_thu"


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def summarize(rows, phase, pids, logical):
    """Mỗi vòng đo có đúng một dòng cho mỗi PID, theo thứ tự agent/measure.py."""
    if len(set(pids)) != len(pids) or not pids or logical < 1 or len(rows) != 30 * len(pids):
        raise ValueError("Cần 30 vòng đo đầy đủ và danh sách PID phân biệt")
    cpu, ram, times = [], [], []
    for offset in range(0, len(rows), len(pids)):
        group = rows[offset:offset + len(pids)]
        if [int(r["pid"]) for r in group] != pids or any(r["condition"] != phase for r in group):
            raise ValueError(f"PID hoặc trạng thái sai ở dòng {offset + 2}")
        times.extend(datetime.fromisoformat(r["utc"]) for r in group)
        values = [float(r["cpu_percent_one_core"]) for r in group]
        sizes = [int(r["rss_bytes"]) for r in group]
        if any(not math.isfinite(v) or v < 0 for v in values) or min(sizes) < 0:
            raise ValueError("Mẫu CPU hoặc RSS không hợp lệ")
        cpu.append(sum(values) / logical)
        ram.append(sum(sizes) / (1024 ** 2))
    if times != sorted(times):
        raise ValueError("Các mốc UTC sai thứ tự")
    seconds = (times[-len(pids)] - times[0]).total_seconds()
    return dict(samples=len(cpu), mean_interval_s=seconds / (len(cpu) - 1),
                cpu_mean=fmean(cpu), cpu_max=max(cpu), rss_mean_mib=fmean(ram), rss_max_mib=max(ram))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("date", nargs="?", default="20261229")
    args = parser.parse_args()
    datetime.strptime(args.date, "%Y%m%d")
    peak = EVIDENCE / f"tv1_m43_peak_{args.date}.json"
    meta = json.loads(peak.read_text(encoding="utf-8"))
    pids = [meta[k] for k in ("service", "tray", "launcher")]
    for phase in ("idle", "peak"):
        rows = read_rows(EVIDENCE / f"tv1_m43_{phase}_{args.date}.csv")
        print("M4.3", phase, summarize(rows, phase, pids, meta["logical_cpus"]))
    print("M4.3 DNS", meta)
    for run in (4, 6, 7):
        rows = read_rows(PREVIOUS / "m_bo_sung" / f"m5_rut_mang_lan{run}.csv")
        lost = [r for r in rows if r["toi_duoc_server"] == "0"]
        # Giữ riêng hai cách đếm để thấy khác biệt tại mốc phát hiện mất kết nối.
        after = [r for prev, r in zip(rows, rows[1:])
                 if prev["toi_duoc_server"] == r["toi_duoc_server"] == "0"]
        for label, group in (("all", lost), ("after_transition", after)):
            lat = [float(r["dns_chan_ms"]) for r in group if r["dns_chan_ms"]]
            print("M5", run, label, dict(rows=len(group), recorded=len(lat), empty=len(group)-len(lat),
                                         median_ms=median(lat), max_ms=max(lat)))
    clock = read_rows(PREVIOUS / "f1_chinh_xac_60_phut.csv")
    nearest = min(clock, key=lambda r: abs(float(r["giay_that"]) - 3600))
    worst = max(clock, key=lambda r: abs(float(r["chenh_lech"])))
    print("M6", len(clock), "nearest", nearest, "worst", worst, "last", clock[-1])


if __name__ == "__main__":
    main()
