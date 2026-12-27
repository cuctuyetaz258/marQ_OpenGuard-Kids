# Giao thức tích hợp TV1 – TV2 – TV3

Đây là đặc tả theo mã tích hợp hiện tại, thay cho bản đề xuất riêng của TV2.

| API | Giao thức |
|---|---|
| POST /auth/login | username, password → cookie Secure/HttpOnly/SameSite=Lax và csrf |
| GET /auth/me, POST /auth/logout | Phiên phụ huynh 12 giờ; ghi dữ liệu yêu cầu X-CSRF-Token |
| POST /parent/children | name → id; GET liệt kê trẻ và thiết bị thuộc tài khoản |
| POST /parent/children/{id}/pair | Mã 8 ký tự, dùng một lần, hết hạn sau 10 phút |
| POST /enroll | code, fingerprint SHA256 → device_id, child_id, refresh_token, hmac_key |
| POST /auth/refresh | device_id, refresh_token → access_token 15 phút |
| POST /device/uninstall | device_id, refresh_token, username, password → ok. Đúng mật khẩu phụ huynh của trẻ (hoặc admin) thì thu hồi thiết bị và ghi audit `uninstall`. 401 sai mật khẩu, 429 sai quá 5 lần, 410 đã thu hồi trước đó |
| POST /heartbeat | device_id, policy_version, used_seconds, status, clock_skew_seconds (chỉ khi giờ máy lệch quá 120 giây) → server_time, policy_version, generation, commands, child_view |
| GET /policy | Bearer token → envelope policy và signature (hmac là alias) |
| POST /events, /requests | items gồm id UUID và data; generation; trả accepted_ids |
| WSS /commands | Gửi access_token trong frame đầu; server gửi lệnh có hmac; Agent trả ack |
| POST /commands/ack | Fallback xác nhận lệnh qua HTTPS |
| POST /parent/children/{id}/policy | Sửa quota, slot, nhóm/lists domain/app, SafeSearch, DoH, lý do |
| POST /parent/devices/{id}/command | lock, unlock, add_time, erase, revoke |
| POST /parent/requests/{id}/respond | approved, response (được trống). Xin thêm giờ: cộng 15 phút. Báo chặn nhầm: tự mở chặn. Mỗi loại chỉ có một yêu cầu đang chờ; xin thêm giờ hết hạn lúc 0 giờ |
| GET /parent/children/{id}/report.csv | Báo cáo 7 ngày dạng CSV (UTF-8 có BOM), cùng số liệu với report?days=7 |
| GET /parent/children/{id}/report?days=1 hoặc 7 | Thống kê theo giờ VN (UTC+7), days=1 tính từ 0 giờ; kèm usage_by_day (7 ngày) và usage_by_week (4 tuần) |
| GET /parent/children/{id}/audit | Nhật ký thay đổi luật, thời gian, tác giả và old/new |

## Policy

`id` = `policy_id`, `author` = `set_by`; thêm version, weekday_minutes, weekend_minutes, slots (7 chuỗi 48 ký tự 0/1, T2 đến CN), reason, expires_at (Unix seconds), server_host cùng các thuộc tính TV2 trong sample_policy.json. Server ký toàn bộ object policy bằng HMAC-SHA256 với secret theo từng thiết bị, JSON UTF-8 sort_keys=True, separators=(",",":"), ensure_ascii=False. Chữ ký hex. Agent chỉ áp dụng luật đã xác minh, tải lại trước khi hết hạn; khi hết hiệu lực hoặc bản lưu trên máy bị sửa, cả DNS, ứng dụng và quota quay về quy tắc mặc định an toàn (2 giờ ngày thường, 3 giờ cuối tuần), rồi tải lại ở nhịp sau.

## Event

```json
{
  "ts": "2026-12-22T00:00:00+00:00",
  "device_id": "device-uuid",
  "child_id": "child-uuid",
  "type": "blocked_domain",
  "subject": "example.org",
  "duration_sec": 0,
  "policy_id": "policy-uuid"
}
```

Chỉ 7 trường; không nhận URL đầy đủ, path, nội dung màn hình hoặc phím bấm. Subject được trống với quota_warning, locked, unlock_request, override_granted; tên tệp .exe được có dấu cách. Lô có mục không hợp lệ bị từ chối cả lô (422); Agent chia nhỏ lô để chỉ bỏ mục hỏng. Request dùng more_time (extra_time là tên cũ, server tự đổi) hoặc wrong_block/report_wrong_block, subject là ứng dụng/tên miền nếu có. ID item UUID dùng để xử lý retry một lần. Sau erase, generation tăng; server từ chối generation cũ. Agent bỏ outbox/usage/child_view trước ACK. Thu hồi thiết bị vô hiệu hóa access và refresh token.

## Commands

Ví dụ {id, type: "add_time", minutes: 15, issued_at: Unix seconds, generation, hmac}. HMAC ký JSON object đầy đủ ngoại trừ trường hmac. Client lưu ID đã xử lý trước khi gửi ACK. Heartbeat là fallback; WSS là luồng ưu tiên. Lệnh unlock bỏ yêu cầu khóa của phụ huynh, không vượt qua đăng nhập Windows hoặc lịch/quota khác.

Không có yêu cầu upload dữ liệu nhạy cảm khác. Các trường alias được giữ để tương thích TV1/TV2.
