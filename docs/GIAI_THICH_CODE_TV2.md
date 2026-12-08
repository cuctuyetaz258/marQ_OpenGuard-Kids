# Giải thích toàn bộ code phần Thành viên 2 (dành cho người không rành lập trình)

Tài liệu này giải thích **tất cả các file code** thuộc nhiệm vụ Thành viên 2 (Bộ lọc và Thực nghiệm mạng) của đồ án **OpenGuard Kids**, theo **đúng thứ tự logic từ nhỏ đến lớn**, dùng ví dụ đời thường, không đòi hỏi kiến thức lập trình sâu.

---

## 1. Bức tranh tổng thể bằng ví dụ đời thường

Nhiệm vụ của Thành viên 2 gồm **2 cánh cửa bảo vệ** trên máy tính của trẻ:

1. **Cửa 1 — Bộ lọc Website (DNS Proxy tại `127.0.0.1:53`)**
   - Bình thường, khi bé gõ `tiktok.com` vào trình duyệt, máy tính không hiểu chữ `tiktok.com` mà phải hỏi một "cuốn danh bạ Internet" gọi là **máy chủ DNS** (ví dụ của nhà mạng Viettel/FPT hoặc `1.1.1.1`) để lấy số địa chỉ IP (giống số điện thoại).
   - OpenGuard Kids đặt một **"người gác cổng" (DNS Proxy)** ngay trên máy của trẻ ở địa chỉ `127.0.0.1` (nghĩa là *chính máy này*), cổng `53` (cổng chuẩn của DNS).
   - Mọi câu hỏi *"trang này số điện thoại là gì?"* đều đi qua người gác cổng trước:
     - **Trang học tập (`hcmus.edu.vn`, `khanacademy.org`)** → Gác cổng hỏi hộ danh bạ thật rồi trả lại IP → Bé vào bình thường.
     - **Trang bị chặn (`tiktok.com`, `roblox.com`)** → Gác cổng trả về địa chỉ rỗng `0.0.0.0` (không có nhà nào ở địa chỉ này) → Trình duyệt không mở được, đồng thời báo cho giao diện hiện lý do dễ hiểu cho bé.
     - **Trang tìm kiếm (`www.google.com`, `www.youtube.com`)** → Gác cổng chỉ sang phiên bản an toàn (`forcesafesearch.google.com`, `restrict.youtube.com`) → Tự động ẩn nội dung xấu.

2. **Cửa 2 — Bộ kiểm soát Ứng dụng (`app_control.py`)**
   - Mỗi giây một lần, một **"bác bảo vệ"** đi tuần tra danh sách các phần mềm đang chạy trên Windows.
   - Nếu chỉ nhìn **tên file**, bé có thể đổi tên `game.exe` thành `word.exe` để đánh lừa.
   - Vì vậy bác bảo vệ lấy **"dấu vân tay" của nội dung file** gọi là **mã băm SHA-256** (một chuỗi 64 ký tự duy nhất cho nội dung file; đổi tên file thì dấu vân tay **không đổi**).
   - Trùng tên hoặc trùng dấu vân tay bị cấm → Đóng phần mềm và hiện cửa sổ giải thích cho bé biết vì sao bị đóng.

---

## 2. Thứ tự đọc code từ dễ đến khó (Sơ đồ logic)

Hãy tưởng tượng code được lắp ghép như các tầng Lego từ dưới lên trên:

```text
Tầng 1 (Dữ liệu gốc)      : agent/filters/data/*        ← 4 cuốn sổ danh sách (224 trang web, miễn chặn, DoH, SafeSearch)
                                   │
Tầng 2 (Công cụ nền)      : domains.py                  ← Cắt nhỏ & chuẩn hóa tên miền
                            categories.py               ← Đọc 4 cuốn sổ dữ liệu lên bộ nhớ
                            policy.py                   ← Tờ "nội quy của bố mẹ" (chính sách)
                            notices.py                  ← Tạo câu giải thích cho bé + phiếu báo cáo 7 dòng
                                   │
Tầng 3 (Bộ não quyết định): domain_filter.py            ← Xét 7 bậc ưu tiên: Cho phép / Chặn / SafeSearch
                                   │
Tầng 4 (Chạy thật trên OS): dns_message.py + dns_proxy.py ← Đọc/viết gói tin mạng & đứng gác ở 127.0.0.1:53
                            app_control.py              ← Quét phần mềm đang chạy bằng tên + SHA-256
                                   │
Tầng 5 (Bật/tắt & Kiểm thử): agent/scripts/*.ps1        ← Công tắc chuyển DNS Windows sang 127.0.0.1
                             tests/unit/*, integration/*, network/* ← Kiểm tra tự động & đo tốc độ
```

---

## 3. Giải thích chi tiết từng file theo đúng thứ tự trên

### Bước 1 — 4 file dữ liệu trong `agent/filters/data/` ("4 cuốn sổ tra cứu")

Tất cả đều là file văn bản thường, mở bằng Notepad hay Excel đều đọc được:

1. **`categories.csv`** (224 tên miền chia làm **6 nhóm** theo đúng đề bài):
   - `education` (Giáo dục — 76 trang): `hcmus.edu.vn`, `olm.vn`, `khanacademy.org`, `wikipedia.org`...
   - `entertainment` (Giải trí — 40 trang): `youtube.com`, `pbskids.org`, `disney.com`...
   - `social` (Mạng xã hội — 38 trang): `facebook.com`, `tiktok.com`, `instagram.com`, `discord.com`...
   - `games` (Trò chơi — 37 trang): `roblox.com`, `minecraft.net`, `poki.com`, `y8.com`...
   - `adult` (Không phù hợp lứa tuổi — 20 trang): **dùng tên miền mô phỏng** kết thúc bằng `.ogk.test` và `.example` (tuyệt đối không dùng web người lớn thật theo đúng quy định chấm điểm của đề).
   - `uncategorized` (Chưa phân loại — 13 trang): báo chí, thương mại điện tử...
2. **`exempt_domains.txt`** (Danh sách miễn chặn vĩnh viễn — Nguyên tắc NT6):
   - Chứa `edu.vn`, `moet.gov.vn`, `tongdai111.vn` (Tổng đài quốc gia bảo vệ trẻ em 111), `gov.vn`, `chinhphu.vn` và tên miền kiểm tra mạng của Windows (`msftconnecttest.com`).
   - **Ý nghĩa:** Kể cả khi phụ huynh lỡ tay thêm vào danh sách chặn, trẻ **vẫn luôn truy cập được**.
3. **`doh_endpoints.txt`** (22 máy chủ DNS-over-HTTPS phổ biến):
   - Chứa `dns.google`, `cloudflare-dns.com`, `dns.quad9.net`... để chặn đường đi vòng (bypass) khi trình duyệt cố gửi DNS mã hóa qua HTTPS.
4. **`safesearch.csv`**:
   - Bảng ánh xạ: `www.google.com → forcesafesearch.google.com`, `www.bing.com → strict.bing.com`, `www.youtube.com → restrict.youtube.com`, `duckduckgo.com → safe.duckduckgo.com`.
5. **`sample_policy.json`**:
   - File ví dụ mẫu một bản luật phụ huynh gửi xuống để chạy demo.

---

### Bước 2 — `agent/filters/domains.py` ("Cái kéo xử lý tên miền")

File này rất ngắn, chỉ làm **3 việc cơ bản** với tên miền:

- **`normalize(domain)` — Chuẩn hóa**: biến `"  WWW.TikTok.com. "` (viết hoa, thừa dấu cách, thừa dấu chấm) thành `"www.tiktok.com"` để so sánh không bị sai.
- **`suffixes(domain)` & `match_suffix(...)` — Cắt hậu tố để chặn cả miền con**:
  - Khi nhận `m.video.tiktok.com`, hàm cắt thành danh sách từ cụ thể đến chung:
    `["m.video.tiktok.com", "video.tiktok.com", "tiktok.com", "com"]`
  - Tra lần lượt trong danh sách chặn → gặp `tiktok.com` là khớp ngay! Nhờ vậy chỉ cần ghi 1 dòng `tiktok.com` là chặn được **mọi tên miền con** của TikTok.
- **`registrable_domain(domain)` — Rút gọn tên miền cấp hai (Nguyên tắc NT2 — Tối thiểu dữ liệu)**:
  - Đề bài cấm lưu đường dẫn chi tiết, chỉ được lưu tên miền cấp hai.
  - Hàm rút `m.video.tiktok.com` → `tiktok.com`, nhưng vẫn đủ thông minh để giữ 3 phần với đuôi Việt Nam: `portal.hcmus.edu.vn` → `hcmus.edu.vn` (chứ không cắt nhầm thành `edu.vn`).

---

### Bước 3 — `agent/filters/categories.py` ("Người thủ thư đọc 4 cuốn sổ")

- Khi chương trình khởi động, `CategoryDB.load()` đọc 4 file trong thư mục `data/` lên bộ nhớ RAM một lần duy nhất (dùng hàm `default_db()`).
- Lý do đọc 1 lần vào RAM: mỗi giây máy tính có thể hỏi hàng chục tên miền; nếu mỗi lần đều mở file trên ổ cứng thì rất chậm. Để sẵn trong RAM giúp tra cứu chỉ mất **chưa tới 0,1 mili-giây**.
- Ngoài ra file này khai báo `DOH_CANARY_DOMAINS = {"use-application-dns.net"}` — đây là tên miền đặc biệt của trình duyệt Firefox: khi proxy trả về "không tồn tại" (`NXDOMAIN`), Firefox sẽ tự hiểu mạng đang có bộ lọc phụ huynh và **tự tắt DNS-over-HTTPS**.

---

### Bước 4 — `agent/filters/policy.py` ("Tờ nội quy của bố mẹ")

- Phụ huynh chỉnh luật trên web Dashboard (phần của TV3), gửi xuống Agent (phần của TV1) ở dạng JSON.
- `FilterPolicy.from_dict(...)` chuyển cục JSON đó thành đối tượng Python gọn gàng chứa:
  - `policy_id`, `version`, `set_by` (ví dụ `"Mẹ"` — để báo cho trẻ biết ai đặt luật).
  - `category_actions`: hành động cho 6 nhóm. Mặc định cho **trẻ 6–11 tuổi**:
    - Giáo dục: **Cho phép**
    - Giải trí: **Cho phép** (có ép SafeSearch / YouTube Restricted Mode)
    - Mạng xã hội: **Chặn** (các nền tảng này yêu cầu 13+ tuổi)
    - Trò chơi: **Chặn** (phụ huynh chủ động mở khi cần)
    - Không phù hợp lứa tuổi: **Luôn chặn** (code khóa cứng, không cho mở)
    - Chưa phân loại: **Cho phép** (tránh chặn nhầm bài học của bé)
  - `blocked_domains`, `allowed_domains`: danh sách phụ huynh tự thêm.
  - `blocked_apps`, `allowed_apps`: danh sách ứng dụng (chứa tên + mã SHA-256 + tên hiển thị thân thiện).
  - `safesearch`, `block_doh`: công tắc bật/tắt SafeSearch và chống DoH.

---

### Bước 5 — `agent/filters/notices.py` ("Tờ giấy giải thích & Phiếu báo cáo")

Phục vụ trực tiếp 2 nguyên tắc bắt buộc của đề bài:

1. **`BlockNotice` (Nguyên tắc NT4 — Mọi hành động phải giải thích được)**:
   - Mỗi khi chặn web hoặc app, tạo một phiếu gồm: bị chặn cái gì (`subject`), thuộc nhóm nào (`category`), **lý do bằng tiếng Việt dễ hiểu cho học sinh tiểu học** (`reason`), **ai đặt luật** (`rule_owner`), và cờ `can_report = True` để giao diện TV1 hiện nút *"Em nghĩ trang này bị chặn nhầm"*.
2. **`make_event(...)` (Nguyên tắc NT2 & F3 — Tối thiểu dữ liệu)**:
   - Tạo đúng **7 trường** theo lược đồ F3: `ts, device_id, child_id, type, subject, duration_sec, policy_id`. Tuyệt đối không có URL đầy đủ, tiêu đề cửa sổ hay nội dung gõ phím.
3. **`Throttle` (Bộ chống spam)**:
   - Một trang web khi mở có thể gửi 20–30 truy vấn DNS liên tiếp. `Throttle` dùng đồng hồ đơn điệu (`time.monotonic` — không bị lừa nếu trẻ chỉnh giờ Windows) để đảm bảo cùng một trang chỉ bật thông báo tối đa **1 lần mỗi 30 giây** và chỉ ghi log chặn **1 lần mỗi 60 giây**.

---

### Bước 6 — `agent/filters/domain_filter.py` ("Bộ não ra quyết định 7 tầng")

Đây là file **quan trọng nhất về mặt logic**. Hàm `DomainFilter.decide(domain)` nhận 1 tên miền và đi qua **đúng 7 bậc ưu tiên** từ trên xuống dưới (gặp bậc nào khớp là dừng và trả kết quả ngay):

| Thứ tự | Kiểm tra gì? | Quyết định | Ý nghĩa |
| :---: | --- | --- | --- |
| **1** | Có nằm trong danh sách **Miễn chặn** (`edu.vn`, `tongdai111.vn`, `gov.vn`) hoặc là máy chủ OGK không? | **CHO PHÉP** | Ưu tiên an toàn tuyệt đối (NT6), không ai ghi đè được. |
| **2** | Phụ huynh có đưa vào **`allowed_domains`** không? | **CHO PHÉP** *(vẫn qua bước 6)* | Luật riêng của bố mẹ thắng luật mặc định theo nhóm. |
| **3** | Phụ huynh có đưa vào **`blocked_domains`** không? | **CHẶN** | Bố mẹ chặn đích danh. |
| **4** | Nếu bật `block_doh`: có phải canary Firefox hoặc điểm cuối DoH không? | **NXDOMAIN** / **CHẶN** | Ngăn trình duyệt đi vòng qua bộ lọc. |
| **5** | Nhóm nội dung của tên miền (vd `social`, `games`, `adult`) có đang bị đặt là `block` không? | **CHẶN** | Áp dụng bộ lọc theo độ tuổi. |
| **6** | Nếu bật `safesearch`: có khớp đúng tên miền tìm kiếm (`www.google.com`, `www.youtube.com`...) không? | **SAFESEARCH** | Chuyển hướng sang bản an toàn. |
| **7** | Không rơi vào các trường hợp trên | **CHO PHÉP** | Cho truy cập bình thường. |

> **Điểm thiết kế hay:** `domain_filter.py` hoàn toàn **không đụng tới mạng**, nên chạy kiểm thử tự động hàng trăm tên miền chỉ mất vài mili-giây.

---

### Bước 7 — `agent/filters/dns_message.py` ("Phiên dịch viên gói tin mạng")

- Trên mạng Internet, máy tính không gửi chữ `"tiktok.com"` bình thường mà gửi một chuỗi byte nhị phân theo chuẩn **RFC 1035** (gồm 12 byte đầu gọi là Header, tiếp theo là phần Câu hỏi, rồi Câu trả lời).
- Thay vì cài thư viện ngoài nặng nề, file này viết gọn nhẹ bằng **thư viện chuẩn Python**:
  - `parse_question(data)`: đọc gói tin nhị phân đến để biết máy tính đang hỏi **tên miền nào** và hỏi **loại gì** (`A` = IPv4, `AAAA` = IPv6, `HTTPS`...).
  - `read_name(...)`: giải mã tên miền (có xử lý "con trỏ nén" và chặn vòng lặp quá 20 bước để gói tin lỗi/tấn công không làm treo máy).
  - `build_response(...)`, `a_record`, `aaaa_record`, `cname_record`: đóng gói câu trả lời nhị phân để gửi trả lại Windows.

---

### Bước 8 — `agent/filters/dns_proxy.py` ("Người gác cổng `127.0.0.1:53`")

Nối `dns_message.py` (đọc/viết gói tin) với `domain_filter.py` (bộ não):

- Mở 2 cổng lắng nghe cùng lúc: **UDP 53** (dùng cho 99% truy vấn DNS thường) và **TCP 53** (dùng khi câu trả lời dài), chạy đa luồng để nhiều tab trình duyệt hỏi cùng lúc không bị kẹt.
- Khi nhận 1 gói tin, hàm `handle()` chạy:
  1. Giải mã câu hỏi → gọi `DomainFilter.decide()`.
  2. Nếu **CHO PHÉP**: gọi `forward()` chuyển nguyên câu hỏi lên **DNS thật (upstream)** (ưu tiên dùng DNS gốc của nhà mạng/router đã sao lưu để không lộ dữ liệu sang bên thứ ba; nếu DNS thứ nhất lỗi thì tự động đổi sang DNS dự phòng).
  3. Nếu **CHẶN**: tự trả lời ngay `0.0.0.0` (cho IPv4) hoặc `::` (cho IPv6) với thời gian nhớ ngắn (`TTL = 10 giây`, để khi bố mẹ mở khóa là bé vào được ngay).
  4. Nếu **SAFESEARCH**: trả lời bản ghi `CNAME` trỏ sang `forcesafesearch.google.com` kèm địa chỉ IP thật của nó. Đồng thời trả rỗng cho truy vấn loại `HTTPS/SVCB` để trình duyệt hiện đại không lách được SafeSearch.
  5. Nếu **NXDOMAIN**: trả mã lỗi "tên miền không tồn tại" (cho canary Firefox).
  6. Gọi `_report()`: đẩy `BlockNotice` sang giao diện của TV1 và sự kiện F3 sang bộ đệm của TV1.

---

### Bước 9 — `agent/filters/app_control.py` ("Bác bảo vệ kiểm tra dấu vân tay SHA-256")

Gồm 3 phần rõ ràng:

1. **`sha256_file` & `HashCache`**: đọc file `.exe` từng khúc 1 MB để tính mã băm SHA-256 (không tốn RAM) và **nhớ kết quả trong bộ nhớ đệm** theo `(đường dẫn, kích thước, ngày sửa)`. Nhờ vậy mỗi phần mềm chỉ bị băm **đúng 1 lần**, CPU lúc rảnh chỉ ~0,18%.
2. **`AppMatcher`**: quyết định chặn hay cho phép:
   - **Bảo vệ tiến trình hệ thống thông minh (`is_protected`)**: không bao giờ đóng `explorer.exe`, `winlogon.exe`... **chỉ khi** file đó thực sự nằm trong thư mục `C:\Windows`. Nếu bé đổi tên game thành `explorer.exe` đặt ở Desktop → **vẫn bị bắt!**
   - Ưu tiên 1: `allowed_apps` (khớp mã băm) → Cho phép.
   - Ưu tiên 2: `blocked_apps` (khớp mã băm SHA-256) → **Chặn**, và đánh dấu `renamed = True` nếu tên file hiện tại khác tên gốc để câu thông báo nói rõ *"Tệp này thực chất là ... đã được đổi tên"*.
   - Ưu tiên 3: khớp tên tiến trình → **Chặn**.
3. **`AppController`**: chạy nền mỗi 1 giây quét danh sách tiến trình bằng `psutil`. Tiến trình nào mới xuất hiện mà bị khớp luật → kết thúc (`terminate()`, quá 3 giây thì `kill()`) + gửi `BlockNotice` và sự kiện `blocked_app`.

---

### Bước 10 — Script Windows & Bộ kiểm thử (`agent/scripts/` và `tests/`)

- **`agent/scripts/dns_enable.ps1`**: sao lưu DNS cũ của máy, chuyển DNS các card mạng sang `127.0.0.1`, khóa quyền ghi thư mục cấu hình (chỉ `SYSTEM`/`Administrators`), tuỳ chọn bật tường lửa chặn cổng 53/853 (trừ upstream) và tắt DoH của Chrome/Edge/Firefox.
- **`agent/scripts/dns_disable.ps1`**: khôi phục lại nguyên trạng DNS ban đầu và gỡ luật tường lửa khi tắt/gỡ cài đặt.
- **`tests/unit/`** (22 test) và **`tests/integration/`** (2 test): kiểm tra tự động mọi tình huống (miền con, miễn chặn, SafeSearch, DoH, gói tin lỗi, đổi tên `.exe` và đóng tiến trình thật trên Windows).
- **`tests/network/`**:
  - `eval_filter.py`: chạy chấm điểm trên 50 miền cần chặn + 20 miền giáo dục.
  - `measure_dns_latency.py`: đo tốc độ DNS (p50, p95) có và không có agent (60 mẫu).
  - `measure_filter_resources.py`: đo CPU/RAM lúc rảnh và lúc tải cao (30 mẫu).
  - `fault_dns_upstream.py`: kiểm thử chịu lỗi khi DNS upstream chết.

---

## 4. Minh họa 3 tình huống thực tế chạy qua code

### Tình huống 1: Bé mở `m.tiktok.com`
1. Trình duyệt hỏi Windows: *"IP của `m.tiktok.com` là gì?"* → Windows gửi gói UDP tới `127.0.0.1:53` (`dns_proxy.py`).
2. `dns_message.py` giải mã gói tin → lấy ra tên `"m.tiktok.com"`, loại `A`.
3. `domain_filter.py` kiểm tra 7 bậc: không miễn chặn, không có trong luật riêng của bố mẹ, không phải DoH → sang bậc 5: `domains.py` cắt hậu tố thấy khớp `tiktok.com` thuộc nhóm `social` (đang bị chặn mặc định 6–11 tuổi).
4. `dns_proxy.py` trả về `0.0.0.0` chỉ sau **~1,4 ms** (không hề gửi ra Internet).
5. `notices.py` tạo câu giải thích *"Trang tiktok.com thuộc nhóm 'Mạng xã hội', chưa phù hợp với lứa tuổi của em. Người đặt luật: Mặc định an toàn cho trẻ 6–11 tuổi"* gửi cho TV1 hiện lên màn hình, và ghi 1 sự kiện `blocked_domain` với `subject = "tiktok.com"`.

### Tình huống 2: Bé tìm kiếm trên `www.google.com`
1. Gói tin tới `127.0.0.1:53`.
2. `domain_filter.py` đi tới bậc 6 → khớp `safesearch.csv`: `www.google.com` → `forcesafesearch.google.com`.
3. `dns_proxy.py` hỏi DNS thật lấy IP của `forcesafesearch.google.com` (`216.239.38.120`), rồi trả về cho trình duyệt bản ghi `CNAME` + `A`.
4. Trình duyệt kết nối tới Google SafeSearch — mọi kết quả không phù hợp tự động bị Google lọc ở máy chủ.

### Tình huống 3: Bé chép `notepad.exe` sang Desktop, đổi tên thành `game.exe` rồi mở
1. Trong vòng ≤ 1 giây, `app_control.py` phát hiện tiến trình mới `game.exe`.
2. `HashCache` tính SHA-256 của file `game.exe` → ra đúng chuỗi 64 ký tự của `notepad.exe` đang nằm trong `blocked_apps`.
3. `AppMatcher` báo khớp theo `sha256` với `renamed = True`.
4. `AppController` đóng tiến trình ngay lập tức và gửi thông báo giải thích rằng `game.exe` thực chất là Notepad đã bị đổi tên.

---

## 5. Bộ câu hỏi vấn đáp thường gặp (để bạn tự tin trả lời giảng viên)

1. **Hỏi: Vì sao nhóm chọn DNS proxy cục bộ thay vì sửa file `hosts` hay làm HTTPS Proxy?**
   - *Đáp:* File `hosts` không chặn được tên miền con (wildcard) và không ép được SafeSearch linh hoạt. HTTPS Proxy muốn đọc nội dung HTTPS phải cài chứng chỉ gốc (MITM) — vi phạm triết lý tối thiểu dữ liệu (NT2) và phức tạp. DNS Proxy cục bộ chặn được cả miền con, lọc được cả trang HTTPS (vì trước khi mở HTTPS vẫn phải hỏi DNS), nhẹ (chỉ ~27 MB RAM, độ trễ tăng ~2,4 ms) và tôn trọng quyền riêng tư của trẻ.
2. **Hỏi: Tại sao khi chặn lại trả `0.0.0.0` thay vì không trả lời gì?**
   - *Đáp:* Nếu im lặng, trình duyệt phải chờ hết thời gian (timeout vài giây) rồi thử lại nhiều lần, gây chậm và khó hiểu. Trả `0.0.0.0` (IPv4) / `::` (IPv6) khiến trình duyệt dừng ngay trong ~1,4 ms, đồng thời đặt `TTL = 10 giây` để khi phụ huynh mở chặn thì có tác dụng gần như tức thì.
3. **Hỏi: Nếu trẻ đổi tên file `.exe` hoặc đổi tên thành `explorer.exe` thì sao?**
   - *Đáp:* Bộ kiểm soát ứng dụng đối chiếu mã băm **SHA-256** (dấu vân tay nội dung file) nên đổi tên vẫn bị phát hiện. Tiến trình hệ thống như `explorer.exe` chỉ được miễn kiểm tra nếu đường dẫn thực nằm trong `C:\Windows`, nên giả danh ở thư mục khác vẫn bị chặn.
4. **Hỏi: Nếu trẻ bật DNS-over-HTTPS (DoH) trong Chrome/Firefox hoặc đổi DNS sang `8.8.8.8` thì sao?**
   - *Đáp:* Nhóm kết hợp 3 lớp: (1) Tài khoản trẻ không phải Administrator nên không đổi được DNS card mạng; script còn chặn tường lửa cổng 53/853 tới máy chủ khác; (2) Chặn phân giải 22 điểm cuối DoH phổ biến và trả `NXDOMAIN` cho tên miền canary `use-application-dns.net` của Firefox; (3) Đặt chính sách Registry tắt DoH cho Chrome/Edge/Firefox. Đồng thời nhóm cũng nêu thẳng giới hạn: nếu trẻ tự dựng máy chủ DoH riêng hoặc dùng VPN mã hóa qua cổng 443 thì tầng DNS không chặn tuyệt đối được (đã phân tích rõ ở mục M3).
5. **Hỏi: Làm sao đảm bảo bộ lọc không vi phạm quyền riêng tư của trẻ?**
   - *Đáp:* Code không đọc nội dung trang web, không lưu URL đầy đủ. Hàm `registrable_domain` cắt bỏ hết tên miền con chỉ giữ tên miền cấp hai (ví dụ `tiktok.com`), và sự kiện phát ra bị kiểm tra tự động chỉ có đúng 7 trường của lược đồ F3.
