# Phụ lục Kỹ thuật Hệ thống và Mạng (M1–M6) — OpenGuard Kids

> **Người tổng hợp:** Thành viên 2 (bộ lọc và thực nghiệm mạng).
> **Tình trạng số liệu:** M1, M2, M3, M4.1–M4.3 (phần bộ lọc) và M5.1 đã đo thật trên Windows 11. Các ô `[Chờ TV1]`, `[Chờ TV3]` cần Windows Service (TV1) và Server/Dashboard (TV3), sẽ điền khi ghép hệ thống.
> **Bằng chứng:** mọi tên tệp nhắc trong bài nằm ở thư mục `tests/evidence/`, trừ khi ghi đường dẫn khác.

---

## M1. Luồng gói tin khi truy cập trang bị chặn và trang được phép

### 1.1. Đường đi của một truy vấn DNS

```text
  Trình duyệt
       │  1. Người dùng gõ "www.tiktok.com"
       ▼
  DNS Client của Windows
       │  2. Gửi gói UDP tới DNS của card mạng = 127.0.0.1:53
       ▼
  OGK DNS Proxy (agent/filters/dns_proxy.py)
       │  3. Đọc gói DNS (dns_message.py)
       │  4. DomainFilter.decide() xét lần lượt 7 bậc, gặp bậc nào khớp thì dừng:
       │     (1) Miễn chặn  (2) Phụ huynh cho phép  (3) Phụ huynh chặn
       │     (4) Chống đi vòng (DoH, canary, VPN, proxy web)  (5) Nhóm nội dung
       │     (6) SafeSearch  (7) Mặc định cho phép
       │
       ├──► BỊ CHẶN (vd tiktok.com, ~1,4 ms, không ra Internet)
       │       Trả A = 0.0.0.0 (AAAA = ::), TTL 10 giây
       │       Ghi sự kiện "blocked_domain"; báo lý do cho Tray (khi ghép với TV1)
       │       → Trình duyệt kết nối tới 0.0.0.0 thất bại, không tải được trang
       │
       ├──► SAFESEARCH (vd www.google.com)
       │       Hỏi upstream IP của forcesafesearch.google.com
       │       Trả CNAME www.google.com → forcesafesearch.google.com + A 216.239.38.120
       │       (bản ghi HTTPS/SVCB trả rỗng để trình duyệt không né được)
       │
       └──► ĐƯỢC PHÉP (vd hcmus.edu.vn)
               Chuyển nguyên gói tới DNS gốc của nhà mạng, nhận IP thật (123.21.32.1)
               Trả lại cho Windows; ghi sự kiện "domain_query"
```

### 1.2. Bắt gói thật bằng Wireshark

**Cách làm:** bật bộ lọc (`python -m agent.filters`), bắt gói bằng `tshark` trên card *Adapter for loopback traffic capture* với bộ lọc `udp port 53`, rồi chạy:

```powershell
nslookup www.tiktok.com 127.0.0.1
nslookup www.google.com 127.0.0.1
nslookup hcmus.edu.vn 127.0.0.1
```

![Wireshark: truy vấn và trả lời DNS giữa nslookup và proxy 127.0.0.1:53](../tests/evidence/m1_wireshark.png)

| Lệnh | Câu hỏi gửi tới proxy | Proxy trả lời |
| --- | --- | --- |
| `nslookup www.tiktok.com` | A và AAAA `www.tiktok.com` | `0.0.0.0` và `::`, trả ngay tại máy, không có gói ra Internet |
| `nslookup www.google.com` | A và AAAA `www.google.com` | CNAME `forcesafesearch.google.com` + `216.239.38.120` |
| `nslookup hcmus.edu.vn` | A và AAAA `hcmus.edu.vn` | `123.21.32.1` (hỏi hộ DNS nhà mạng); AAAA rỗng vì miền không có IPv6 |

- Bằng chứng: `m1_wireshark_real.pcap` (18 gói, mở bằng Wireshark, lọc `dns`) và ảnh `m1_wireshark.png`.
- Mỗi lệnh `nslookup` còn hỏi thêm `PTR 1.0.0.127.in-addr.arpa` (tên của máy chủ DNS). Proxy trả NXDOMAIN nên `nslookup` in `Server: UnKnown`. Đây là cách `nslookup` hoạt động, không phải lỗi.
- Tệp `m1_dns_flow.pcap` là bản **mô phỏng** để minh họa, không dùng làm bằng chứng bắt gói.

---

## M2. So sánh bốn phương án lọc website

| Tiêu chí | Tệp `hosts` | **DNS proxy cục bộ (chọn)** | Proxy HTTP(S) cục bộ | Bộ lọc WFP |
| --- | --- | --- | --- | --- |
| Độ chính xác | Thấp: phải ghi từng tên miền, không chặn được miền con | Cao ở mức tên miền và mọi miền con; ép được SafeSearch. Không lọc theo đường dẫn URL | Rất cao: lọc được từng URL và nội dung | Cao ở mức IP/cổng/tiến trình; khó biết IP thuộc trang nào (CDN dùng chung IP) |
| Chặn được HTTPS? | Có (chặn ở bước hỏi tên) | Có, không cần giải mã HTTPS | Phải cài chứng chỉ gốc để giải mã (MITM): rủi ro bảo mật, nhiều app không chạy | Có ở mức IP/SNI, xử lý phức tạp |
| Công sức làm | Rất ít | Vừa: ~670 dòng Python, chỉ dùng thư viện chuẩn | Nhiều: quản lý chứng chỉ, TLS 1.3, HTTP/2 | Rất nhiều: lập trình C/C++ với API mạng nhân Windows, lỗi có thể làm treo máy |
| Dễ bị vượt? | Dễ (DoH, miền con mới) | Trung bình: đã chặn DoH, DoT, đổi DNS; **không** chặn được VPN và truy cập thẳng bằng IP | Dễ: app bỏ qua cài đặt proxy hệ thống | Khó nhất |
| Ảnh hưởng tốc độ | Gần như không | Nhỏ: p50 +2,4 ms; RAM ~27 MB; CPU lúc rảnh 0,18% | Lớn (giải mã và mã hóa lại toàn bộ HTTPS) | Thấp nếu viết tốt |

**Lý do chọn DNS proxy cục bộ:**

1. **Tôn trọng quyền riêng tư (NT2):** không giải mã HTTPS, không đọc URL đầy đủ hay nội dung trang.
2. **Đủ yêu cầu F2:** chặn miền và miền con, ép SafeSearch/YouTube Restricted, chặn DoH, trả lý do chặn.
3. **Nhẹ, dễ kiểm thử, dễ đóng gói** vào Windows Service của TV1; không cần ký driver như WFP.

---

## M3. Các cách vượt rào và giới hạn của hệ thống

### 3.1. Tóm tắt

Nhóm phân tích 9 kỹ thuật (đề yêu cầu tối thiểu 7). Kết quả thử thật trên Windows 11: **chặn được 5** (trong đó VPN chặn được sau khi bổ sung biện pháp, xem mục 4), **bị vượt 1** (gõ thẳng IP), **chưa thử 3** (cần Windows Service của TV1 hoặc tài khoản Standard User, máy thử chưa có).

| # | Kỹ thuật | Kết quả thử thật | Biện pháp / lý do chấp nhận |
| :---: | --- | --- | --- |
| 1 | Đổi DNS sang `8.8.8.8`, `1.1.1.1` | **Chặn được** (trừ khi hỏi thẳng DNS gốc của nhà mạng) | Tường lửa chặn cổng 53/853 ra ngoài; không cho trẻ quyền Admin |
| 2 | DNS-over-HTTPS (DoH) | **Chặn được** | Chặn tên miền DoH + canary Firefox + khóa cài đặt trình duyệt |
| 3 | DNS-over-TLS (DoT) | **Chặn được** | Tường lửa chặn cổng 853 |
| 4 | VPN (Cloudflare WARP) | **Chặn được** sau khi bổ sung biện pháp (lần thử đầu bị vượt hoàn toàn). Còn giới hạn: Windows tự bật lại dịch vụ VPN nên phải đóng lặp lại | Chặn trang tải VPN; chặn app VPN theo tên, tên gốc và chữ ký số (đã thử với WARP thật); cần Windows Service (TV1) để triệt để |
| 5 | Gõ thẳng địa chỉ IP | **Bị vượt ở tầng mạng** (trình duyệt chỉ báo lỗi chứng chỉ) | Chấp nhận: lọc DNS không thấy kết nối IP |
| 6 | Đổi tên tệp `.exe` | **Chặn được** | Nhận diện bằng SHA-256 |
| 7 | Tắt tiến trình bằng Task Manager | Chưa thử (chờ Service TV1) | Service chạy quyền LocalSystem + tự khởi động lại |
| 8 | Safe Mode / khởi động từ USB | Chưa thử (chờ Service TV1) | Chấp nhận; khuyên đặt mật khẩu BIOS |
| 9 | Dùng tài khoản Windows khác | Chưa thử (máy chỉ có 1 tài khoản Admin) | Service chạy toàn máy; phụ huynh giữ mật khẩu Admin |

### 3.2. Chi tiết từng phép thử

Mỗi mục trình bày theo cùng một khuôn: *cách thử → bảng kết quả → kết luận → bằng chứng*. Các lệnh cụ thể đã chạy được lưu đầy đủ trong tệp bằng chứng (thư mục `tests/evidence/`).

**(1) Đổi DNS sang DNS công cộng**

*Cách thử:* bật bộ lọc kèm tường lửa (`dns_enable.ps1 -BlockOutbound53`), rồi hỏi thẳng các DNS công cộng.

| # | Tình huống mô phỏng | Kết quả | Ý nghĩa |
| :---: | --- | --- | --- |
| 1 | Trẻ đổi DNS sang DNS công cộng (`8.8.8.8`, `1.1.1.1`, `9.9.9.9`) | Không phân giải được tên nào | Tường lửa chặn cổng 53 ra ngoài: đổi DNS vô tác dụng |
| 2 | Dùng công cụ hỏi DNS công cộng qua TCP thay vì UDP | Vẫn thất bại | Tường lửa chặn cả TCP: không lách được bằng cách đổi giao thức |
| 3 | Hỏi thẳng DNS gốc của nhà mạng (`116.97.90.124`) | **Trả IP thật** của trang bị chặn | **Lọt**, vì bộ lọc cần dùng DNS này nên tường lửa phải cho phép |

*Kết luận:* chặn được đổi DNS sang DNS công cộng (tường lửa đủ 4/4 luật IPv4/IPv6 × UDP/TCP). Còn lọt nếu hỏi thẳng DNS gốc nhà mạng; chưa thử đổi DNS bằng tài khoản Standard User.

*Bằng chứng:* `m3_dns_01_upstream_list.txt`, `m3_dns_02_firewall_rules.txt`, `m3_fix_02_state.txt`, `m3_dns_04_queries_result_after_fix.txt`.

**(2) DNS-over-HTTPS (DoH)**

*Cách thử:* chặn ở 3 lớp, thử từng lớp trên Chrome.

| # | Tình huống mô phỏng | Kết quả | Ý nghĩa |
| :---: | --- | --- | --- |
| 1 | Trình duyệt tự tìm máy chủ DNS bí mật (`dns.google`, `cloudflare-dns.com`…) | Bộ lọc trả `0.0.0.0`; Firefox nhận tín hiệu tự tắt DoH | Trình duyệt không tìm được máy chủ DoH |
| 2 | Trẻ bật "Sử dụng DNS bảo mật → Cloudflare" trong Chrome (chưa khóa cài đặt) | Vẫn không vào được discord.com | Bước 1 cùng tường lửa đã đủ chặn |
| 3 | Trẻ tìm cách bật DNS bảo mật khi cài đặt đã bị khóa | Nút bị khóa xám, không bấm được (hình 2a) | Trẻ không tự bật DoH được |

*Kết luận:* chặn được. Giới hạn: nếu không khóa trình duyệt mà trẻ nhập máy chủ DoH bằng IP hoặc tên miền lạ chưa có trong danh sách thì riêng lớp DNS không chặn được.

*Bằng chứng:* `m3_doh_01_before_policy.png/.txt`, `m3_doh_02_policy_locked.png`, `m3_doh_02_policy_registry.txt`, `m3_doh_03_canary_and_endpoints.txt`.

![Hình 2a. Chrome: mục "Sử dụng DNS bảo mật" bị khóa bởi chính sách DnsOverHttpsMode = off](../tests/evidence/m3_doh_02_policy_locked.png)

**(3) DNS-over-TLS (DoT)**

*DoT là gì:* một cách hỏi DNS được **mã hóa**, gửi thẳng tới máy chủ DNS bên ngoài qua **cổng TCP 853** mà không đi qua bộ lọc (vd tính năng "DNS riêng tư" của Android, một số ứng dụng). Bộ lọc không đọc được câu hỏi đã mã hóa, nên chỉ có thể chặn bằng **tường lửa**: cấm mọi kết nối đi ra cổng 853.

*Cách thử:* kiểm tra tường lửa có luật chặn cổng 853 chưa, rồi giả làm một ứng dụng dùng DoT, kết nối tới `1.1.1.1` cổng 853.

| # | Tình huống mô phỏng | Kết quả | Ý nghĩa |
| :---: | --- | --- | --- |
| 1 | **Trước khi sửa lỗi 2** (mục 3.3): đọc danh sách luật tường lửa | Script chỉ tạo được 1/4 luật (UDP); **không có luật chặn TCP cổng 853** | DoT **chưa bị chặn** (suy ra từ danh sách luật, chưa thử kết nối thật) |
| 2 | **Sau khi sửa:** giả làm ứng dụng dùng DoT bằng lệnh `Test-NetConnection 1.1.1.1 -Port 853` | Không kết nối được | Tường lửa đủ 4/4 luật, **DoT bị chặn** |

*Kết luận:* chặn được DoT sau khi sửa lỗi 2 của script cài đặt; đây là lỗi chỉ phát hiện được nhờ thử nghiệm thật.

*Bằng chứng:* `m3_dns_02_firewall_rules.txt` (trước khi sửa), `m3_fix_02_state.txt`, `m3_dns_04_queries_result_after_fix.txt` (sau khi sửa).

**(4) VPN, thử với Cloudflare WARP thật** — cải tiến qua 3 giai đoạn

**Giai đoạn 1 — Thử lần đầu, chưa có biện pháp chống VPN (16/12)**

Kết quả: **vượt hoàn toàn**. WARP đổi DNS sang `127.0.2.2` của nó và đưa 99,88% lưu lượng vào đường hầm mã hóa UDP tới `162.159.198.2:443`; trình duyệt mở được `tiktok.com`, `discord.com` dù bộ lọc vẫn chạy (hình 4a). Khi ngắt WARP, DNS trở về DNS nhà mạng nên bộ lọc bị bỏ qua mà không ai biết (lỗi 4). Bằng chứng: `m3_vpn_01` đến `m3_vpn_05`.

![Hình 4a (Giai đoạn 1). WARP đã kết nối, Chrome vẫn mở được discord.com dù bộ lọc đang chạy](../tests/evidence/m3_vpn_04_browser_bypass.png)

**Giai đoạn 2 — Chặn trang tải VPN và chặn app VPN theo tên (17/12)**

Biện pháp (luật hệ thống, bật cùng cờ chống đi vòng, phụ huynh vẫn mở được bằng danh sách cho phép):

- Chặn 29 tên miền tải VPN và proxy web (`data/bypass_domains.txt`), không chặn tên miền dùng chung như `cloudflare.com`, `proton.me`.
- Chặn 13 tiến trình VPN theo **tên tiến trình**, gồm cả dịch vụ nền `warp-svc.exe` (`data/vpn_apps.csv`).

| Tình huống mô phỏng | Kết quả | Hình |
| --- | --- | :---: |
| Mở 5 trang VPN/proxy | Cả 5 bị chặn, báo "Công cụ vượt rào"; `cloudflare.com`, `proton.me` không bị chặn nhầm | 4b |
| Chạy app VPN (mô phỏng: bản sao `charmap.exe` đặt tên `protonvpn.exe`) | Bị đóng sau 3,2 giây; cùng lúc giao diện WARP và `warp-svc.exe` thật cũng bị đóng | 4c |
| Đổi tên bản mô phỏng thành `abc.exe` | **Không bị chặn**, vì luật chỉ so tên tiến trình | 4d |
| Bật bộ lọc trước, rồi kết nối WARP | WARP kẹt ở "Connecting", báo `CF_DNS_LOOKUP_FAILURE`, không vào được discord.com\* | — |
| WARP đang chạy, bật bộ kiểm soát quyền Administrator | Đóng được giao diện WARP **và** `warp-svc.exe`, đường hầm bị ngắt | 4e |
| Tắt bộ kiểm soát | Trong 10 giây Windows tự bật lại dịch vụ WARP và WARP kết nối lại | 4e |

\* Lỗi này cũng gặp ngày 16/12 khi chưa có danh sách chặn VPN, nên chưa xác định được WARP bị chặn là nhờ danh sách mới hay nhờ bộ lọc DNS và tường lửa vốn có.

![Hình 4b (Giai đoạn 2). Bộ lọc chặn 5 trang VPN/proxy với lý do "Công cụ vượt rào"; proton.me và cloudflare.com chỉ được ghi nhận, không bị chặn](../tests/evidence/m3_vpn_06_bypass_domain_blocked.png)

![Hình 4c (Giai đoạn 2). Bộ kiểm soát (chính sách mặc định) đóng giao diện WARP, dịch vụ nền warp-svc.exe và protonvpn.exe mô phỏng](../tests/evidence/m3_vpn_07_vpn_app_blocked.png)

![Hình 4d (Giai đoạn 2). Bản mô phỏng đổi tên thành abc.exe vẫn mở sau 4 giây: chặn theo tên tiến trình bị né được](../tests/evidence/m3_vpn_07b_renamed_vpn_not_blocked.png){width=35%}

![Hình 4e (Giai đoạn 2). Bộ kiểm soát quyền Administrator đóng warp-svc.exe lặp lại (27:44, 27:49, 27:54) vì Windows tự khởi động lại dịch vụ](../tests/evidence/m3_vpn_08b_admin_app_control.png)

*Phát hiện dẫn tới giai đoạn 3:* chỉ cần đổi tên tệp là app VPN lọt qua (hình 4d).

**Giai đoạn 3 — Nhận ra app VPN bị đổi tên (18/12)**

Biện pháp: so thêm hai thông tin nằm *bên trong* tệp .exe, đổi tên tệp không làm thay đổi:

- *Tên gốc* (`OriginalFilename`) do nhà phát hành ghi trong tệp (`agent/filters/pe_info.py`, chỉ dùng thư viện chuẩn; đối chiếu với thư viện `pefile` trên 28 tệp .exe thật cho kết quả trùng khớp).
- *Chữ ký số Authenticode* của nhà phát hành (`agent/filters/authenticode.py`, gọi API Windows `WinVerifyTrust`, không lên mạng kiểm tra thu hồi chứng thư). Chỉ chặn khi chữ ký **hợp lệ** và đúng nhà phát hành + tên sản phẩm trong `data/vpn_signers.csv`; dùng cho các tệp không ghi tên gốc. Hiện chỉ có Cloudflare WARP vì là hãng duy nhất đã kiểm chứng chữ ký trên máy thử.

| Tình huống mô phỏng | Kết quả | Hình |
| --- | --- | :---: |
| Bản sao giao diện **WARP thật**, đổi tên thành `hoc_toan.exe` | **Bị đóng sau 0,3 giây**, nhận ra qua tên gốc `Cloudflare WARP.exe`; thông báo ghi rõ "đã được đổi tên" | 4f |
| Các tệp WARP không ghi tên gốc (`warp-svc`, `warp-cli`, `warp-diag`, `warp-updater`) | Chữ ký "Cloudflare, Inc." hợp lệ; đối chiếu trên tệp thật cho thấy nếu bị đổi tên sẽ khớp bằng **chữ ký số** (mô phỏng, chưa chạy bản đổi tên vì đây là dịch vụ/công cụ dòng lệnh) | — |
| Kiểm tra **chặn nhầm**: một phần mềm bình thường cũng có chữ ký số hợp lệ nhưng không phải VPN (bản sao `python.exe`, do Python Software Foundation ký), đổi tên thành `may_tinh_bo_tui.exe` | **Không bị chặn**, chạy đủ 8 giây rồi tự thoát bình thường | — |

Kiểm thử tự động sau giai đoạn 3: 45 test đạt trên Windows. Bằng chứng: `m3_vpn_09_original_name.txt`, `m3_vpn_10_signature.txt`.

![Hình 4f (Giai đoạn 3). Bản sao giao diện WARP thật đổi tên hoc_toan.exe bị đóng, nhận ra qua tên gốc ghi trong tệp](../tests/evidence/m3_vpn_09b_warp_copy_renamed.png)

**Kết luận và phần còn thiếu**

- Sau 3 giai đoạn, VPN bị chặn **khi bộ lọc và bộ kiểm soát chạy liên tục**, kể cả khi app VPN bị đổi tên. Nhưng dịch vụ VPN được Windows tự khởi động lại, nên bộ kiểm soát phải đóng nó lặp lại (khoảng 5 giây một lần, hình 4e), và trong lúc đó máy mất Internet.
- Còn thiếu: Windows Service quyền LocalSystem của TV1, để chạy bộ kiểm soát liên tục, vô hiệu hóa dịch vụ VPN thay vì đóng lặp lại, và kiểm tra DNS định kỳ (lỗi 4). App VPN không có trong danh sách (theo tên, tên gốc hoặc chữ ký) vẫn lọt; chữ ký số mới kiểm chứng cho Cloudflare.

**(5) Gõ thẳng địa chỉ IP**

*Cách thử* (17/12): bật bộ lọc cho cả máy (discord.com bị trả `0.0.0.0`), rồi kết nối thẳng tới IP thật của discord.com `162.159.137.232`.

| # | Tình huống mô phỏng | Kết quả | Ý nghĩa |
| :---: | --- | --- | --- |
| 1 | Kiểm tra đường mạng tới IP (chỉ mở kết nối tới cổng 443, chưa tải trang) | Kết nối được | Bộ lọc **không chặn** đường đi bằng IP |
| 2 | Trẻ gõ `https://162.159.137.232` vào trình duyệt | Lỗi chứng chỉ, không xem được trang (hình 5a) | Bị chặn bởi cơ chế an toàn HTTPS của trình duyệt, **không phải bởi bộ lọc** |
| 3 | App có sẵn IP trong chương trình (mô phỏng bằng lệnh `curl`: kết nối tới IP, tự báo tên discord.com) | Tải được trang (HTTP 200) | App kiểu này **vượt được** bộ lọc |
| 4 | Kiểm tra bộ lọc có ghi nhận gì không (xem log) | Không có dòng discord.com nào mới | Bộ lọc không hề thấy các kết nối bằng IP |

*Kết luận:* lọc DNS không thấy kết nối bằng IP. Trẻ gõ IP vào trình duyệt thường gặp lỗi (trang lớn chạy qua CDN và HTTPS), nhưng app có sẵn IP thì vượt được. Chấp nhận rủi ro; hướng nâng cấp là lọc ở tầng mạng (WFP).

*Bằng chứng:* `m3_ip_01_resolve.txt` (gồm các lệnh đã chạy), `m3_ip_01_result.png`, `m3_ip_02_terminal.png`.

![Hình 5a. Gõ thẳng IP của discord.com: Edge báo lỗi chứng chỉ, không phải bị bộ lọc chặn](../tests/evidence/m3_ip_01_result.png)

**(6) Đổi tên tệp `.exe`**

*Cách thử:* chặn một ứng dụng, chép tệp ra chỗ khác, đổi tên rồi chạy.

| # | Tình huống mô phỏng | Kết quả | Ý nghĩa |
| :---: | --- | --- | --- |
| 1 | Phụ huynh chặn `charmap.exe` (luật có mã băm SHA-256); trẻ chép thành `game.exe` rồi chạy | Cả bản gốc và bản đổi tên **bị đóng sau 3 giây**, thông báo "đã được đổi tên" (hình 6a) | Nhận ra qua mã băm |
| 2 | Phụ huynh chỉ ghi tên `charmap.exe` (không có mã băm); trẻ đổi tên thành `abc.exe` | **Bị đóng sau 0,6 giây** (hình 6b) | Nhận ra qua tên gốc ghi trong tệp |
| 3 | Trẻ đổi tên app VPN WARP thành `hoc_toan.exe` | Bị đóng | Nhận ra qua mã băm (16/12) và tên gốc (18/12, mục 4) |

*Kết luận:* chặn được. Ngoài mã băm, bộ kiểm soát còn so tên gốc và chữ ký số trong tệp (mục 4), nên bản cập nhật mới (mã băm khác) bị đổi tên vẫn bị nhận ra. Giới hạn: người rành máy tính có thể sửa tên gốc bằng công cụ chuyên dụng; chữ ký số không giả được nhưng chỉ áp dụng cho nhà phát hành có trong danh sách. Chấp nhận vì vượt khả năng đa số trẻ 6–11 tuổi.

*Bằng chứng:* `pytest_result.txt/.png` (45/45 test đạt trên Windows), `f2_app_blocked_real.txt`, `m3_vpn_09_original_name.txt`, `m3_vpn_05_app_blocked.txt` (ảnh `m3_vpn_05_app_blocked_from_log.png` được **dựng lại từ log**, không phải ảnh chụp màn hình).

![Hình 6a. Luật có SHA-256: bộ kiểm soát đóng charmap.exe và bản đổi tên game.exe](../tests/evidence/f2_app_blocked_real.png)

![Hình 6b. Luật chỉ có tên: bản đổi tên abc.exe vẫn bị đóng nhờ tên gốc ghi trong tệp](../tests/evidence/m3_vpn_09a_renamed_by_original_name.png)

**(7)–(9) Tắt tiến trình, Safe Mode/USB, tài khoản khác**

*Chưa thử được:* cả ba cần Windows Service của TV1 (`agent/service.py` chưa ghép), và máy thử chỉ có một tài khoản Administrator.

| Kỹ thuật | Thiết kế đối phó |
| --- | --- |
| (7) Tắt tiến trình bằng Task Manager | Service chạy quyền LocalSystem, Windows tự khởi động lại khi bị tắt; heartbeat 60 giây để server báo phụ huynh khi máy im lặng |
| (8) Safe Mode / khởi động từ USB | Phần mềm không ngăn được ở tầng BIOS; khuyên đặt mật khẩu BIOS, tắt khởi động USB |
| (9) Dùng tài khoản Windows khác | Service chạy cho toàn máy; phụ huynh giữ mật khẩu Admin, tạo tài khoản Standard User cho trẻ |

Không dùng kỹ thuật ẩn tiến trình hay rootkit (thuộc danh mục cấm).

### 3.3. Lỗi phát hiện khi thử thật và cách sửa

Thử nghiệm trên Windows 11 phát hiện 6 lỗi trong script cài đặt và proxy (lỗi 1–6); rà soát lại mã nguồn phát hiện thêm lỗi 7. Đã sửa 6, còn 1 lỗi cần Windows Service của TV1. Mô tả lỗi 1–6 trong `m3_script_bugs.txt`.

| # | Lỗi | Hậu quả | Cách sửa | Sau khi sửa |
| :---: | --- | --- | --- | --- |
| 1 | Script đặt DNS IPv6 `::1` nhưng proxy chỉ nghe `127.0.0.1` | `nslookup` không có tham số báo lỗi không phản hồi | Proxy nghe thêm `[::1]:53` | `nslookup tiktok.com` trả `0.0.0.0` |
| 2 | Luật tường lửa IPv6 dùng `::/0` không hợp lệ | Script dừng sau 1/4 luật; TCP/53 và DoT TCP/853 không bị chặn | Dùng dải IPv6 hợp lệ; tạo từng luật riêng | Đủ 4/4 luật; TCP/53 và 853 bị chặn |
| 3 | PowerShell ghi `upstream_dns.txt` kèm ký tự BOM | DNS gốc đầu tiên bị đọc sai, phải chuyển sang cái thứ hai | Ghi không BOM; đọc bỏ qua BOM | 3 byte đầu tệp là `116` |
| 4 | Ngắt VPN làm DNS Wi-Fi về DNS nhà mạng | Bộ lọc bị bỏ qua mà không cảnh báo | **Chưa sửa:** cần Service (TV1) kiểm tra DNS định kỳ | — |
| 5 | Chạy lại `dns_enable.ps1` ghi đè danh sách DNS gốc | Upstream thành `1.1.1.1, 8.8.8.8`, lệch với tường lửa | Lấy DNS gốc từ tệp sao lưu `dns_backup.json` | Giữ đúng `116.97.90.124, .127` |
| 6 | `dns_disable.ps1` để sót DNS IPv6 `::1` | Máy không về đúng trạng thái ban đầu | Đặt lại DNS về tự động trước, rồi so với bản sao lưu | Khớp hoàn toàn trạng thái ban đầu |
| 7 | `app_control.py` báo "đã được đóng lại" cả khi không đóng được tiến trình (thiếu quyền, vd dịch vụ chạy LocalSystem) | Phụ huynh nhận thông báo và sự kiện `blocked_app` **sai sự thật** | Chỉ báo khi đóng thành công; trường hợp thất bại được ghi riêng vào danh sách `failed` và in cảnh báo | 2 test mới trong `tests/unit/test_filter_apps.py` đạt |

Bằng chứng trước/sau khi sửa: `m3_fix_01_enable_output.txt` đến `m3_fix_06_restored_state.txt`, so với trạng thái gốc `m3_00_initial_dns.txt`.


### 3.4. Giới hạn đã biết

Các giới hạn dưới đây nhóm tự phát hiện khi rà soát. Chúng chưa được khắc phục trong phạm vi đồ án, nên được nêu rõ để người đọc đánh giá đúng kết quả.

**(a) Kết quả 100% ở M4.1 chỉ đo trên các miền đã có trong danh sách.** Toàn bộ 50 miền cần chặn và 20 miền giáo dục trong `tests/fixtures/domains.csv` (trừ nhóm DoH, SafeSearch, miễn chặn) đều có sẵn trong `categories.csv`. Vì vậy con số này chỉ chứng minh bộ lọc **tra đúng danh sách và chặn đúng mọi miền con**, không chứng minh bộ lọc nhận ra trang mới. Miền chưa có trong danh sách được xếp "Chưa phân loại" và **mặc định cho phép**: một trang game mới sẽ lọt cho tới khi được thêm vào danh sách hoặc phụ huynh chặn tay. Đây là giới hạn chung của lọc theo danh sách; hướng cải thiện là cập nhật danh sách từ server và cho phụ huynh chọn chặn nhóm "Chưa phân loại".

**(b) Mang máy sang mạng khác có thể làm mất DNS toàn máy.** `dns_enable.ps1` ghi DNS gốc của mạng tại thời điểm bật (ở nhà `116.97.90.124`, ở trường `10.120.0.1`) và tường lửa chỉ cho cổng 53 đi tới đúng địa chỉ đó. Khi laptop chuyển sang Wi-Fi khác, DNS cũ không còn liên lạc được và DNS dự phòng `1.1.1.1` lại bị chính tường lửa chặn, nên mọi trang web đều không phân giải được. Cần Windows Service (TV1) theo dõi sự kiện đổi mạng để cập nhật DNS gốc và luật tường lửa.

**(c) Kiểm soát ứng dụng có độ trễ và có thể bị né bằng bản cập nhật.**

- Bộ kiểm soát quét danh sách tiến trình mỗi 1 giây và xử lý lần lượt từng tiến trình, nên ứng dụng bị chặn vẫn chạy được một lúc trước khi bị đóng: đo được 3,2 giây, và khoảng 5 giây khi cùng lúc phải đóng thêm WARP (`m3_vpn_07_vpn_app_blocked.txt`).
- SHA-256 nhận diện **một phiên bản cụ thể** của tệp. Đã bổ sung nhận diện theo tên gốc và chữ ký số trong tệp (M3 mục 4) để bắt cả phiên bản mới bị đổi tên; nhưng tên gốc sửa được bằng công cụ chuyên dụng, còn chữ ký số chỉ áp dụng cho các nhà phát hành đã kiểm chứng (hiện chỉ Cloudflare). Đọc chữ ký mất trung bình 39,8 ms/tệp (đo trên 8 tệp; lần đọc đầu khi ổ đĩa chưa có bộ nhớ đệm chậm hơn nhiều), nên chỉ thực hiện khi các bước rẻ hơn không khớp và kết quả được lưu lại. Hướng cải thiện tiếp: nhận sự kiện tạo tiến trình từ hệ điều hành thay vì quét định kỳ.

---

## M4. Độ chính xác và hiệu năng

### 4.1. Độ chính xác của bộ lọc

- **Cách đo:** `python tests/network/eval_filter.py --live` gửi truy vấn thật tới `127.0.0.1:53` với bộ `tests/fixtures/domains.csv`: 50 miền cần chặn, 20 miền giáo dục, 5 SafeSearch, 5 miễn chặn.
- **Kết quả** (`filter_eval_live.csv`, `filter_eval_live.md`):

| Chỉ tiêu | Kết quả | Yêu cầu | Đạt |
| --- | :---: | :---: | :---: |
| Chặn đúng miền cần chặn | 50/50 (100%)* | ≥ 95% | ✔ |
| Chặn nhầm miền giáo dục | 0/20 | 0 | ✔ |
| SafeSearch trả đúng CNAME | 5/5 | — | ✔ |
| Miễn chặn (`tongdai111.vn`, `chinhphu.vn`, …) được phép | 5/5 | — | ✔ |
| Số mục trong `agent/filters/data/categories.csv` | 224 | ≥ 200 | ✔ |

\* Chỉ đo trên các miền đã có trong danh sách; xem giới hạn (a) ở mục 3.4.

Bảng phân loại 224 mục gồm: Giáo dục 76, Giải trí 40, Mạng xã hội 38, Trò chơi 37, Không phù hợp (mô phỏng) 20, Chưa phân loại 13.

### 4.2. Độ trễ phân giải DNS

- **Cách đo:** `tests/network/measure_dns_latency.py` trên Windows 11, mạng gia đình Viettel, cùng upstream `1.1.1.1` cho cả hai đường. 30 tên miền × 2 vòng = 60 mẫu mỗi đường, hỏi xen kẽ để giảm ảnh hưởng của bộ nhớ đệm. Phân vị tính theo nearest-rank. Số liệu thô: `dns_latency_raw.csv`.

| Đường đi | Mẫu hợp lệ | Lỗi | p50 (ms) | p95 (ms) | TB (ms) | Max (ms) |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| Không có bộ lọc | 57 | 3 | 59,8 | 164,5 | 69,5 | 193,9 |
| Có bộ lọc, miền được phép | 60 | 0 | 62,2 | 264,2 | 171,3 | 2004,1 |
| Có bộ lọc, miền bị chặn | 60 | 0 | 1,4 | 2,0 | 1,5 | 2,4 |

- **Nhận xét:**
  - Thông thường (p50), bộ lọc chỉ làm chậm thêm **2,4 ms**, người dùng không nhận ra.
  - Ở p95 chậm thêm **99,6 ms**, và trung bình bị kéo lên bởi một mẫu 2004 ms. Mẫu này là một gói UDP bị mất trên đường ra Internet: proxy chờ hết 2 giây rồi hỏi lại. Đây là điểm có thể cải thiện bằng cách giảm thời gian chờ hoặc hỏi song song hai upstream.
  - Miền bị chặn được trả lời ngay tại máy trong khoảng 1,4 ms.

### 4.3. CPU và RAM

- **Cách đo phần bộ lọc:** `tests/network/measure_filter_resources.py`, 30 mẫu (1 mẫu/giây) bằng `psutil`, CPU 8 luồng, Python 3.14. Lúc cao điểm, 8 luồng gửi liên tục đạt 194 truy vấn/giây. Số liệu thô: `filter_resources_raw.csv`.

| Thành phần, giai đoạn | Mẫu | CPU TB (%) | CPU max (%) | RAM TB (MB) | RAM max (MB) |
| --- | :---: | :---: | :---: | :---: | :---: |
| Bộ lọc, lúc rảnh | 30 | 0,18 | 0,78 | 26,7 | 27,2 |
| Bộ lọc, cao điểm 194 truy vấn/s | 30 | 5,07 | 8,40 | 27,1 | 27,5 |
| Toàn bộ agent, lúc rảnh | 30 | `[Chờ TV1]` | `[Chờ TV1]` | `[Chờ TV1]` | `[Chờ TV1]` |
| Toàn bộ agent, cao điểm | 30 | `[Chờ TV1]` | `[Chờ TV1]` | `[Chờ TV1]` | `[Chờ TV1]` |

### 4.4. Độ trễ áp dụng chính sách từ Dashboard

| Thao tác | Yêu cầu | Mẫu | p50 (s) | p95 (s) | Đạt |
| --- | :---: | :---: | :---: | :---: | :---: |
| Đổi luật thường (chặn/mở miền) | ≤ 60 s | 30 | `[Chờ TV3+TV1]` | `[Chờ TV3+TV1]` | — |
| Lệnh khẩn (khóa / mở / +15 phút) | ≤ 5 s | 30 | `[Chờ TV3+TV1]` | `[Chờ TV3+TV1]` | — |

---

## M5. Khả năng chịu lỗi

### 5.1. Sự cố DNS của bộ lọc (đã đo, `fault_dns_upstream.md`)

| Kịch bản | Mong đợi | Thực tế | Phục hồi |
| --- | --- | --- | --- |
| DNS gốc thứ nhất chết (`192.0.2.1` chết, `1.1.1.1` sống) | Tự chuyển sang DNS dự phòng | Lần 1 mất 2057 ms (chờ hết 2 s rồi chuyển). Lần 2–10: 41–56 ms, không lỗi. Proxy tự đưa `1.1.1.1` lên đầu danh sách | ~2 giây |
| Mất toàn bộ Internet | Proxy không treo; vẫn chặn được | Miền được phép trả `SERVFAIL` sau ~4 s (2 DNS × 2 s); miền bị chặn vẫn trả `0.0.0.0` trong 1,1 ms | Tự hồi phục khi có mạng |
| **Tiến trình bộ lọc bị dừng** (quan sát khi thử nghiệm, chưa đo có kịch bản) | — | Card mạng vẫn trỏ DNS về `127.0.0.1` nhưng không còn ai trả lời, nên **cả máy mất truy cập web** ("no such host"). Trẻ không vào được trang nào, kể cả trang bị chặn | Phải chạy lại bộ lọc hoặc chạy `dns_disable.ps1` |

**Nhận xét:** khi bộ lọc chết, hệ thống đang ở trạng thái **"đóng khi lỗi" (fail-closed)**: an toàn cho trẻ nhưng làm mất mạng cả máy. Khi ghép, Windows Service (TV1) cần tự khởi động lại bộ lọc để thời gian mất mạng ngắn nhất.

### 5.2. Kịch bản toàn hệ thống (cần TV1 và TV3)

| Kịch bản | Mong đợi | Thực tế | Phục hồi |
| --- | --- | --- | --- |
| Mất mạng khi đang đồng bộ sự kiện | Agent vẫn đếm giờ, áp luật từ bộ nhớ cục bộ; có mạng thì gửi lại kèm `idempotency_key`, không bị đếm trùng | `[Chờ TV1+TV3]` | `[Chờ TV1+TV3]` |
| Server ngừng hoạt động | Agent không sập, vẫn lọc bình thường; sự kiện xếp hàng chờ | `[Chờ TV1+TV3]` | `[Chờ TV1+TV3]` |
| Service agent bị tắt | Windows tự khởi động lại service và proxy `127.0.0.1:53` | `[Chờ TV1]` | `[Chờ TV1]` |

---

## M6. Đồng bộ thời gian và chống chỉnh đồng hồ

1. **Đếm thời gian bằng đồng hồ đơn điệu (`time.monotonic()`):** đồng hồ này chỉ tăng, không bị ảnh hưởng khi chỉnh giờ Windows. Bộ đếm thời gian sử dụng (TV1) và bộ chống gửi thông báo dồn dập `Throttle` của bộ lọc (`agent/filters/notices.py`) đều dùng đồng hồ này.
2. **So giờ với server mỗi heartbeat (60 giây):** server trả `server_utc`. Nếu giờ máy lệch quá 120 giây, agent ghi cảnh báo và dùng giờ server để kiểm tra khung giờ được phép.
3. **Kiểm chứng (lùi đồng hồ 3 giờ; sai số ≤ ±30 giây/giờ so với đồng hồ bấm tay):** `[Chờ TV1]`.
