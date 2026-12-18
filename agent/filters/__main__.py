"""Chạy toàn bộ bộ lọc (DNS proxy + kiểm soát ứng dụng) để demo hoặc đo đạc.

    python -m agent.filters                       # cổng 53, chính sách mặc định 6–11 tuổi
    python -m agent.filters --port 15353 --policy agent/filters/data/sample_policy.json

Trong sản phẩm thật, TV1 khởi động hai thành phần này bên trong Windows Service.
"""

from __future__ import annotations

import argparse
import time

from .app_control import AppController
from .dns_proxy import DNSProxy
from .notices import print_event, print_notice
from .policy import FilterPolicy, default_policy


def main() -> None:
    ap = argparse.ArgumentParser(description="OpenGuard Kids — bộ lọc DNS và ứng dụng")
    ap.add_argument("--port", type=int, default=53)
    ap.add_argument("--policy")
    ap.add_argument("--upstream", action="append")
    ap.add_argument("--no-apps", action="store_true", help="Chỉ chạy DNS proxy")
    ap.add_argument("--dry-run", action="store_true", help="Không kết thúc ứng dụng, chỉ báo")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--no-ipv6", action="store_true",
                    help="Không nghe thêm [::1] (mặc định có, vì dns_enable.ps1 đặt DNS IPv6 = ::1)")
    args = ap.parse_args()

    policy = FilterPolicy.from_file(args.policy) if args.policy else default_policy()
    events = None if args.quiet else print_event
    dns = DNSProxy(policy, port=args.port, upstreams=args.upstream,
                   notice_sink=print_notice, event_sink=events,
                   also_ipv6_loopback=not args.no_ipv6)
    dns.start()
    apps = None
    if not args.no_apps:
        apps = AppController(policy, notice_sink=print_notice, event_sink=events,
                             dry_run=args.dry_run)
        apps.start()
    print(f"OpenGuard Kids filters: DNS {', '.join(dns.listening)} (upstream {dns.upstreams}), "
          f"kiểm soát ứng dụng: {'tắt' if apps is None else 'bật'}. Ctrl+C để dừng.", flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        dns.stop()
        if apps:
            apps.stop()
        print("Thống kê DNS:", dns.stats)


if __name__ == "__main__":
    main()
