"""Collect raw per-process CPU and working set for the M4 appendix."""
import argparse
import csv
from datetime import datetime, timezone
import time
import psutil


def main():
    p=argparse.ArgumentParser()
    p.add_argument("output")
    p.add_argument("condition",choices=["idle","peak"])
    p.add_argument("pids",type=int,nargs="+")
    p.add_argument("--samples",type=int,default=30)
    args=p.parse_args()
    processes=[psutil.Process(pid) for pid in args.pids]
    with open(args.output,"x",newline="",encoding="utf-8") as stream:
        rows=csv.writer(stream)
        rows.writerow(["utc","condition","pid","cpu_percent_one_core","rss_bytes"])
        for proc in processes:
            proc.cpu_percent()
        for _ in range(args.samples):
            time.sleep(1)
            for proc in processes:
                rows.writerow([datetime.now(timezone.utc).isoformat(),args.condition,proc.pid,
                               proc.cpu_percent(),proc.memory_info().rss])
            stream.flush()


if __name__=="__main__":
    main()
