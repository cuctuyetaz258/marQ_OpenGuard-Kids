# Trạng thái tích hợp (22/12/2026)

Nguồn: bản TV1 trong workspace + phần TV2 đã có trên GitHub (main c6a1bf3, báo cáo nhánh tv2-tuan1 ce0b4be). Các kiểm thử dưới đây được chạy trên Windows host bằng dữ liệu tổng hợp; không cài service, không sửa DNS/firewall, không khóa máy thật.

| Mục | Đã triển khai | Cần nghiệm thu/bổ sung |
|---|---|---|
| F1 | Quota ngày thường/cuối tuần, 7x48 slots, idle, monotonic, cảnh báo, grace, lock/unlock | Kiểm chứng chính xác M6 một giờ; quyền truy cập khẩn cấp khi Windows bị khóa; auto-start tray |
| F2 | DNS UDP/TCP, category/allow/block, SafeSearch, DoH, app control; nối TV1 qua callback | Máy lab DNS thật, giới hạn phạm vi tài khoản, đo lại và rà bypass |
| F3 | Event 7 trường, retry UUID, daily/weekly top apps/domains, blocked count, requests, 90-day pruning, erase generation | Thời lượng app lấy mẫu foreground (tên tiến trình), chưa xác minh sai số trên VM; audit/xóa và đồng bộ offline cần fault test |
| F4 | Nhiều trẻ/nhiều thiết bị, signed policy, HTTPS heartbeat 10s, WSS urgent command + ACK, audit, response | Đo phân bố latency và policy propagation trên mạng thật; fallback polling không cam kết dưới 5s |
| F5 | scrypt, lockout, secure cookie, CSRF, SQLAlchemy, HMAC, AES-GCM cho HMAC key, DPAPI cho enroll, TLS pin, access/refresh/revocation, ACL hướng dẫn | Rà ASVS, role admin/child-view web riêng, mã hóa toàn bộ cache/bản sao lưu; refresh token chỉ ràng buộc qua ID thiết bị, không có chứng minh possession riêng |
| NT1–NT6 | Tray có disclosure, giám sát hiện diện; reason/author, xin thêm giờ và báo nhầm; cùng báo cáo/audit; TV2 exemption list | Kiểm thử VM và auto-start; OS lock chưa đảm bảo truy cập khẩn cấp, cần xử lý trước nghiệm thu |
| Nộp bài | README, protocol, privacy, AI usage, demo mô phỏng; code và test | DOCX 20–30 trang, PDF tổng M1–M6, số đo M4 (CPU/RAM), M5 (fault), M6, video 5–7 phút, đóng góp từng thành viên |

## Kết quả test hiện tại

| Nhóm | Kết quả |
|---|---|
| TV1 unit và cache | 14 pass |
| TV1 pinned TLS và WSS fixture | 2 pass |
| TV2 unit + integration | 42 pass, 3 skip |
| TV3/TV1 API integration | 6 pass |
| Full E2E localhost | 1 pass |
| Tổng | **65 pass, 3 skip** |

TV2: hai ca so sánh Authenticode gọi PowerShell từ Python bị lỗi nạp module Security. Đã sửa test để skip rõ lý do khi comparator không chạy được, không đổi logic lọc. Kiểm tra riêng qua PowerShell hiện tại trả Python Software Foundation và Cloudflare, Inc. phù hợp với bộ đọc chữ ký. Ca skip còn lại phụ thuộc môi trường. WSS full E2E +15 phút quan sát 2.120s trong lần chạy cuối; đây là một ca localhost, không phải benchmark latency.

## Các giới hạn của bản hiện tại

- Chính sách lọc fallback mặc định sau 7 ngày; quota hết hiệu lực sẽ fail-open và thông báo. Nhóm cần thống nhất rõ lựa chọn này.
- Server và dashboard chạy TLS thử nghiệm; cert tự ký không dành cho production. Chưa chứng nhận ASVS.
- Child view hiện tại trong Windows tray; giao diện web parent có scope theo account. Chưa có tài khoản admin/child web độc lập.
- Khi dùng DNS port 53 và script đổi DNS trên lab, phải chạy script restore sau dừng service; không tự thay đổi cấu hình máy.
- Một số tài liệu TV2 còn ở nhánh report riêng; đồng bộ source LaTeX và PDF với nhóm trước khi nộp.
- Những file routes skeleton không chứa endpoint; các route đang ở server/main.py.

Không ghi số đo chưa thực hiện, không tuyên bố đã nghiệm thu Windows.

DNS integration: repaired ephemeral port binding to reserve one TCP/UDP port together; first rerun encountered WinError 10013 because original fixture selected a UDP-only free port.
