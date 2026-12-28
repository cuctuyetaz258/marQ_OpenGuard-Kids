# Giao tiếp giữa bộ lọc (TV2) với agent (TV1) và server (TV3)

Tài liệu này là "hợp đồng" để ba phần nối được với nhau. Mã nguồn: [agent/filters](../agent/filters/).

## 1. Trường chính sách bộ lọc cần (TV3 phát, TV1 chuyển vào)

TV3 thêm các trường sau vào chính sách gửi cho agent (có thể nằm trong khối `filter` của chính sách tổng). Thiếu trường nào thì bộ lọc dùng giá trị mặc định cho trẻ 6–11 tuổi.

| Trường | Kiểu | Mặc định | Ý nghĩa |
| --- | --- | --- | --- |
| `policy_id` | chuỗi | `default-6-11` | Ghi vào sự kiện F3 để biết luật nào gây chặn. |
| `version` | số nguyên | 0 | Phiên bản chính sách, hiển thị cho trẻ. |
| `set_by` | chuỗi | `Phụ huynh` | Tên người đặt luật hiển thị cho trẻ (NT4), ví dụ "Mẹ". |
| `category_actions` | `{nhóm: "allow"/"block"}` | xem bên dưới | Hành động cho 6 nhóm: `education`, `entertainment`, `social`, `games`, `adult`, `uncategorized`. `adult` luôn bị chặn. |
| `blocked_domains` | mảng chuỗi | `[]` | Phụ huynh chặn thêm (chặn cả miền con). |
| `allowed_domains` | mảng chuỗi | `[]` | Phụ huynh cho phép riêng (thắng luật theo nhóm). |
| `safesearch` | bool | `true` | Ép SafeSearch Google/Bing/DuckDuckGo và YouTube Restricted Mode. |
| `block_doh` | bool | `true` | Chặn máy chủ DNS-over-HTTPS. |
| `blocked_apps` | mảng `{name, sha256, label}` hoặc chuỗi tên | `[]` | Ứng dụng bị chặn; khớp mã băm **hoặc** tên. |
| `allowed_apps` | mảng như trên | `[]` | Cho phép đích danh (theo mã băm) dù trùng tên bị chặn. |
| `server_host` | chuỗi | `null` | Tên miền máy chủ OGK — không bao giờ bị chặn. |

Mặc định 6–11 tuổi: giáo dục ✅, giải trí ✅ (kèm SafeSearch), mạng xã hội ⛔, trò chơi ⛔, không phù hợp ⛔, chưa phân loại ✅.

Lấy SHA-256 của một ứng dụng để phụ huynh nhập: `python -m agent.filters.app_control --hash "đường_dẫn.exe"`.

## 2. TV1 gọi bộ lọc như thế nào

```python
from agent.filters.policy import FilterPolicy
from agent.filters.dns_proxy import DNSProxy
from agent.filters.app_control import AppController

policy = FilterPolicy.from_dict(policy_json_da_kiem_tra_hmac)
dns = DNSProxy(policy, notice_sink=tray.show_block, event_sink=cache.enqueue_event,
               device_id=device_id, child_id=child_id)
apps = AppController(policy, notice_sink=tray.show_block, event_sink=cache.enqueue_event,
                     device_id=device_id, child_id=child_id)
dns.start(); apps.start()
# Khi heartbeat báo có chính sách mới:
dns.update_policy(new_policy); apps.update_policy(new_policy)
# Khi service dừng:
dns.stop(); apps.stop()
```

- `notice_sink(BlockNotice)` được gọi trong luồng của bộ lọc → TV1 nên đẩy vào hàng đợi rồi hiển thị ở tray (named pipe / HTTP 127.0.0.1).
- `event_sink(dict)` nhận sự kiện F3 → TV1 ghi vào SQLite cục bộ, gửi theo lô có idempotency key.
- Hai hàm này **không được ném lỗi làm hỏng DNS**: bộ lọc đã bọc `try/except`, nhưng TV1 nên trả về nhanh.

## 3. `BlockNotice` — lý do chặn gửi cho giao diện trẻ

```json
{
  "kind": "domain",
  "subject": "tiktok.com",
  "category": "Mạng xã hội",
  "reason": "Trang tiktok.com thuộc nhóm “Mạng xã hội”, chưa phù hợp với lứa tuổi của em.",
  "rule_owner": "Mẹ",
  "policy_id": "pol-demo-001",
  "policy_version": 3,
  "can_report": true,
  "ts": "2026-11-30T06:15:31+00:00"
}
```

`can_report = true` → tray hiện nút **"Báo chặn nhầm"** trong cửa sổ báo chặn, gửi yêu cầu kèm `subject`.
Chống làm phiền: cùng một trang chỉ báo 1 lần / 30 giây; truy vấn nền của trình duyệt tới máy chủ DoH không bật thông báo.

## 4. Sự kiện F3 bộ lọc phát ra

Đúng 7 trường `ts, device_id, child_id, type, subject, duration_sec, policy_id`.

| `type` | Khi nào | Tần suất tối đa |
| --- | --- | --- |
| `blocked_domain` | Truy vấn DNS bị chặn | 1 lần / tên miền / 60 giây |
| `domain_query` | Truy vấn được phép | 1 lần / tên miền / 5 phút |
| `blocked_app` | Ứng dụng bị kết thúc | mỗi lần chặn |

`subject` luôn là tên miền cấp hai (`tiktok.com`, `hcmus.edu.vn`) hoặc tên ứng dụng — không bao giờ là URL đầy đủ.

## 5. Chính sách hết hạn khi mất mạng

Bộ lọc không tự quyết fail-open/fail-closed: nó áp dụng đúng chính sách TV1 đưa vào. Đề xuất của TV2 cho cả nhóm: khi quá N = 7 ngày không đồng bộ, TV1 chuyển sang `default_policy()` (an toàn mặc định cho 6–11 tuổi) chứ **không** mở hết (fail-open) và **không** chặn hết (fail-closed) — danh sách miễn chặn luôn hoạt động trong mọi trường hợp.
