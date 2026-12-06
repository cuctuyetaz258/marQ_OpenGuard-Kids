# Độ trễ phân giải DNS (M4)

- Thời điểm: 2026-11-30T13:19:08
- Proxy: 127.0.0.1:53 · Upstream: 1.1.1.1 · Máy dev Windows 11, mạng gia đình Viettel; cùng upstream 1.1.1.1 cho cả hai đường
- Đơn vị: mili-giây (ms). Phân vị theo phương pháp nearest-rank.

| Đường đi | Số mẫu | Lỗi/timeout | p50 | p95 | Trung bình | Nhỏ nhất | Lớn nhất |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Không có agent (hỏi thẳng DNS thật) | 57 | 3 | 59.8 | 164.5 | 69.5 | 34.4 | 193.9 |
| Có agent — miền được phép (chuyển tiếp) | 60 | 0 | 62.2 | 264.2 | 171.3 | 35.3 | 2004.1 |
| Có agent — miền bị chặn (trả lời tại chỗ) | 60 | 0 | 1.4 | 2.0 | 1.5 | 0.6 | 2.4 |

Chênh lệch p50 do agent: **+2.4 ms**; p95: **+99.6 ms**.

Số liệu thô: `dns_latency_raw.csv`
