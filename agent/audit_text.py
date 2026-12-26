"""Câu chữ thân thiện cho màn hình của trẻ: ai đổi quy tắc, đổi gì, trước đó ra sao (NT4, NT5)."""
from datetime import datetime

PARENT = "Phụ huynh"
CATEGORIES = {
    "education": "Học tập", "entertainment": "Giải trí", "social": "Mạng xã hội",
    "games": "Trò chơi", "adult": "Nội dung không hợp lứa tuổi", "uncategorized": "Trang chưa phân loại",
}
# trường danh sách -> (câu khi thêm mục, câu khi bớt mục)
LISTS = {
    "blocked_domains": ("Thêm trang web bị chặn", "Trang web không còn bị chặn"),
    "allowed_domains": ("Thêm trang web em được mở", "Trang web không còn được mở riêng"),
    "blocked_apps": ("Thêm ứng dụng bị chặn", "Ứng dụng không còn bị chặn"),
    "allowed_apps": ("Thêm ứng dụng em được dùng", "Ứng dụng không còn được mở riêng"),
}


def who(name) -> str:
    """Tên hiển thị của người đặt luật. Tài khoản đặt tên chung ("parent") thì gọi là "Phụ huynh"."""
    name = str(name or "").strip()
    return PARENT if name.lower() in ("", "parent", "admin", "phụ huynh") else name


def reason_line(author, reason) -> str:
    """Lý do kèm người viết. Câu có sẵn do hệ thống viết thì không được ghi là của phụ huynh (NT4)."""
    if not reason:
        return ""
    system = reason.startswith(("Quy định an toàn mặc định", "Quy định đã hết hạn"))
    name = "ứng dụng" if system else who(author)
    return f"Lý do từ {'phụ huynh' if name == PARENT else name}: {reason}"


def duration(minutes) -> str:
    """600 -> "10 giờ"; 90 -> "1 giờ 30 phút"."""
    hours, rest = divmod(round(minutes), 60)
    parts = ([f"{hours} giờ"] if hours else []) + ([f"{rest} phút"] if rest or not hours else [])
    return " ".join(parts)


def number(value) -> str:
    """Số kiểu Việt Nam: 8.2 -> "8,2"."""
    return f"{value:g}".replace(".", ",")


def _day(ts) -> str:
    when = datetime.fromtimestamp(ts)
    days = (datetime.now().date() - when.date()).days
    return f"{when:%H:%M} " + {0: "hôm nay", 1: "hôm qua"}.get(days, f"ngày {when.day}/{when.month}")


def _names(items) -> list:
    return [x if isinstance(x, str) else str(x.get("label") or x.get("name") or "?") for x in items or []]


def _policy_lines(author, old, new) -> list:
    lines = []
    for key, label in (("weekday_minutes", "Ngày thường"), ("weekend_minutes", "Cuối tuần")):
        if key in new:
            before = f" (trước đây {duration(old[key])})" if old.get(key) is not None else ""
            lines.append(f"{label} em được dùng máy {duration(new[key])}{before}.")
    if "slots" in new:
        lines.append(f"Khung giờ được dùng máy: {number(new['slots'])} giờ mỗi tuần (trước đây {number(old['slots'])} giờ).")
    for category, action in (new.get("category_actions") or {}).items():
        name = CATEGORIES.get(category, category)
        lines.append(f"{name}: em được mở (trước đây bị chặn)." if action == "allow"
                     else f"{name}: tạm thời bị chặn (trước đây được mở).")
    for key, (added, removed) in LISTS.items():
        if key in new:
            before, after = _names(old.get(key)), _names(new[key])
            for text, items in ((added, [x for x in after if x not in before]),
                                (removed, [x for x in before if x not in after])):
                if items:
                    lines.append(f"{text}: {', '.join(items)}.")
    if "safesearch" in new:
        lines.append(("Đã bật" if new["safesearch"] else "Đã tắt") + " tìm kiếm an toàn.")
    if "block_doh" in new:
        lines.append(("Đã bật" if new["block_doh"] else "Đã tắt") + " lớp bảo vệ cho bộ lọc web.")
    if new.get("reason"):
        lines.append(reason_line(author, new["reason"]))
    return lines


def describe(entry) -> tuple:
    """Trả về (tiêu đề, [dòng chi tiết]) của một mục nhật ký."""
    action, old, new = entry.get("action"), entry.get("old") or {}, entry.get("new") or {}
    actor = who(entry.get("actor"))
    what = {
        "create_child": f"{actor} tạo hồ sơ cho em",
        "create_pairing": f"{actor} tạo mã để ghép máy",
        "enroll": "Máy này bắt đầu dùng OpenGuard Kids",
        "policy": f"{actor} đổi quy tắc",
        "lock": f"{actor} tạm khóa máy",
        "unlock": f"{actor} mở khóa máy",
        "add_time": f"{actor} cho em thêm 15 phút",
        "erase": f"{actor} xóa dữ liệu trên máy này",
        "erase_child": f"{actor} xóa toàn bộ dữ liệu của em",
        "clock_skew": "Giờ trên máy bị lệch so với giờ thật. Thời gian dùng máy vẫn tính đúng",
        "uninstall": f"{actor} gỡ OpenGuard Kids khỏi một máy",
        "revoke": f"{actor} ngừng dùng ứng dụng trên một máy",
        "respond": f"{actor} {'đồng ý' if new.get('approved') else 'chưa đồng ý'} cho em thêm 15 phút",
    }.get(action, f"{actor} thực hiện một thay đổi")
    if action == "respond" and new.get("type") == "wrong_block":
        what = f"{actor} {'mở chặn' if new.get('approved') else 'vẫn chặn'} {new.get('subject') or 'mục em đã báo'}"
    lines = _policy_lines(entry.get("actor"), old, new) if action == "policy" else []
    if action == "respond" and new.get("response"):
        lines = [reason_line(entry.get("actor"), new["response"])]
    return f"{_day(entry.get('ts', 0))} · {what}", lines


def answers(requests) -> list:
    """Yêu cầu của trẻ và câu trả lời, đang chờ xếp trước: [(kết quả, dòng lý do)]."""
    result = []
    for r in requests or []:
        when = _day(r["ts"]) if r.get("ts") else ""
        if r.get("type") in ("more_time", "extra_time"):
            what, yes, no = "Em xin thêm 15 phút", "✓ Phụ huynh đồng ý", "✗ Phụ huynh chưa đồng ý"
        else:
            what = f"Em báo chặn nhầm {r.get('subject') or ''}".rstrip()
            yes, no = "✓ Phụ huynh đã mở chặn", "✗ Phụ huynh vẫn chặn"
        state = {"approved": yes, "denied": no, "expired": "Đã hết hạn vì qua ngày mới"}.get(r.get("state"), "… Đang chờ trả lời")
        result.append((f"{when} · {what}: {state}", reason_line(PARENT, r.get("response"))))
    return result
