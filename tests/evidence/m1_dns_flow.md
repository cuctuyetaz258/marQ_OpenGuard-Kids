# M1 — Bản ghi luồng gói tin DNS

File `m1_dns_flow.pcap` mở bằng Wireshark (bộ lọc `dns`). Ghi ở tầng ứng dụng, upstream giả lập; xem ghi chú trung thực trong `tests/network/capture_m1_trace.py`.

## Kết quả từng truy vấn

| Tên miền | Loại | Trả lời của proxy |
| --- | --- | --- |
| www.tiktok.com | A | NOERROR; www.tiktok.com A 0.0.0.0 |
| www.tiktok.com | AAAA | NOERROR; www.tiktok.com AAAA :: |
| www.google.com | A | NOERROR; www.google.com CNAME forcesafesearch.google.com; forcesafesearch.google.com A 216.239.38.120 |
| hcmus.edu.vn | A | NOERROR; hcmus.edu.vn A 123.21.32.1 |

## Danh sách gói

| # | t (ms) | Từ | Tới | Gói DNS | Ghi chú |
| --- | --- | --- | --- | --- | --- |
| 1 | 0.0 | 127.0.0.1:50001 | 127.0.0.1:53 | query A www.tiktok.com | client -> proxy (truy vấn) |
| 2 | 1.1 | 127.0.0.1:53 | 127.0.0.1:50001 | response A www.tiktok.com | proxy -> client (trả lời) |
| 3 | 1.2 | 127.0.0.1:50001 | 127.0.0.1:53 | query AAAA www.tiktok.com | client -> proxy (truy vấn) |
| 4 | 1.7 | 127.0.0.1:53 | 127.0.0.1:50001 | response AAAA www.tiktok.com | proxy -> client (trả lời) |
| 5 | 1.8 | 127.0.0.1:50001 | 127.0.0.1:53 | query A www.google.com | client -> proxy (truy vấn) |
| 6 | 2.1 | 127.0.0.1:53 | 1.1.1.1:53 | query A forcesafesearch.google.com | proxy -> upstream (chuyển tiếp) |
| 7 | 2.1 | 1.1.1.1:53 | 127.0.0.1:53 | response A forcesafesearch.google.com | upstream -> proxy |
| 8 | 2.3 | 127.0.0.1:53 | 127.0.0.1:50001 | response A www.google.com | proxy -> client (trả lời) |
| 9 | 2.3 | 127.0.0.1:50001 | 127.0.0.1:53 | query A hcmus.edu.vn | client -> proxy (truy vấn) |
| 10 | 2.6 | 127.0.0.1:53 | 1.1.1.1:53 | query A hcmus.edu.vn | proxy -> upstream (chuyển tiếp) |
| 11 | 2.6 | 1.1.1.1:53 | 127.0.0.1:53 | response A hcmus.edu.vn | upstream -> proxy |
| 12 | 2.7 | 127.0.0.1:53 | 127.0.0.1:50001 | response A hcmus.edu.vn | proxy -> client (trả lời) |
