"""Nạp dữ liệu phân loại từ thư mục ``data/``.

Có 4 tệp dữ liệu, đều là văn bản thường để phụ huynh/giảng viên đọc được:

* ``categories.csv``     — tên miền -> 1 trong 6 nhóm nội dung.
* ``exempt_domains.txt`` — miễn chặn vĩnh viễn (trường học, 111, cứu hộ).
* ``doh_endpoints.txt``  — máy chủ DNS-over-HTTPS cần chặn để chống đi vòng.
* ``safesearch.csv``     — tên miền tìm kiếm -> tên miền "an toàn" tương ứng.

Dòng bắt đầu bằng ``#`` là chú thích và bị bỏ qua.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Tuple

from .domains import in_suffix_set, match_suffix, normalize

DATA_DIR = Path(__file__).resolve().parent / "data"

# 6 nhóm nội dung theo đề (F2). Khóa tiếng Anh dùng trong mã và giao thức,
# nhãn tiếng Việt dùng để hiển thị cho trẻ và phụ huynh.
CATEGORIES = {
    "education": "Giáo dục",
    "entertainment": "Giải trí",
    "social": "Mạng xã hội",
    "games": "Trò chơi",
    "adult": "Không phù hợp lứa tuổi",
    "uncategorized": "Chưa phân loại",
}

# Tên miền "chim hoàng yến" (canary) của Firefox: nếu trả NXDOMAIN, Firefox
# tự tắt DNS-over-HTTPS mặc định.
DOH_CANARY_DOMAINS = {"use-application-dns.net"}


def _read_lines(path: Path) -> list[str]:
    """Đọc tệp văn bản, bỏ dòng trống và dòng chú thích '#'."""
    if not path.exists():
        return []
    out = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            out.append(line)
    return out


def _read_csv(path: Path, key: str, value: str) -> dict[str, str]:
    """Đọc CSV hai cột thành dict {tên miền đã chuẩn hóa: giá trị}."""
    lines = _read_lines(path)
    result: dict[str, str] = {}
    for row in csv.DictReader(lines):
        k, v = normalize(row.get(key, "")), (row.get(value) or "").strip()
        if k and v:
            result[k] = v
    return result


@dataclass
class CategoryDB:
    """Kho dữ liệu phân loại dùng chung cho bộ lọc DNS."""

    categories: dict[str, str] = field(default_factory=dict)
    exempt: set[str] = field(default_factory=set)
    doh_endpoints: set[str] = field(default_factory=set)
    safesearch: dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls, data_dir: Path = DATA_DIR) -> "CategoryDB":
        cats = _read_csv(data_dir / "categories.csv", "domain", "category")
        unknown = {c for c in cats.values() if c not in CATEGORIES}
        if unknown:
            raise ValueError(f"categories.csv có nhóm không hợp lệ: {unknown}")
        return cls(
            categories=cats,
            exempt={normalize(x) for x in _read_lines(data_dir / "exempt_domains.txt")},
            doh_endpoints={normalize(x) for x in _read_lines(data_dir / "doh_endpoints.txt")},
            safesearch=_read_csv(data_dir / "safesearch.csv", "domain", "target"),
        )

    # ----- Tra cứu -----
    def category_of(self, domain: str) -> Tuple[str, Optional[str]]:
        """Trả về (nhóm, hậu tố khớp). Không có trong bảng -> 'uncategorized'."""
        hit = match_suffix(domain, self.categories)
        if hit is None:
            return "uncategorized", None
        return hit[1], hit[0]

    def exempt_match(self, domain: str) -> Optional[str]:
        return in_suffix_set(domain, self.exempt)

    def doh_match(self, domain: str) -> Optional[str]:
        return in_suffix_set(domain, self.doh_endpoints)

    def safesearch_target(self, domain: str) -> Optional[str]:
        """SafeSearch chỉ khớp chính xác tên miền (không khớp miền con)."""
        return self.safesearch.get(normalize(domain))

    def counts(self) -> dict[str, int]:
        """Số mục theo từng nhóm — dùng cho báo cáo và kiểm thử."""
        result = {c: 0 for c in CATEGORIES}
        for c in self.categories.values():
            result[c] += 1
        return result


_default_db: Optional[CategoryDB] = None


def default_db() -> CategoryDB:
    """Nạp dữ liệu một lần và dùng lại (tránh đọc tệp mỗi truy vấn DNS)."""
    global _default_db
    if _default_db is None:
        _default_db = CategoryDB.load()
    return _default_db
