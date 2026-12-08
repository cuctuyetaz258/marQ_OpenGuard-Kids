"""Chính sách lọc mà bộ lọc của TV2 cần biết.

Chính sách do phụ huynh đặt trên dashboard (TV3), được agent (TV1) tải về,
kiểm tra HMAC rồi chuyển cho bộ lọc bằng ``FilterPolicy.from_dict(...)``.
Bộ lọc chỉ đọc các trường liệt kê dưới đây; trường khác được bỏ qua, nên TV3
có thể thêm trường mới mà không làm hỏng bộ lọc.

Ví dụ JSON (xem đầy đủ ở ``data/sample_policy.json``)::

    {
      "policy_id": "pol-42", "version": 7, "set_by": "Mẹ",
      "category_actions": {"social": "block", "games": "allow"},
      "blocked_domains": ["truyen-tranh-x.test"],
      "allowed_domains": ["discord.com"],
      "safesearch": true, "block_doh": true,
      "blocked_apps": [{"name": "notepad.exe", "sha256": "ab12...", "label": "Notepad"}]
    }

Nếu agent chưa có chính sách nào (mới cài, chưa ghép thiết bị), bộ lọc dùng
``default_policy()`` — chính sách mặc định an toàn cho trẻ 6–11 tuổi.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

from .categories import CATEGORIES
from .domains import normalize

ALLOW, BLOCK = "allow", "block"

# Chính sách mặc định cho trẻ 6–11 tuổi (lý do chọn ghi trong docs/BaoCaoKyThuatMang.md).
DEFAULT_CATEGORY_ACTIONS_6_11 = {
    "education": ALLOW,       # học tập: luôn mở
    "entertainment": ALLOW,   # giải trí thiếu nhi: mở, nhưng ép SafeSearch / Restricted Mode
    "social": BLOCK,          # mạng xã hội: đa số yêu cầu từ 13 tuổi trở lên
    "games": BLOCK,           # trò chơi trực tuyến: phụ huynh chủ động mở nếu muốn
    "adult": BLOCK,           # không phù hợp lứa tuổi: luôn chặn
    "uncategorized": ALLOW,   # chưa phân loại: mở để tránh chặn nhầm trang học tập
}

DEFAULT_OWNER = "Mặc định an toàn cho trẻ 6–11 tuổi"


@dataclass
class AppRule:
    """Một luật ứng dụng: khớp theo tên tiến trình và/hoặc mã băm SHA-256."""

    name: str = ""        # tên tệp, ví dụ "notepad.exe" (không phân biệt hoa thường)
    sha256: str = ""      # mã băm 64 ký tự hex của tệp .exe
    label: str = ""       # tên hiển thị cho trẻ, ví dụ "Trò chơi Roblox"

    @classmethod
    def from_any(cls, item: Any) -> "AppRule":
        if isinstance(item, str):  # cho phép viết gọn "game.exe"
            return cls(name=item.strip().lower())
        return cls(
            name=str(item.get("name", "")).strip().lower(),
            sha256=str(item.get("sha256", "")).strip().lower(),
            label=str(item.get("label", "")).strip(),
        )

    def display(self) -> str:
        return self.label or self.name or (self.sha256[:12] + "…")


@dataclass
class FilterPolicy:
    policy_id: str = "default-6-11"
    version: int = 0
    child_id: Optional[str] = None
    set_by: str = DEFAULT_OWNER
    age_profile: str = "6-11"
    category_actions: dict[str, str] = field(
        default_factory=lambda: dict(DEFAULT_CATEGORY_ACTIONS_6_11))
    blocked_domains: list[str] = field(default_factory=list)
    allowed_domains: list[str] = field(default_factory=list)
    safesearch: bool = True
    block_doh: bool = True
    blocked_apps: list[AppRule] = field(default_factory=list)
    allowed_apps: list[AppRule] = field(default_factory=list)
    # Tên miền máy chủ OGK — không bao giờ chặn, nếu không agent mất đồng bộ.
    server_host: Optional[str] = None

    # ----- Chuyển đổi từ/đến JSON -----
    @classmethod
    def from_dict(cls, data: Optional[dict]) -> "FilterPolicy":
        if not data:
            return default_policy()
        actions = dict(DEFAULT_CATEGORY_ACTIONS_6_11)
        for cat, act in (data.get("category_actions") or {}).items():
            if cat in CATEGORIES and act in (ALLOW, BLOCK):
                actions[cat] = act
        actions["adult"] = BLOCK  # nhóm không phù hợp lứa tuổi luôn bị chặn
        return cls(
            policy_id=str(data.get("policy_id", "default-6-11")),
            version=int(data.get("version", 0)),
            child_id=data.get("child_id"),
            set_by=str(data.get("set_by") or "Phụ huynh"),
            age_profile=str(data.get("age_profile", "6-11")),
            category_actions=actions,
            blocked_domains=[normalize(d) for d in data.get("blocked_domains", []) if d],
            allowed_domains=[normalize(d) for d in data.get("allowed_domains", []) if d],
            safesearch=bool(data.get("safesearch", True)),
            block_doh=bool(data.get("block_doh", True)),
            blocked_apps=[AppRule.from_any(x) for x in data.get("blocked_apps", [])],
            allowed_apps=[AppRule.from_any(x) for x in data.get("allowed_apps", [])],
            server_host=normalize(data["server_host"]) if data.get("server_host") else None,
        )

    @classmethod
    def from_file(cls, path: str | Path) -> "FilterPolicy":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    def to_dict(self) -> dict:
        return asdict(self)


def default_policy() -> FilterPolicy:
    """Chính sách khi chưa có luật từ phụ huynh."""
    return FilterPolicy(set_by=DEFAULT_OWNER)
