# Mô hình mối đe dọa — OpenGuard Kids

> Phụ trách tổng hợp: TV2. Phạm vi: agent trên máy trẻ (service, tray, bộ lọc DNS, kiểm soát ứng dụng, bộ đệm cục bộ), máy chủ FastAPI, dashboard phụ huynh và kênh truyền giữa chúng.
> Cột **Kết quả kiểm tra** cập nhật ngày 26/12/2026, sau khi nghiệm thu bản đã cài đặt trên Windows 11.

## 1. Tài sản cần bảo vệ và tác nhân

| Tài sản | Vì sao quan trọng |
| --- | --- |
| Chính sách (luật) của phụ huynh | Nếu bị sửa, trẻ vượt được giới hạn hoặc bị chặn sai. |
| Sự kiện sử dụng của trẻ | Dữ liệu cá nhân của trẻ em (Nghị định 13/2023), chỉ phụ huynh và chính trẻ được xem. |
| Token thiết bị, mật khẩu phụ huynh | Lộ ra thì người khác điều khiển được máy trẻ hoặc đọc dữ liệu. |
| Tính sẵn sàng của danh sách miễn chặn | Trẻ phải luôn liên hệ được Tổng đài 111, trường học, cứu hộ. |

| Tác nhân | Khả năng giả định |
| --- | --- |
| **Chính trẻ** (người dùng chuẩn, không phải Administrator) | Biết dùng Google, đổi cài đặt trình duyệt, cài VPN/tiện ích, đổi tên tệp, tắt tiến trình bằng Task Manager. |
| Người lớn lạm dụng (stalkerware) | Có quyền Administrator trên máy của *người lớn khác*, muốn cài agent để theo dõi lén. |
| Kẻ tấn công trên mạng LAN | Nghe lén / giả mạo gói tin giữa agent và server. |
| Phụ huynh của gia đình khác | Có tài khoản hợp lệ trên server, thử đọc dữ liệu không phải của mình (IDOR). |

## 2. Bảng STRIDE

| # | Thành phần | Mối đe dọa | Nhóm STRIDE | Biện pháp | Kết quả kiểm tra |
| --- | --- | --- | --- | --- | --- |
| T1 | Bộ lọc DNS | **Trẻ** đổi DNS của card mạng sang 8.8.8.8 để đi vòng bộ lọc. | Tampering / Elevation | Tài khoản trẻ không thuộc Administrators nên không đổi được cài đặt card mạng; `dns_enable.ps1 -BlockOutbound53` chặn cổng 53/853 tới mọi địa chỉ trừ upstream của agent. | Đạt một phần: chặn được ứng dụng tự hỏi 8.8.8.8 (xem M3); trẻ biết IP upstream vẫn dùng được nhưng nhận cùng kết quả đã lọc ở tầng ứng dụng không có — ghi nhận là rủi ro chấp nhận. |
| T2 | Bộ lọc DNS | **Trẻ** bật DNS-over-HTTPS trong Chrome/Firefox, truy vấn đi trong HTTPS nên proxy không thấy. | Tampering | Chặn phân giải 22 điểm cuối DoH phổ biến; trả NXDOMAIN cho `use-application-dns.net` (Firefox tự tắt DoH); đặt chính sách trình duyệt `DnsOverHttpsMode=off` (Chrome/Edge) và khóa DoH Firefox. | `test_doh_endpoints_and_canary` đạt. DoH tới máy chủ tự dựng/không có trong danh sách: **không chặn được** — giới hạn đã nêu trong M3. |
| T3 | Kiểm soát ứng dụng | **Trẻ** đổi tên `game.exe` thành `notepad.exe` / `explorer.exe` để lách luật theo tên. | Spoofing | Đối chiếu SHA-256 của tệp thực thi; danh sách tiến trình hệ thống chỉ được bảo vệ khi tệp nằm trong `%SystemRoot%`. | `test_renamed_executable_is_detected_and_terminated` và `test_system_process_protected_only_inside_windows_folder` đạt. |
| T4 | Agent service | **Trẻ** kết thúc tiến trình agent bằng Task Manager hoặc `taskkill`. | Denial of Service | Service chạy bằng LocalSystem — người dùng chuẩn không có quyền kết thúc; Recovery Options của SCM tự khởi động lại; mất khay thì service mở lại khay, không mở được mới dừng, để không giám sát lén. | Đạt một phần: trẻ không tắt được service (Access is denied); service bị tắt đột ngột tự chạy lại sau 6,3–6,7 giây. Trẻ tắt ứng dụng khay thì khay tự mở lại sau 3,2–4,4 giây. **Còn hở:** chương trình tắt khay liên tục quá 15 giây làm service dừng (M3, mục 3.2.7). |
| T5 | Bộ đệm cục bộ / chính sách | **Trẻ** sửa tệp chính sách hoặc SQLite cục bộ để nới hạn mức, gỡ miền khỏi danh sách chặn. | Tampering | Thư mục `ProgramData\OpenGuardKids` đặt ACL chỉ SYSTEM/Administrators được ghi (script `dns_enable.ps1`); chính sách có `version` + HMAC, agent từ chối bản bị sửa. | Đạt: Standard User không đọc được `private`, không ghi được `ProgramData\OpenGuardKids` và `Program Files`. Bản lưu bị sửa thì dùng mặc định an toàn: `test_tampered_cached_policy_falls_back_to_the_default`. |
| T6 | Đồng hồ hệ thống | **Trẻ** lùi đồng hồ Windows 3 giờ để có thêm giờ chơi. | Tampering | Bộ đếm dùng đồng hồ đơn điệu (`time.monotonic`), đối chiếu giờ server mỗi heartbeat, ghi sự kiện khi lệch > ngưỡng. Bộ chống spam thông báo của TV2 cũng dùng đồng hồ đơn điệu. | Đạt: lùi 3 giờ, quota không tăng, server ghi `clock_skew` (M6, mục 6.2). Standard User không đổi được đồng hồ. |
| T7 | Toàn hệ thống | **Lạm dụng làm stalkerware**: người lớn cài agent lên máy của vợ/chồng/đồng nghiệp để theo dõi lén. | Information Disclosure (với nạn nhân) | Không có chế độ ẩn: biểu tượng khay luôn hiện, nếu không hiện được thì agent tự dừng; thông báo khi khởi động; chỉ thu siêu dữ liệu (không URL đầy đủ, không tiêu đề cửa sổ, không phím gõ, không ảnh màn hình); quy trình ghép cần đồng ý rõ ràng; README nêu phạm vi sử dụng hợp pháp. | Đạt: mất khay mà không mở lại được trong 15 giây thì service tự dừng (`test_closed_tray_is_reopened_before_the_service_gives_up`); không hiện được biểu tượng thì ứng dụng dừng (`test_icon_that_never_shows_still_fails`). Lược đồ sự kiện TV2 phát ra chỉ 7 trường (kiểm thử `EVENT_FIELDS`). |
| T8 | Kênh agent ↔ server | Kẻ trên LAN giả làm server, đẩy chính sách giả hoặc đọc sự kiện. | Spoofing / Information Disclosure | TLS 1.2+, agent ghim chứng chỉ (certificate pinning); chính sách có HMAC; token truy cập 15 phút gắn device_id. | Đạt: `test_enroll_sync_request_and_pin`, `test_pinned_websocket_command`. |
| T9 | Server API | Phụ huynh gia đình A đổi `child_id` trong URL để xem báo cáo gia đình B (IDOR). | Information Disclosure / Elevation | Kiểm tra quyền sở hữu ở server với mọi API (so `parent_id` của trẻ với phiên), không chỉ ẩn nút. | Đạt: `test_access_control_and_csrf`, `test_other_parent_cannot_answer`. |
| T10 | Dashboard | Dò mật khẩu phụ huynh. | Spoofing | scrypt, tối thiểu 10 ký tự, khóa 15 phút sau 5 lần sai, rate limit theo IP. | Đạt: `test_login_lockout`. |
| T11 | Bộ lọc DNS | Đầu độc DNS (cache poisoning) — kẻ trên mạng gửi trả lời giả tới proxy. | Spoofing | Proxy chỉ nhận gói trả lời có đúng ID của câu hỏi, mỗi truy vấn dùng socket mới với cổng nguồn ngẫu nhiên do hệ điều hành cấp; proxy không có bộ nhớ đệm nên không bị "nhiễm" lâu dài. | Đạt (mã `_ask_udp`). Chưa hỗ trợ DNSSEC — rủi ro chấp nhận trong phạm vi đồ án. |
| T12 | Bộ lọc DNS | Gói DNS dị dạng (con trỏ nén vòng lặp) làm treo/đứng proxy → mất mạng. | Denial of Service | Giới hạn 20 bước nhảy con trỏ, kiểm tra độ dài trước khi đọc, trả FORMERR cho gói hỏng; mỗi truy vấn chạy trong luồng riêng. | `test_canary_nxdomain_and_malformed_packet` đạt. |
| T13 | Danh sách miễn chặn | Phụ huynh (vô tình hoặc cố ý) chặn Tổng đài 111 / trường học. | Denial of Service (an toàn trẻ) | Danh sách miễn chặn nằm trong mã agent, được xét **trước** mọi luật của phụ huynh. | `test_exempt_list_cannot_be_overridden_by_parent` đạt. |
| T14 | Truy cập trực tiếp bằng IP | Trẻ gõ thẳng địa chỉ IP của trang bị chặn, không cần DNS. | Tampering | DNS proxy không thấy được; giảm thiểu bằng SafeSearch, chặn ứng dụng VPN/proxy theo SHA-256; nâng cấp tương lai: bộ lọc WFP theo IP. | Giới hạn đã nêu trong M3. |

## 3. Checklist ASVS (OWASP ASVS 4.0, mức 1 — các mục liên quan)

| Yêu cầu | Thành phần áp dụng | Bằng chứng | Trạng thái |
| --- | --- | --- | --- |
| V2.1.1 Mật khẩu ≥ 10 ký tự (theo đề) | Server – auth | `server/security.py`, `password_hash` từ chối mật khẩu ngắn hơn 10 ký tự | Đạt |
| V2.4.1 Băm mật khẩu bằng hàm chậm (Argon2id/scrypt) | Server – auth | scrypt, muối ngẫu nhiên: `test_password_hash_uses_random_salt` | Đạt |
| V2.2.1 Chống dò mật khẩu (khóa tạm, rate limit) | Server – auth | `test_login_lockout` | Đạt |
| V3.4.1–3 Cookie HttpOnly, Secure, SameSite | Dashboard | `server/routes/auth.py`: đủ ba thuộc tính, hạn 12 giờ | Đạt |
| V4.2.1 Chống IDOR, kiểm tra quyền ở tầng dữ liệu | Server – reports, policy | `test_access_control_and_csrf`, `test_other_parent_cannot_answer` | Đạt |
| V5.1.3 Kiểm tra dữ liệu đầu vào | Bộ lọc DNS (gói tin), chính sách | `dns_message.read_name` giới hạn con trỏ; `FilterPolicy.from_dict` bỏ giá trị lạ | Đạt |
| V7.1.1 Không ghi dữ liệu nhạy cảm vào log | Agent – sự kiện | Sự kiện chỉ 7 trường, `subject` là tên miền cấp hai | Đạt |
| V8.3.4 Tối thiểu dữ liệu cá nhân | Toàn hệ thống | PRIVACY.md, lược đồ F3 | Đạt (phần TV2) |
| V9.1.1 TLS cho mọi kết nối | Agent ↔ server | Thử kết nối thật: TLS 1.1 bị từ chối, 1.2 và 1.3 được nhận; agent ghim chứng chỉ | Đạt |
| V10.3.2 Toàn vẹn cấu hình tải về (HMAC/chữ ký) | Chính sách | `test_pair_policy_and_signature`, `test_tampering` | Đạt |
| V14.2.1 Phụ thuộc cập nhật, tối thiểu | Agent – bộ lọc | Bộ lọc DNS chỉ dùng thư viện chuẩn Python; app_control cần `psutil` | Đạt |
