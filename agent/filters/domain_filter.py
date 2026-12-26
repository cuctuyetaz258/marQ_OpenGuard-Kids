""""Bộ não" của bộ lọc tên miền: nhận một tên miền, trả về quyết định.

Thứ tự xét (luật nào khớp trước thì dùng luật đó):

    1. Miễn chặn vĩnh viễn (trường học, 111, cứu hộ, máy chủ OGK) -> CHO PHÉP
    2. Phụ huynh cho phép riêng                                   -> CHO PHÉP (*)
    3. Phụ huynh chặn riêng                                       -> CHẶN
    4. Tên miền canary của DoH                                    -> NXDOMAIN
       Máy chủ DNS-over-HTTPS (nếu bật chống đi vòng)             -> CHẶN
    5. Nhóm nội dung bị chặn (ví dụ Mạng xã hội)                  -> CHẶN
    6. Công cụ tìm kiếm / YouTube (nếu bật SafeSearch)            -> CHUYỂN sang bản an toàn
    7. Còn lại                                                    -> CHO PHÉP

(*) Miền được phụ huynh cho phép vẫn đi qua bước 6 (SafeSearch).

Mô-đun này KHÔNG đụng tới mạng, nên kiểm thử được rất nhanh và chính xác.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .categories import CATEGORIES, DOH_CANARY_DOMAINS, CategoryDB, default_db
from .domains import in_suffix_set, normalize, registrable_domain
from .policy import BLOCK, DEFAULT_OWNER, FilterPolicy

# Các hành động có thể trả về
ALLOW = "allow"
BLOCK_ACTION = "block"
SAFESEARCH = "safesearch"
NXDOMAIN = "nxdomain"

SYSTEM_OWNER = "Quy định an toàn của OpenGuard Kids"
BYPASS_LABEL = "Công cụ vượt rào"


@dataclass
class Decision:
    action: str                       # allow | block | safesearch | nxdomain
    domain: str                       # tên miền đầy đủ được hỏi
    subject: str                      # tên miền cấp hai (dùng cho sự kiện)
    category: str                     # khóa nhóm: education, social, ...
    rule: str                         # luật đã khớp: exempt, parent_allow, ...
    matched: Optional[str] = None     # hậu tố đã khớp trong danh sách
    target: Optional[str] = None      # tên miền an toàn khi action = safesearch
    reason: str = ""                  # câu giải thích cho trẻ
    rule_owner: str = ""              # ai đặt luật

    @property
    def blocked(self) -> bool:
        return self.action in (BLOCK_ACTION, NXDOMAIN)

    @property
    def category_label(self) -> str:
        # Trang VPN/proxy không thuộc 6 nhóm nội dung: hiển thị nhãn riêng cho dễ hiểu
        if self.rule == "bypass_tool":
            return BYPASS_LABEL
        return CATEGORIES.get(self.category, self.category)


class DomainFilter:
    """Ra quyết định cho từng tên miền theo chính sách hiện hành."""

    def __init__(self, policy: Optional[FilterPolicy] = None, db: Optional[CategoryDB] = None):
        self.db = db or default_db()
        self.policy = policy or FilterPolicy()

    def update_policy(self, policy: FilterPolicy) -> None:
        """Đổi chính sách khi TV1 nhận luật mới. Gán một biến là thao tác
        nguyên tử trong Python nên các luồng DNS đang chạy không bị lỗi."""
        self.policy = policy

    def decide(self, domain: str) -> Decision:
        p = self.policy
        d = normalize(domain)
        subject = registrable_domain(d)
        category, _ = self.db.category_of(d)
        owner = p.set_by or DEFAULT_OWNER

        def make(action, rule, matched=None, target=None, reason="", rule_owner=owner):
            return Decision(action, d, subject, category, rule, matched, target, reason, rule_owner)

        # 1. Miễn chặn vĩnh viễn — an toàn được ưu tiên tuyệt đối (NT6)
        hit = self.db.exempt_match(d)
        if hit is None and p.server_host and in_suffix_set(d, {p.server_host}):
            hit = p.server_host
        if hit:
            return make(ALLOW, "exempt", hit, rule_owner=SYSTEM_OWNER)

        # 2. Phụ huynh cho phép riêng
        hit = in_suffix_set(d, p.allowed_domains)
        if hit:
            return self._maybe_safesearch(make(ALLOW, "parent_allow", hit))

        # 3. Phụ huynh chặn riêng
        hit = in_suffix_set(d, p.blocked_domains)
        if hit:
            return make(BLOCK_ACTION, "parent_block", hit,
                        reason=f"Trang {subject} đã được phụ huynh thêm vào danh sách chặn.")

        # 4. Chống đi vòng: DNS-over-HTTPS, VPN, proxy web (bật bằng cờ block_doh)
        if p.block_doh:
            if in_suffix_set(d, DOH_CANARY_DOMAINS):
                return make(NXDOMAIN, "doh_canary", d, rule_owner=SYSTEM_OWNER)
            hit = self.db.doh_match(d)
            if hit:
                return make(BLOCK_ACTION, "doh", hit, rule_owner=SYSTEM_OWNER,
                            reason="Đây là dịch vụ DNS bí mật có thể vượt qua bộ lọc, "
                                   "nên máy tính không dùng nó.")
            # Trang tải / máy chủ của VPN và proxy web (M3 dòng 4)
            hit = self.db.bypass_match(d)
            if hit:
                return make(BLOCK_ACTION, "bypass_tool", hit, rule_owner=SYSTEM_OWNER,
                            reason=f"Trang {subject} cung cấp công cụ vượt rào (VPN/proxy) "
                                   "có thể tắt bộ lọc an toàn, nên máy tính không mở trang này.")

        # 5. Theo nhóm nội dung
        if p.category_actions.get(category) == BLOCK:
            matched = self.db.category_of(d)[1]
            owner_cat = SYSTEM_OWNER if category == "adult" else owner
            return make(BLOCK_ACTION, "category", matched, rule_owner=owner_cat,
                        reason=f"Trang {subject} thuộc nhóm “{CATEGORIES[category]}”, "
                               f"chưa phù hợp với lứa tuổi của em.")

        # 6 + 7. SafeSearch hoặc cho phép
        return self._maybe_safesearch(make(ALLOW, "default"))

    def _maybe_safesearch(self, dec: Decision) -> Decision:
        if not self.policy.safesearch:
            return dec
        target = self.db.safesearch_target(dec.domain)
        if target:
            dec.action, dec.rule, dec.target = SAFESEARCH, "safesearch", target
            dec.rule_owner = SYSTEM_OWNER
        return dec
