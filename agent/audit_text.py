"""Đổi nhật ký thay đổi luật thành câu dễ hiểu cho trẻ (NT5)."""
from datetime import datetime

ACTIONS = {
    "create_child": "tạo hồ sơ cho em",
    "create_pairing": "tạo mã ghép máy",
    "enroll": "Máy này đã được ghép",
    "policy": "đổi quy tắc",
    "lock": "khóa máy",
    "unlock": "mở khóa máy",
    "add_time": "cộng thêm 15 phút",
    "erase": "xóa dữ liệu trên máy",
    "erase_child": "xóa toàn bộ dữ liệu của em",
    "revoke": "ngắt máy khỏi hệ thống",
    "respond": "trả lời yêu cầu của em",
}
FIELDS = {
    "weekday_minutes": "Số phút ngày thường",
    "weekend_minutes": "Số phút cuối tuần",
    "slots": "Số giờ được phép mỗi tuần",
    "reason": "Lý do",
    "safesearch": "Tìm kiếm an toàn",
    "block_doh": "Chống vượt bộ lọc",
    "blocked_domains": "Trang web bị chặn",
    "allowed_domains": "Trang web được mở",
    "blocked_apps": "Ứng dụng bị chặn",
    "allowed_apps": "Ứng dụng được mở",
}
CATEGORIES = {
    "education": "Học tập", "entertainment": "Giải trí", "social": "Mạng xã hội",
    "games": "Trò chơi", "adult": "Không phù hợp lứa tuổi", "uncategorized": "Chưa phân loại",
}


def _value(v):
    if v is True:
        return "bật"
    if v is False:
        return "tắt"
    if v in (None, "", []):
        return "không có"
    if isinstance(v, list):
        return ", ".join(x if isinstance(x, str) else str(x.get("label") or x.get("name") or "?") for x in v)
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


def describe(entry):
    """Trả về (tiêu đề, [dòng chi tiết]) của một mục nhật ký."""
    action, old, new = entry.get("action"), entry.get("old") or {}, entry.get("new") or {}
    when = datetime.fromtimestamp(entry.get("ts", 0)).strftime("%H:%M ngày %d/%m")
    what = ACTIONS.get(action, str(action))
    title = f"{when} · {what}" if action == "enroll" else f"{when} · {entry.get('actor', '?')} {what}"
    if action == "respond":
        return title, [("Đồng ý" if new.get("approved") else "Chưa đồng ý") + f": {_value(new.get('response'))}"]
    lines = []
    for key, value in new.items():
        if key == "category_actions":
            names = {"allow": "cho phép", "block": "chặn"}
            for c, v in value.items():
                before = (old.get(key) or {}).get(c)
                lines.append(f"{CATEGORIES.get(c, c)}: {names.get(before, 'chưa đặt')} → {names.get(v, v)}")
        elif key in FIELDS:
            lines.append(f"{FIELDS[key]}: {_value(old.get(key))} → {_value(value)}")
    return title, lines
