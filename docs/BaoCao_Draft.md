# Báo cáo đồ án — bản nội dung dự thảo

> Bản thảo để nhóm hoàn thiện báo cáo DOCX 20–30 trang. Các mục CẦN BỔ SUNG cần bằng chứng thực; không nộp bản dự thảo như báo cáo hoàn chỉnh.

## 1. Giới thiệu

OpenGuard Kids hỗ trợ phụ huynh thiết lập thời lượng sử dụng máy tính Windows và chính sách truy cập ứng dụng, tên miền. Thiết kế đặt minh bạch ở trung tâm: trẻ biết ứng dụng đang hoạt động, được xem lý do chặn, người đặt luật, báo cáo và gửi yêu cầu. Đồ án triển khai trong môi trường giả lập/lab với dữ liệu tổng hợp.

## 2. Phạm vi yêu cầu và tiêu chí

- F1: quota ngày thường/cuối tuần, lịch 7×48, idle, cảnh báo và grace.
- F2: DNS filtering và app control; SafeSearch và chống bypass trong lab.
- F3: 7 trường dữ liệu được phép, báo cáo ngày/tuần, retention 90 ngày, xóa từ xa.
- F4: parent–child–device, đồng bộ luật ≤60s, lệnh khẩn qua WSS, audit.
- F5: xác thực, phân quyền, TLS, HMAC, token, bảo vệ khóa và ACL.
- NT1–NT6: tray minh bạch, tối thiểu dữ liệu, quyền xin thêm giờ/báo chặn nhầm, giải thích quy định, child view, ngoại lệ thiết yếu.

Theo dõi hiện trạng cụ thể tại IMPLEMENTATION_STATUS.md.

## 3. Kiến trúc

Dashboard và API chạy cùng origin. Agent ghép bằng mã một lần, nhận refresh token và khóa HMAC riêng. Luật đã xác thực được lưu để chạy ngoại tuyến. Bộ lọc cung cấp callback sự kiện và lý do chặn cho Agent. Child view nhận báo cáo cùng nguồn với phụ huynh.

## 4. TV1 — Agent Windows

- Windows SCM service vận hành cache, luồng heartbeat và WSS; không duy trì khi tray vắng mặt.
- Tray lấy GetLastInputInfo, trạng thái locked và tên executable foreground, không ghi tiêu đề cửa sổ.
- Screen-time engine tính elapsed bằng monotonic, loại thời gian khóa và idle sau 5 phút; dùng server reference khi có mạng.
- Ngày thường/cuối tuần quota riêng; lịch 30 phút; cảnh báo 10, 5, 1 phút và grace 60s trước khóa.
- Outbox dùng UUID; gửi lại tới khi server xác nhận. Lệnh signed được deduplicate trong cache.

CẦN BỔ SUNG: Hình ảnh tray thật, quota, khóa, resume; idle, restart, clock rollback, sai số một giờ.

## 5. TV2 — DNS và app filtering

Xem GIAI_THICH_CODE_TV2.md, FILTER_INTERFACE.md và báo cáo kỹ thuật mạng. Mô tả luồng DNS client → proxy → domain decision → upstream/blocked/SafeSearch, UDP/TCP và DNS fallback; precedence domain/app allowlist, rule category, protected apps và chống VPN bằng signature metadata. Phân biệt offline và live, không tuyên bố chặn mọi bypass.

CẦN BỔ SUNG: Chèn bảng độ trễ/độ chính xác từ evidence TV2 và ảnh packet capture; kiểm tra số liệu nhánh báo cáo mới nhất.

## 6. TV3 — Server và dashboard

FastAPI cung cấp route đăng nhập, quản lý trẻ, mã ghép, refresh, heartbeat, policy, events, requests, commands và audit. SQLAlchemy quản lý schema SQLite v1: parents, children, codes, devices, sessions, attempts, events, requests, commands, audit. Dashboard responsive hỗ trợ quota, lịch 7×48, nhóm tên miền, allow/block lists, ghép nhiều thiết bị, yêu cầu và nhật ký.

Sự kiện kiểm tra schema, identity và phạm vi child; UUID ngăn duplicate. Báo cáo tổng hợp UTC+7. Lệnh xóa tăng generation, từ chối dữ liệu upload cũ.

CẦN BỔ SUNG: ERD hoàn chỉnh, ảnh dashboard, thao tác thật, test nhiều người dùng.

## 7. Giao thức mạng

Xem PROTOCOL.md. HTTPS/TLS pin cho Agent và WSS lệnh khẩn. HMAC-SHA256 ký policy và command bằng khóa từng device. Heartbeat định kỳ 10s; ACK qua WSS hoặc HTTPS. Lệnh +15 phút chạy E2E localhost quan sát 2.120s (một lần đo, không phải thống kê).

CẦN BỔ SUNG: Packet capture, phân bố command latency, policy propagation, lỗi đường truyền.

## 8. Quyền riêng tư và an toàn

Xem PRIVACY.md, PRIVACY_CHILD.md, THREATMODEL.md. Chỉ thu 7 trường; không keylog, screen capture, URL đầy đủ. Hash scrypt, lockout 5/15 phút, secure cookie + CSRF, TLS pin và AES-GCM cho khóa HMAC server; DPAPI + ACL cho identity mới. Scope theo owner và device/child. Các điểm chưa đạt: role admin/child-web độc lập, ASVS, truy cập khẩn khi OS lock, bảo vệ toàn bộ backup.

## 9. Kiểm thử

| Nhóm | Kết quả |
|---|---|
| TV1 unit/cache/foreground | 14 pass |
| TV1 TLS/WSS fixture | 2 pass |
| TV2 | 42 pass, 3 skip |
| API integration | 6 pass |
| Full E2E | 1 pass |
| Tổng | 65 pass, 3 skip |

Các ca gồm HMAC tampering, quota/grace/idle, retry, TLS pin, phân quyền/CSRF, login lockout, báo cáo và erase, pairing-policy-request-command qua server thật. Xem lý do skip ở IMPLEMENTATION_STATUS.md.

## 10. Thực nghiệm M1–M6

| Mục | Bằng chứng |
|---|---|
| M1 | DNS capture TV2 trong tests/evidence |
| M2 | TV2 eval offline/live và DNS latency |
| M3 | TV2 DNS/DoH/VPN evidence |
| M4 | CẦN BỔ SUNG CPU/RAM service+tray+filter khi idle và tải |
| M5 | CẦN BỔ SUNG server off, mất mạng, reconnect, retry/erase và recovery time |
| M6 | CẦN BỔ SUNG clock rollback, idle/lock, sai số 1 giờ |

Chép số đo gốc và cách đo vào báo cáo kỹ thuật mạng; không dùng mục tiêu làm kết quả.

## 11. Đóng góp nhóm và AI

Xem PLAN.md và AI_USAGE.md. Thành viên tự xác nhận đóng góp theo commit, kiểm thử và tài liệu thực tế. Không suy đoán tỷ lệ công việc.

## 12. Kết luận

Bản tích hợp có các luồng cốt lõi và test tự động. Trước khi nộp, nhóm cần triển khai VM thật, chốt ngoại lệ an toàn và đo M4–M6, hoàn thiện ASVS, báo cáo 20–30 trang, video 5–7 phút. Không tuyên bố đạt chỉ tiêu chưa đo.
