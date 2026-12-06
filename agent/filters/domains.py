"""Tiện ích xử lý tên miền.

Ý tưởng chính: muốn chặn "tiktok.com" thì cũng phải chặn mọi miền con như
"www.tiktok.com", "m.tiktok.com", "a.b.tiktok.com". Cách làm là tách tên miền
thành các "hậu tố" từ dài đến ngắn rồi tra từng hậu tố trong danh sách:

    m.tiktok.com  ->  ["m.tiktok.com", "tiktok.com", "com"]

Hậu tố nào khớp trước (dài nhất, cụ thể nhất) sẽ được dùng.
"""

from __future__ import annotations

from typing import Iterable, Mapping, Optional, Tuple, TypeVar

T = TypeVar("T")

# Các đuôi hai cấp phổ biến. Với chúng, "tên miền cấp hai" phải lấy 3 nhãn,
# ví dụ "hcmus.edu.vn" chứ không phải "edu.vn". Danh sách rút gọn, đủ cho đồ án;
# bản đầy đủ là Public Suffix List (https://publicsuffix.org).
MULTI_PART_SUFFIXES = {
    "com.vn", "edu.vn", "gov.vn", "net.vn", "org.vn", "ac.vn", "info.vn",
    "biz.vn", "name.vn", "pro.vn", "health.vn", "int.vn",
    "co.uk", "org.uk", "ac.uk", "gov.uk",
    "com.au", "edu.au", "co.jp", "co.kr", "com.sg", "edu.sg", "com.br",
    "ogk.test",  # vùng tên miền mô phỏng của nhóm, để mỗi miền thử là một "trang" riêng
}


def normalize(domain: str) -> str:
    """Chuẩn hóa: bỏ khoảng trắng, chữ thường, bỏ dấu chấm cuối và tiền tố '*.'."""
    d = (domain or "").strip().lower().rstrip(".")
    if d.startswith("*."):
        d = d[2:]
    return d


def suffixes(domain: str) -> list[str]:
    """Trả về các hậu tố từ cụ thể nhất đến chung nhất.

    >>> suffixes("a.b.example.com")
    ['a.b.example.com', 'b.example.com', 'example.com', 'com']
    """
    labels = normalize(domain).split(".")
    return [".".join(labels[i:]) for i in range(len(labels)) if labels[i]]


def match_suffix(domain: str, table: Mapping[str, T]) -> Optional[Tuple[str, T]]:
    """Tìm mục khớp cụ thể nhất của ``domain`` trong ``table`` (miền và miền con).

    Trả về (hậu tố khớp, giá trị) hoặc None nếu không khớp.
    """
    for suf in suffixes(domain):
        if suf in table:
            return suf, table[suf]
    return None


def in_suffix_set(domain: str, names: Iterable[str]) -> Optional[str]:
    """Như ``match_suffix`` nhưng cho tập hợp tên miền; trả về hậu tố khớp."""
    name_set = names if isinstance(names, (set, frozenset, dict)) else set(names)
    for suf in suffixes(domain):
        if suf in name_set:
            return suf
    return None


def registrable_domain(domain: str) -> str:
    """Rút gọn về "tên miền cấp hai" để ghi sự kiện (nguyên tắc tối thiểu dữ liệu).

    >>> registrable_domain("m.video.tiktok.com")
    'tiktok.com'
    >>> registrable_domain("portal.hcmus.edu.vn")
    'hcmus.edu.vn'
    """
    labels = normalize(domain).split(".")
    if len(labels) <= 2:
        return ".".join(labels)
    last_two = ".".join(labels[-2:])
    if last_two in MULTI_PART_SUFFIXES:
        return ".".join(labels[-3:])
    return last_two


def is_valid_hostname(domain: str) -> bool:
    """Kiểm tra sơ bộ tên miền hợp lệ (độ dài, ký tự cho phép)."""
    d = normalize(domain)
    if not d or len(d) > 253:
        return False
    for label in d.split("."):
        if not label or len(label) > 63:
            return False
        if not all(c.isalnum() or c in "-_" for c in label):
            return False
    return True
