# Phụ lục Kỹ thuật Hệ thống và Mạng (M1–M6) — OpenGuard Kids

> **Phụ trách tổng hợp:** Thành viên 2 (Bộ lọc và Thực nghiệm mạng).  
> **Ghi chú tích hợp:** Các mục thuộc phần bộ lọc (M1, M2, M3, đo độ trễ DNS và CPU/RAM bộ lọc ở M4, chịu lỗi DNS ở M5) đã có số liệu thực nghiệm thật trong `tests/evidence/`. Các ô đánh dấu `[Chờ TV1]` / `[Chờ TV3]` sẽ được điền số liệu khi ghép Windows Service và Server ở Tuần 3, sau đó xuất ra `docs/BaoCaoKyThuatMang.pdf`.

---

## M1. Sơ đồ luồng gói tin khi truy cập trang bị chặn và được phép

### 1.1. Đường đi của truy vấn DNS

```text
  Trình duyệt (Chrome / Edge / Firefox)
       │  1. Gõ "www.tiktok.com" → gọi getaddrinfo()
       ▼
  Windows Stub Resolver (DNS Client Service)
       │  2. Gửi gói UDP port 53 tới DNS cấu hình trên card mạng: 127.0.0.1:53
       │     [Header: ID=0x4a1f, QR=0, RD=1] [Question: www.tiktok.com, A, IN]
       ▼
  OGK DNS Proxy (127.0.0.1:53 — agent/filters/dns_proxy.py)
       │  3. Parse gói RFC 1035 (dns_message.py)
       │  4. DomainFilter.decide("www.tiktok.com") xét 7 bậc ưu tiên:
       │     (1) Miễn chặn → (2) Phụ huynh mở → (3) Phụ huynh chặn →
       │     (4) DoH/Canary → (5) Nhóm nội dung (khớp hậu tố "tiktok.com" = social)
       │
       ├──► [NHÁNH BỊ CHẶN — ~1,4 ms, không ra Internet]
       │       5a. Tạo gói trả lời: RCODE=NOERROR, Answer: www.tiktok.com A 0.0.0.0 (TTL=10s)
       │           (với AAAA trả "::"; với DoH canary trả NXDOMAIN)
       │       6a. Gửi BlockNotice → Tray UI (TV1) hiển thị lý do & người đặt luật (NT4)
       │       7a. Ghi sự kiện F3: {type: "blocked_domain", subject: "tiktok.com", ...}
       │       8a. Trình duyệt nhận 0.0.0.0 → kết nối thất bại ngay, không tải trang.
       │
       ├──► [NHÁNH SAFESEARCH — vd www.google.com]
       │       5b. Hỏi upstream IP của "forcesafesearch.google.com"
       │       6b. Trả CNAME www.google.com → forcesafesearch.google.com + A 216.239.38.120
       │           (trả NODATA cho bản ghi HTTPS/SVCB để tránh né SafeSearch)
       │
       └──► [NHÁNH ĐƯỢC PHÉP — vd hcmus.edu.vn]
               5c. Chuyển tiếp nguyên gói tới Upstream DNS (DNS gốc nhà mạng / 1.1.1.1)
               6c. Nhận gói trả lời thật (123.21.32.1) → chuyển trả lại Windows Stub Resolver
               7c. Ghi sự kiện F3: {type: "domain_query", subject: "hcmus.edu.vn", ...}
```

### 1.2. Minh họa bắt gói tin

Bản bắt gói thật được thực hiện bằng `tshark` (bộ dòng lệnh của Wireshark) trên giao diện **Adapter for loopback traffic capture (`\Device\NPF_Loopback`)**, bộ lọc bắt `udp port 53`, trong lúc chạy `python -m agent.filters` và 3 lệnh:

```powershell
nslookup www.tiktok.com 127.0.0.1
nslookup www.google.com 127.0.0.1
nslookup hcmus.edu.vn 127.0.0.1
```

- Bằng chứng chính: `tests/evidence/m1_wireshark_real.pcap` (18 gói, mở bằng Wireshark với bộ lọc `dns`) và ảnh chụp `tests/evidence/m1_wireshark.png`.
- Bản mô phỏng đối chiếu: `tests/evidence/m1_dns_flow.pcap` do `tests/network/capture_m1_trace.py` tạo ra. Bản này ghi ở tầng ứng dụng với upstream giả lập nên chỉ dùng để giải thích đường đi, không dùng làm bằng chứng bắt gói.

Kết quả quan sát trong `m1_wireshark_real.pcap`:

| Lệnh kiểm chứng | Gói Query (`127.0.0.1 → 127.0.0.1:53`) | Gói Response (`127.0.0.1:53 → 127.0.0.1`) |
| --- | --- | --- |
| `nslookup www.tiktok.com 127.0.0.1` | `A www.tiktok.com` và `AAAA www.tiktok.com` | `A 0.0.0.0` và `AAAA ::` — trả lời tại chỗ, không có gói ra Internet |
| `nslookup www.google.com 127.0.0.1` | `A www.google.com` và `AAAA www.google.com` | `CNAME forcesafesearch.google.com` kèm `A 216.239.38.120` hoặc `AAAA 2001:4860:4802:32::78` |
| `nslookup hcmus.edu.vn 127.0.0.1` | `A hcmus.edu.vn` và `AAAA hcmus.edu.vn` | `A 123.21.32.1` (chuyển tiếp upstream); câu `AAAA` trả rỗng vì miền không có IPv6 |

Ghi chú: mỗi lệnh `nslookup` còn gửi thêm một truy vấn `PTR 1.0.0.127.in-addr.arpa` để tìm tên máy chủ `127.0.0.1`. Proxy trả NXDOMAIN nên `nslookup` in `Server: UnKnown`. Đây là hành vi bình thường của công cụ, không phải lỗi của bộ lọc.

--- | --- | --- |
| `nslookup www.tiktok.com 127.0.0.1` | Standard query `A www.tiktok.com` & `AAAA www.tiktok.com` | `A 0.0.0.0` (TTL 10s), `AAAA ::` (TTL 10s) — không có gói ra Internet |
| `Resolve-DnsName www.google.com -Server 127.0.0.1 -DnsOnly -Type A` | Standard query `A www.google.com` | `CNAME forcesafesearch.google.com` + `A 216.239.38.120` (TTL 300s) |
| `nslookup hcmus.edu.vn 127.0.0.1` | Standard query `A hcmus.edu.vn` | Chuyển tiếp upstream → `A 123.21.32.1` |

---

## M2. So sánh bốn phương án lọc website

| Tiêu chí | 1. Tệp `hosts` | 2. DNS Proxy cục bộ (**chọn**) | 3. Proxy HTTP(S) cục bộ | 4. Bộ lọc WFP (Windows Filtering Platform) |
| --- | --- | --- | --- | --- |
| **Độ chính xác** | Thấp — chỉ khớp chính xác từng tên miền, **không hỗ trợ wildcard / miền con**. | Cao ở mức tên miền & mọi miền con; ép được SafeSearch bằng CNAME. Không lọc theo đường dẫn URL (nhưng khớp NT2). | Rất cao — lọc được từng đường dẫn URL và nội dung trang. | Cao ở tầng IP/cổng/tiến trình; khó ánh xạ IP ↔ tên miền (CDN dùng chung IP). |
| **Khả năng chặn HTTPS** | Có (chặn ở bước phân giải tên trước khi TLS bắt tay). | **Có** (chặn trước khi kết nối TLS; không cần giải mã HTTPS). | Cần cài chứng chỉ CA gốc vào máy trẻ để giải mã (MITM) → rủi ro bảo mật, gãy certificate pinning. | Có ở tầng IP/SNI, nhưng tốn công xử lý phân mảnh TLS. |
| **Chi phí hiện thực** | Rất thấp (~20 dòng code). | **Vừa phải** (~450 dòng Python chuẩn, không phụ thuộc ngoài, dễ kiểm thử). | Cao (quản lý CA, TLS 1.3, HTTP/2, WebSocket). | Rất cao (lập trình C/C++ driver kernel hoặc Win32 API phức tạp, dễ gây BSOD nếu lỗi). |
| **Khả năng bị vượt** | Dễ vượt nếu có tên miền con mới hoặc trình duyệt bật DoH. | Trung bình — giảm thiểu bằng tắt DoH + tường lửa cổng 53/853; không chặn được truy cập trực tiếp IP hoặc VPN. | Dễ bị ứng dụng không tuân thủ system proxy bỏ qua. | Khó vượt nhất (chặn ở tầng mạng hệ điều hành, kể cả IP trực tiếp). |
| **Ảnh hưởng hiệu năng** | Gần bằng 0 (file lớn > vài nghìn dòng làm chậm DNS Client Windows). | **Rất nhỏ**: tăng p50 khoảng **+2,4 ms**, RAM ~27 MB, CPU rảnh ~0,18%. | Cao (giải mã & mã hóa lại toàn bộ lưu lượng HTTPS). | Thấp nếu viết tốt bằng C/C++, nhưng tăng độ phức tạp triển khai. |

**Lý do chọn DNS Proxy cục bộ (`127.0.0.1:53`):**
1. **Phù hợp tuyệt đối với triết lý tối thiểu dữ liệu (NT2):** không giải mã HTTPS (không MITM), không đọc URL đầy đủ hay nội dung trang web của trẻ.
2. **Đáp ứng đủ toàn bộ yêu cầu bắt buộc (F2):** chặn miền và toàn bộ miền con, ép SafeSearch/YouTube Restricted Mode, chặn điểm cuối DoH + canary Firefox, trả lý do chặn rõ ràng cho TV1.
3. **Nhẹ, ổn định và dễ bảo trì:** chỉ dùng thư viện chuẩn Python, dễ đóng gói vào Windows Service cùng TV1, không cần ký driver kernel như WFP.

---

## M3. Phân tích các kỹ thuật vượt rào (Bypass) và giới hạn

Nhóm phân tích **9 kỹ thuật vượt rào** (yêu cầu tối thiểu 7), kèm kết quả thử nghiệm thực tế và biện pháp hoặc lý do chấp nhận rủi ro:

| # | Kỹ thuật vượt rào | Mô tả cách trẻ thực hiện | Kết quả thử nghiệm thực tế | Biện pháp đối phó / Lý do chấp nhận rủi ro |
| :---: | --- | --- | --- | --- |
| 1 | **Đổi DNS thủ công (sang `8.8.8.8` / `1.1.1.1`)** | Vào Network Settings đổi IPv4 DNS hoặc dùng công cụ tự gửi truy vấn tới `8.8.8.8:53`. | Với tài khoản Standard User, Windows từ chối đổi card mạng. Khi chạy `dns_enable.ps1 -BlockOutbound53`, Windows Firewall chặn cổng 53/853 ra mọi IP ngoài danh sách upstream. | **Đối phó:** Không cấp quyền Administrator cho trẻ + tường lửa chặn cổng 53/853 ra các DNS công cộng khác. *Giới hạn:* Trẻ dùng `nslookup` hỏi thẳng IP upstream gốc thì Windows Firewall cho qua (chấp nhận rủi ro vì không chặn được bằng rule Block>Allow của Windows Firewall thuần). |
| 2 | **DNS-over-HTTPS (DoH)** | Bật *Use secure DNS* trong Chrome/Edge/Firefox để giấu truy vấn DNS trong cổng 443. | Proxy chặn 22 điểm cuối DoH (`dns.google`, `cloudflare-dns.com`...), trả `NXDOMAIN` cho `use-application-dns.net` (Firefox tự tắt DoH). Script đặt Registry `DnsOverHttpsMode=off` khóa cài đặt Chrome/Edge/Firefox. | **Đối phó:** Kết hợp 3 lớp (chặn tên miền DoH + canary + chính sách trình duyệt). *Giới hạn:* Nếu trẻ tự dựng máy chủ DoH theo địa chỉ IP riêng chưa có trong danh sách thì tầng DNS không chặn được. |
| 3 | **DNS-over-TLS (DoT)** | Ứng dụng tự kết nối TLS tới cổng `853` của `1.1.1.1` hoặc `8.8.8.8`. | Bị chặn khi bật `-BlockOutbound53` (chặn cả cổng TCP/UDP `853`). | **Đối phó:** Luật tường lửa chặn cổng `853` chiều ra. |
| 4 | **VPN / Proxy công cộng** | Cài ứng dụng VPN (WARP, ProtonVPN...) hoặc tiện ích proxy trên trình duyệt để mã hóa toàn bộ lưu lượng qua cổng 443. | Khi VPN kết nối thành công, toàn bộ DNS và lưu lượng đi trong đường hầm VPN, vượt qua `127.0.0.1:53`. | **Đối phó một phần:** Chặn ứng dụng VPN bằng `app_control.py` (tên + SHA-256) và chặn tên miền tải VPN. *Chấp nhận rủi ro:* Tiện ích proxy/VPN trên trình duyệt chạy cổng 443 vượt khỏi phạm vi bộ lọc DNS; cần quản lý tiện ích trình duyệt hoặc tường lửa doanh nghiệp (ngoài phạm vi đồ án). |
| 5 | **Truy cập trực tiếp bằng địa chỉ IP** | Gõ thẳng `https://157.240.x.x` thay vì tên miền để bỏ qua bước hỏi DNS. | DNS proxy không nhận được truy vấn nào. Tuy nhiên phần lớn trang lớn (TikTok, Facebook, Cloudflare) dùng chung IP ảo (SNI) nên truy cập thẳng bằng IP thường báo lỗi chứng chỉ TLS hoặc 404. | **Chấp nhận rủi ro (giới hạn vốn có của DNS):** Không thể chặn kết nối IP thuần ở tầng DNS; hướng nâng cấp tương lai là bổ sung lọc tầng mạng WFP. |
| 6 | **Đổi tên tệp thực thi (`.exe`)** | Chép `notepad.exe` hoặc game sang thư mục khác, đổi tên thành `game.exe` hoặc `explorer.exe`. | Đã kiểm thử tự động (`test_renamed_executable_is_detected_and_terminated`): agent vẫn nhận diện đúng qua mã băm **SHA-256**, kết thúc tiến trình trong ≤ 1 giây và thông báo rõ tệp đã bị đổi tên. | **Đối phó triệt để** cho file không bị chỉnh sửa nội dung. *Giới hạn:* Nếu trẻ biết biên dịch lại hoặc thêm byte rác vào cuối file (đổi mã băm), SHA-256 sẽ đổi — chấp nhận rủi ro vì vượt quá khả năng đa số trẻ 6–11 tuổi. |
| 7 | **Kết thúc tiến trình (Task Manager / `taskkill`)** | Trẻ mở Task Manager nhấn *End Task* vào dịch vụ OpenGuard. | Tài khoản Standard User nhận lỗi `Access Denied` vì Windows Service chạy dưới quyền `LocalSystem`. Nếu service bị dừng sự cố, SCM Recovery tự khởi động lại. | **Đối phó:** Chạy dưới `LocalSystem`, bật SCM Recovery Options và theo dõi heartbeat 60s để báo phụ huynh nếu thiết bị im lặng. (Cấm dùng kỹ thuật rootkit/ẩn tiến trình theo Danh mục cấm). |
| 8 | **Safe Mode / Khởi động từ USB (Live OS)** | Khởi động Windows vào Safe Mode (service không chạy) hoặc boot Ubuntu từ USB. | Trong Safe Mode, dịch vụ bên thứ ba và bộ lọc không khởi động. | **Chấp nhận rủi ro ở tầng phần mềm:** Không phần mềm user-space nào ngăn được hành vi ở tầng BIOS/UEFI. Khuyến nghị phụ huynh đặt mật khẩu BIOS và tắt USB Boot. |
| 9 | **Tài khoản Windows khác** | Trẻ đăng nhập sang tài khoản Administrator hoặc tài khoản phụ không được giám sát. | Nếu vào tài khoản Admin, trẻ có quyền gỡ cài đặt hoặc tắt service. | **Đối phó:** Dịch vụ Windows chạy toàn máy (mọi tài khoản), nhưng hiệu quả phụ thuộc việc **phụ huynh giữ mật khẩu tài khoản Administrator** và chỉ tạo tài khoản Standard User cho trẻ (yêu cầu F5). |

---

## M4. Đánh giá độ chính xác và đo hiệu năng

### 4.1. Độ chính xác bộ lọc (50 miền cần chặn + 20 miền giáo dục)

- **Phương pháp:** Chạy `python tests/network/eval_filter.py --live` gửi truy vấn UDP thật tới `127.0.0.1:53` trên bộ dữ liệu `tests/fixtures/domains.csv` (50 miền cần chặn gồm mạng xã hội, trò chơi, DoH, miền mô phỏng `.ogk.test` + 20 miền giáo dục + 5 SafeSearch + 5 miễn chặn).
- **Kết quả thực tế** (chi tiết từng miền trong `tests/evidence/filter_eval_live.csv` và `filter_eval_live.md`):
  - **Chặn đúng:** **50 / 50 (100,0%)** — đạt yêu cầu ≥ 95% (≥ 48/50).
  - **Chặn nhầm miền giáo dục (dương tính giả):** **0 / 20 (0,0%)** — đạt yêu cầu 0.
  - **SafeSearch:** **5 / 5** trả về đúng bản ghi `CNAME` (`forcesafesearch.google.com`, `strict.bing.com`, `restrict.youtube.com`, `safe.duckduckgo.com`).
  - **Miễn chặn vĩnh viễn:** **5 / 5** (`tongdai111.vn`, `chinhphu.vn`, `moh.gov.vn`, `smas.edu.vn`, `www.msftconnecttest.com`) đều được cho phép.
- **Bảng phân loại nộp kèm:** `agent/filters/data/categories.csv` gồm **224 mục** phủ đủ 6 nhóm (Giáo dục 76, Giải trí 40, Mạng xã hội 38, Trò chơi 37, Không phù hợp mô phỏng 20, Chưa phân loại 13) — đạt yêu cầu ≥ 200 mục.

### 4.2. Độ trễ phân giải DNS (có và không có agent)

- **Phương pháp:** Chạy `tests/network/measure_dns_latency.py` trên máy Windows 11, mạng gia đình Viettel, cùng upstream `1.1.1.1`. Đo 30 tên miền × 2 vòng = **60 mẫu** cho mỗi đường đi, đảo thứ tự hỏi xen kẽ để loại bỏ sai lệch bộ nhớ đệm. Tính phân vị theo nearest-rank.
- **Kết quả** (số liệu thô: `tests/evidence/dns_latency_raw.csv`):

| Đường đi | Số mẫu hợp lệ | Lỗi/timeout | p50 (ms) | p95 (ms) | Trung bình (ms) | Nhỏ nhất (ms) | Lớn nhất (ms) |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Không có agent (hỏi thẳng `1.1.1.1`) | 57 | 3 | **59,8** | **164,5** | 69,5 | 34,4 | 193,9 |
| Có agent — miền được phép (chuyển tiếp) | 60 | 0 | **62,2** | **264,2** | 171,3 | 35,3 | 2004,1 |
| Có agent — miền bị chặn (trả lời tại chỗ) | 60 | 0 | **1,4** | **2,0** | 1,5 | 0,6 | 2,4 |

- **Nhận xét:**
  - Chênh lệch trung vị (**p50**) do đi qua DNS proxy chỉ là **+2,4 ms** — người dùng hoàn toàn không cảm nhận được khi duyệt web.
  - Ở p95 xuất hiện vài mẫu mạng chậm tức thời (cao nhất 2004 ms do mất gói UDP ra Internet); còn với các miền bị chặn, proxy trả lời trực tiếp tại chỗ chỉ mất **1,4 ms (p50) / 2,0 ms (p95)**.

### 4.3. Tài nguyên CPU và RAM

- **Phần bộ lọc (TV2 — đã đo):** Chạy `tests/network/measure_filter_resources.py` lấy **30 mẫu** (1 mẫu/giây) bằng `psutil` trên CPU 8 luồng logic, Python 3.14.6. Cao điểm mô phỏng 8 luồng gửi liên tục đạt **194 truy vấn/giây**. Số liệu thô: `tests/evidence/filter_resources_raw.csv`.

| Thành phần & Giai đoạn | Số mẫu | CPU TB (%) | CPU max (%) | RAM TB (MB) | RAM max (MB) |
| --- | :---: | :---: | :---: | :---: | :---: |
| Bộ lọc (DNS + AppControl) — Rảnh | 30 | **0,18** | 0,78 | **26,7** | 27,2 |
| Bộ lọc (DNS + AppControl) — Cao điểm (194 qps) | 30 | **5,07** | 8,40 | **27,1** | 27,5 |
| Toàn bộ Agent (Service + Tray) — Rảnh | 30 | `[Chờ TV1]` | `[Chờ TV1]` | `[Chờ TV1]` | `[Chờ TV1]` |
| Toàn bộ Agent (Service + Tray) — Cao điểm | 30 | `[Chờ TV1]` | `[Chờ TV1]` | `[Chờ TV1]` | `[Chờ TV1]` |

### 4.4. Độ trễ áp dụng chính sách và lệnh khẩn từ Dashboard

| Thao tác | Tiêu chí đề | Số mẫu | p50 (s) | p95 (s) | Kết quả |
| --- | --- | :---: | :---: | :---: | :---: |
| Đổi luật thường (chặn/mở miền) | ≤ 60 giây | 30 | `[Chờ TV3+TV1]` | `[Chờ TV3+TV1]` | `[Chờ tích hợp]` |
| Lệnh khẩn WebSocket (khóa / mở / +15 phút) | ≤ 5 giây | 30 | `[Chờ TV3+TV1]` | `[Chờ TV3+TV1]` | `[Chờ tích hợp]` |

---

## M5. Khả năng chịu lỗi

### 5.1. Sự cố mạng / DNS Upstream (đã đo — `tests/evidence/fault_dns_upstream.md`)

| Kịch bản | Hành vi mong đợi | Hành vi thực tế đo được | Thời gian phục hồi |
| --- | --- | --- | --- |
| **Upstream thứ nhất ngừng hoạt động** (`192.0.2.1` chết, `1.1.1.1` sống) | Proxy tự chuyển sang upstream dự phòng và đảo lên đầu danh sách để các truy vấn sau không bị chậm nữa. | Lần 1 mất `2057,1 ms` (timeout 2s ở server chết rồi hỏi `1.1.1.1` thành công). Từ lần 2–10 ổn định `41,4–55,8 ms`, 0 lỗi. Miền bị chặn (`tiktok.com`) trả `0.0.0.0` trong `0,9 ms`. | **~2 giây** (ngay sau truy vấn lỗi đầu tiên) |
| **Mất toàn bộ Internet** (mọi upstream đều chết) | Proxy không treo; trả `SERVFAIL` có kiểm soát cho miền được phép; vẫn áp dụng luật chặn cục bộ bình thường. | 10/10 miền được phép trả `SERVFAIL` sau ~`4015 ms` (2 upstream × 2s). Miền bị chặn vẫn trả `0.0.0.0` ngay sau `1,1 ms`. | Tự hồi phục ngay khi có mạng trở lại |

### 5.2. Kịch bản cấp toàn hệ thống (ghép từ TV1 & TV3)

| Kịch bản | Hành vi mong đợi | Hành vi thực tế | Thời gian phục hồi |
| --- | --- | --- | --- |
| **Mất mạng (đồng bộ sự kiện)** | Agent tiếp tục đếm giờ và áp luật trong SQLite cục bộ; khi có mạng gửi lại theo lô kèm `idempotency_key` không bị đếm trùng. | `[Chờ TV1+TV3]` | `[Chờ TV1+TV3]` |
| **Máy chủ OGK ngừng hoạt động** | Agent không sập, vẫn lọc DNS/ứng dụng bình thường; hàng đợi sự kiện chờ server bật lại. | `[Chờ TV1+TV3]` | `[Chờ TV1+TV3]` |
| **Agent Service bị kết thúc** | SCM Recovery Options tự khởi động lại service và mở lại DNS proxy tại `127.0.0.1:53`. | `[Chờ TV1]` | `[Chờ TV1]` |

---

## M6. Đồng bộ thời gian và chống chỉnh đồng hồ hệ thống

- **Cơ chế chống lùi giờ hệ thống:**
  1. **Đồng hồ đơn điệu (`time.monotonic`):** Mọi bộ đếm khoảng thời gian trong Agent (đếm thời gian sử dụng màn hình của TV1 và bộ chống spam `Throttle` của TV2 trong `agent/filters/notices.py`) đều tính hiệu số theo `time.monotonic()` của hệ điều hành — giá trị này chỉ tăng tuyến tính, **không bị ảnh hưởng** khi người dùng lùi đồng hồ Windows 3 giờ.
  2. **Đối chiếu thời gian máy chủ mỗi nhịp tim (heartbeat 60 giây):** Server trả về `server_utc` trong phản hồi heartbeat. Agent tính độ lệch $|\text{local\_utc} - \text{server\_utc}|$; nếu vượt ngưỡng **120 giây**, Agent ghi sự kiện cảnh báo và dùng thời gian quy đổi từ máy chủ làm mốc kiểm tra khung giờ (ma trận 7×48).
  3. **Kiểm chứng thực tế (lùi đồng hồ 3 giờ & sai số so với đồng hồ bấm tay ≤ ±30 giây/giờ):** `[Chờ TV1 bổ sung bảng kết quả đo]`.
