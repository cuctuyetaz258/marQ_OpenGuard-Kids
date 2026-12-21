# Quyền riêng tư và dữ liệu

Chỉ chạy trong lab với dữ liệu tổng hợp. Trẻ và phụ huynh được thông báo qua cửa sổ/tray; dịch vụ dừng khi không nhận được tray.

| Dữ liệu | Mục đích | Lưu giữ | Ai truy cập |
|---|---|---|---|
| Biệt danh trẻ, ID thiết bị | Ghép thiết bị, phân quyền | Đến khi quản trị/xóa tài khoản; nguyên mẫu chưa có xóa tài khoản hoàn chỉnh | Phụ huynh sở hữu; Agent của trẻ |
| 7 trường F3: ts, device_id, child_id, type, subject, duration_sec, policy_id | Báo cáo ngày/tuần | Tối đa 90 ngày; có lệnh erase theo device | Cùng phạm vi trẻ/phụ huynh |
| Yêu cầu và phản hồi | Xin thêm giờ, báo chặn nhầm | 90 ngày; erase theo device | Cùng phạm vi |
| Luật, audit old/new, người đặt, thời điểm, IP | Minh bạch và kiểm toán | Luật hiện tại đến khi thay đổi; audit 90 ngày | Phụ huynh sở hữu, trẻ thấy audit không kèm IP |
| Salt + scrypt hash, hash session/access/refresh/pairing | Xác thực | Phiên 12h; access 15 phút; pairing 10 phút; refresh đến thu hồi | Server |
| HMAC key riêng từng thiết bị | Xác thực luật/lệnh | Đến thu hồi; AES-GCM trên server; DPAPI + ACL khi enroll Windows mới | Server và thiết bị |

Không ghi full URL, nội dung web, phím bấm, ảnh màn hình, âm thanh, nội dung tài liệu hoặc tin nhắn. Tên app và tên miền chỉ là metadata. CSDL server và local state cần quyền truy cập OS riêng; không coi đây là mã hóa toàn bộ CSDL. Xóa từ xa dọn event/request/cache theo thiết bị, giữ bản ghi audit hoạt động xóa. Không hứa xóa lập tức nếu thiết bị đang ngoại tuyến; lệnh được giữ tới khi ACK. Hệ thống không xóa bản sao lưu bên ngoài. 
