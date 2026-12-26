"""Danh sách trắng khẩn cấp (NT6): luôn cho phép khi máy bị khóa."""

EMERGENCY_DOMAINS = (
    "tongdai111.vn",
    "111.gov.vn",
    "chinhphu.vn",
)

EMERGENCY_PROCESSES = {
    "explorer.exe",
    "winlogon.exe",
    "csrss.exe",
    "lsass.exe",
    "services.exe",
    "svchost.exe",
    "dwm.exe",
    "taskmgr.exe",
    "sihost.exe",
    "shellexperiencehost.exe",
    "startmenuexperiencehost.exe",
    "osk.exe",           # Bàn phím ảo hỗ trợ
    "magnify.exe",       # Kính lúp hỗ trợ
    "narrator.exe",      # Trình đọc màn hình
    "yourphone.exe",     # Liên kết điện thoại (cuộc gọi)
    "phoneexperiencehost.exe",
}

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