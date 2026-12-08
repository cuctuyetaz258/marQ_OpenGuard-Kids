"""Đánh giá bộ lọc trên bộ 50 miền cần chặn + 20 miền giáo dục (+ SafeSearch, miễn chặn).

Hai chế độ:

* offline (mặc định): gọi thẳng DomainFilter — nhanh, không cần mạng.
* live: hỏi DNS proxy thật đang chạy, rồi đọc gói trả lời để biết bị chặn hay không.

    python tests/network/eval_filter.py
    python tests/network/eval_filter.py --live --server 127.0.0.1 --port 53

Kết quả ghi vào tests/evidence/filter_eval_<mode>.csv và .md.
Tiêu chí đạt: chặn đúng >= 48/50 và 0 chặn nhầm trên 20 miền giáo dục.
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent.filters import dns_message as dm  # noqa: E402
from agent.filters.domain_filter import DomainFilter  # noqa: E402
from agent.filters.policy import default_policy  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "domains.csv"
EVIDENCE = ROOT / "tests" / "evidence"
SAFE_TARGETS = {"forcesafesearch.google.com", "strict.bing.com", "safe.duckduckgo.com",
                "restrict.youtube.com", "restrictmoderate.youtube.com"}


def load_fixture(path: Path = FIXTURE) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def classify_offline(domain: str, flt: DomainFilter) -> tuple[str, str]:
    d = flt.decide(domain)
    action = "block" if d.blocked else d.action
    return action, f"rule={d.rule}; category={d.category}"


def classify_live(domain: str, server: str, port: int, upstream: str) -> tuple[str, str]:
    from dns_query import query  # noqa: WPS433

    try:
        reply, ms = query(domain, server, port, dm.QTYPE_A)
    except OSError as exc:
        return "error", str(exc)
    rcode = dm.get_rcode(reply)
    answers = dm.parse_answers(reply)
    values = [r.value for r in answers if r.value]
    detail = f"rcode={rcode}; answers={values}; {ms:.1f}ms"
    if any(v in ("0.0.0.0", "::") for v in values):
        return "block", detail
    if any(r.rtype == dm.QTYPE_CNAME and r.value in SAFE_TARGETS for r in answers):
        return "safesearch", detail
    if rcode == dm.RCODE_NXDOMAIN:
        # NXDOMAIN có thể do miền không tồn tại thật: hỏi thẳng upstream để phân biệt
        try:
            direct, _ = query(domain, upstream, 53, dm.QTYPE_A)
            if dm.get_rcode(direct) == dm.RCODE_NXDOMAIN:
                return "allow", detail + "; miền không tồn tại ở upstream (proxy không chặn)"
        except OSError:
            pass
        return "block", detail
    return "allow", detail


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--server", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=53)
    ap.add_argument("--upstream", default="1.1.1.1", help="DNS thật để đối chiếu NXDOMAIN")
    args = ap.parse_args()

    rows = load_fixture()
    flt = DomainFilter(default_policy())
    mode = "live" if args.live else "offline"
    results = []
    for row in rows:
        if args.live:
            got, detail = classify_live(row["domain"], args.server, args.port, args.upstream)
        else:
            got, detail = classify_offline(row["domain"], flt)
        results.append({**row, "actual_action": got, "pass": got == row["expected_action"],
                        "detail": detail})

    EVIDENCE.mkdir(parents=True, exist_ok=True)
    csv_path = EVIDENCE / f"filter_eval_{mode}.csv"
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        w.writeheader()
        w.writerows(results)

    by_group = defaultdict(lambda: [0, 0])
    for r in results:
        by_group[r["group"]][1] += 1
        by_group[r["group"]][0] += int(r["pass"])
    block_rows = [r for r in results if r["expected_action"] == "block"]
    edu_rows = [r for r in results if r["group"] == "education"]
    blocked_ok = sum(r["actual_action"] == "block" for r in block_rows)
    false_pos = sum(r["actual_action"] == "block" for r in edu_rows)
    passed = blocked_ok >= 0.95 * len(block_rows) and false_pos == 0

    lines = [
        f"# Kết quả đánh giá bộ lọc ({mode})",
        "",
        f"- Thời điểm chạy: {datetime.now().isoformat(timespec='seconds')}",
        f"- Chặn đúng: **{blocked_ok}/{len(block_rows)}** "
        f"({100 * blocked_ok / max(1, len(block_rows)):.1f}%) — yêu cầu ≥ 95%",
        f"- Chặn nhầm miền giáo dục: **{false_pos}/{len(edu_rows)}** — yêu cầu 0",
        f"- Kết luận: **{'ĐẠT' if passed else 'CHƯA ĐẠT'}**",
        "",
        "| Nhóm | Đúng / Tổng |",
        "| --- | --- |",
    ]
    lines += [f"| {g} | {ok}/{n} |" for g, (ok, n) in by_group.items()]
    lines += ["", "| Tên miền | Nhóm | Kỳ vọng | Thực tế | Đạt | Chi tiết |",
              "| --- | --- | --- | --- | --- | --- |"]
    lines += [f"| {r['domain']} | {r['group']} | {r['expected_action']} | {r['actual_action']} | "
              f"{'✅' if r['pass'] else '❌'} | {r['detail']} |" for r in results]
    md_path = EVIDENCE / f"filter_eval_{mode}.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("\n".join(lines[:7]))
    print(f"Đã ghi: {csv_path} và {md_path}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
