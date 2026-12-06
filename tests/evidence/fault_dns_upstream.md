# Chịu lỗi của DNS proxy khi upstream gặp sự cố (M5)

Thời điểm: 2026-12-01T08:26:07

## Kịch bản A — upstream thứ nhất ngừng hoạt động

Upstream cấu hình: `['192.0.2.1', '1.1.1.1']`

| Lần | Tên miền | Kết quả | Độ trễ (ms) |
| --- | --- | --- | --- |
| 1 | khanacademy.org | NOERROR | 2057.1 |
| 2 | vi.wikipedia.org | NOERROR | 51.9 |
| 3 | duolingo.com | NOERROR | 50.4 |
| 4 | code.org | NOERROR | 51.9 |
| 5 | example.com | NOERROR | 48.8 |
| 6 | khanacademy.org | NOERROR | 46.6 |
| 7 | vi.wikipedia.org | NOERROR | 51.0 |
| 8 | duolingo.com | NOERROR | 42.3 |
| 9 | code.org | NOERROR | 55.8 |
| 10 | example.com | NOERROR | 41.4 |
| chặn | tiktok.com | 0.0.0.0 | 0.9 |

Thứ tự upstream sau kịch bản: `['1.1.1.1', '192.0.2.1']` · Thống kê: `{'queries': 11, 'blocked': 1, 'safesearch': 0, 'forwarded': 10, 'errors': 0}`

## Kịch bản B — mất toàn bộ upstream (mô phỏng mất Internet)

Upstream cấu hình: `['192.0.2.1', '192.0.2.2']`

| Lần | Tên miền | Kết quả | Độ trễ (ms) |
| --- | --- | --- | --- |
| 1 | khanacademy.org | SERVFAIL | 4015.0 |
| 2 | vi.wikipedia.org | SERVFAIL | 4017.2 |
| 3 | duolingo.com | SERVFAIL | 4014.9 |
| 4 | code.org | SERVFAIL | 4017.5 |
| 5 | example.com | SERVFAIL | 4031.5 |
| 6 | khanacademy.org | SERVFAIL | 4001.2 |
| 7 | vi.wikipedia.org | SERVFAIL | 4014.9 |
| 8 | duolingo.com | SERVFAIL | 4017.9 |
| 9 | code.org | SERVFAIL | 4016.2 |
| 10 | example.com | SERVFAIL | 4015.2 |
| chặn | tiktok.com | 0.0.0.0 | 1.1 |

Thứ tự upstream sau kịch bản: `['192.0.2.1', '192.0.2.2']` · Thống kê: `{'queries': 11, 'blocked': 1, 'safesearch': 0, 'forwarded': 0, 'errors': 10}`
