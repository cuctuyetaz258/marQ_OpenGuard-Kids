# Mẫu dữ liệu dùng chung (bản đề xuất của TV2 — chờ TV1, TV3 xác nhận)

Tuần 1 cần một bộ mẫu chung để ba phần nối được với nhau. Bản này tổng hợp từ
`docs/FILTER_INTERFACE.md` và `agent/filters/data/sample_policy.json`.
Phần của TV2 (luật lọc, sự kiện bộ lọc) đã khớp với mã đang chạy. Các trường đánh dấu **(đề xuất)**
thuộc phần của TV1/TV3 và cần hai bạn xác nhận hoặc sửa.

## 1. Luật (TV3 phát → TV1 lưu → TV2 áp dụng)

Mẫu đầy đủ phần lọc: `agent/filters/data/sample_policy.json`. Trường bắt buộc cho bộ lọc:
`policy_id`, `version`, `set_by`, `category_actions`, `blocked_domains`, `allowed_domains`,
`safesearch`, `block_doh`, `blocked_apps`, `allowed_apps`, `server_host`.

Phong bì bao ngoài **(đề xuất)**:

```json
{
  "policy": { "...": "các trường ở trên + hạn mức, khung giờ do TV1/TV3 bổ sung" },
  "issued_at": "2026-12-06T12:00:00+00:00",
  "expires_after_days": 7,
  "hmac": "<hex HMAC-SHA256 của JSON chuẩn hóa của policy>"
}
```

TV1 kiểm tra `hmac` trước khi gọi `dns.update_policy()` / `apps.update_policy()`.

## 2. Sự kiện F3 (TV2/TV1 phát → TV3 nhận)

Đúng 7 trường, đã có trong `agent/filters/notices.py`:

```json
{"ts": "2026-12-06T12:01:05+00:00", "device_id": "dev-001", "child_id": "child-an",
 "type": "blocked_domain", "subject": "tiktok.com", "duration_sec": 0, "policy_id": "pol-demo-001"}
```

Lô gửi lên server **(đề xuất)**: `{"batch_id": "<uuid>", "events": [ ... ]}`. Gửi lại cùng `batch_id`
thì server chỉ ghi một lần (idempotency).

## 3. Lệnh khẩn (TV3 → TV1) **(đề xuất)**

```json
{"command_id": "cmd-123", "type": "lock | unlock | add_time", "minutes": 15, "issued_at": "...", "hmac": "..."}
```

## 4. Yêu cầu của trẻ (TV1 → TV3) **(đề xuất)**

```json
{"request_id": "req-456", "type": "more_time | report_wrong_block", "subject": "chess.com",
 "minutes": 15, "child_id": "child-an", "ts": "..."}
```

`report_wrong_block` lấy `subject` từ `BlockNotice.subject` khi `can_report = true`.

## 5. Khi luật hết hạn do mất mạng

N = 7 ngày. Quá N ngày không đồng bộ, TV1 chuyển sang `default_policy()` (mặc định an toàn 6–11 tuổi),
không mở hết và không chặn hết. Danh sách miễn chặn (trường học, 111, cứu hộ) luôn hoạt động.
Lý do chọn N = 7: đủ dài cho kỳ nghỉ cuối tuần/đi xa ngắn, đủ ngắn để luật cũ không tồn tại vô thời hạn.
