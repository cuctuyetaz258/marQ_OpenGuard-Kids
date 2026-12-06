"""Bộ lọc của OpenGuard Kids (phần việc TV2).

Các mô-đun chính, đọc theo thứ tự logic:

1. ``domains``       — chuẩn hóa tên miền, so khớp miền và miền con.
2. ``categories``    — nạp bảng phân loại 6 nhóm, danh sách miễn chặn, DoH, SafeSearch.
3. ``policy``        — chính sách lọc (luật của phụ huynh + mặc định cho trẻ 6–11 tuổi).
4. ``notices``       — lý do chặn gửi cho giao diện TV1 và sự kiện theo schema F3.
5. ``domain_filter`` — "bộ não" quyết định cho phép / chặn / chuyển SafeSearch.
6. ``dns_message``   — đọc và tạo gói tin DNS (định dạng nhị phân RFC 1035).
7. ``dns_proxy``     — máy chủ DNS cục bộ tại 127.0.0.1:53.
8. ``app_control``   — nhận diện ứng dụng bằng tên tiến trình và SHA-256.
"""
