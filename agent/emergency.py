"""Danh sách trắng khẩn cấp (NT6): luôn cho phép khi máy bị khóa."""

EMERGENCY_DOMAINS = (
    "tongdai111.vn",
    "111.gov.vn",
    "chinhphu.vn",
)

# Chỉ ứng dụng GỌI ĐIỆN của Windows (Phone Link). Không đưa explorer.exe, taskmgr.exe... vào đây:
# khóa Windows không tắt chương trình nào, còn miễn khóa cho chúng thì trẻ chỉ cần bấm ra desktop
# là máy không bao giờ khóa. Bàn phím ảo, kính lúp, trình đọc có sẵn ở màn hình khóa của Windows.
EMERGENCY_PROCESSES = {
    "yourphone.exe",
    "phoneexperiencehost.exe",
}
# Hoãn khóa tối đa chừng này cho một lần khóa, để không thể mở ứng dụng gọi điện mà dùng máy mãi
EMERGENCY_CALL_SECONDS = 300

EMERGENCY_NUMBERS_INFO = (
    "Nếu em cần giúp đỡ khẩn cấp, hãy gọi ngay:\n"
    "• Tổng đài Bảo vệ Trẻ em: 111 (miễn phí, 24/7)\n"
    "• Cấp cứu: 115  |  Cảnh sát: 113  |  Cứu hỏa: 114"
)


def is_emergency_process(name: str) -> bool:
    if not name:
        return False
    return name.strip().lower() in EMERGENCY_PROCESSES


def is_emergency_domain(domain: str) -> bool:
    if not domain:
        return False
    d = domain.strip().lower().rstrip(".")
    return any(d == allowed or d.endswith("." + allowed) for allowed in EMERGENCY_DOMAINS)