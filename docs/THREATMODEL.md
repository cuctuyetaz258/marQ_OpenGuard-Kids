# Mô hình mối đe dọa — OpenGuard Kids

> Phạm vi: agent trên máy trẻ (service, tray, bộ lọc DNS, kiểm soát ứng dụng, bộ đệm cục bộ), máy chủ FastAPI, dashboard phụ huynh và kênh truyền giữa chúng.
> Cột **Kết quả kiểm tra** cập nhật ngày 29/12/2026, theo kết quả nghiệm thu bản đã cài đặt trên Windows 11 (26–29/12). **Đạt**: đã thử và có bằng chứng. **Đạt một phần**: còn hở, có nêu chỗ hở. **Chưa thử**: chỉ là dự đoán.
> Mã M3, M5, M6 chỉ các mục trong [BaoCaoKyThuatMang.pdf](BaoCaoKyThuatMang.pdf). Tệp ảnh và số đo nằm trong `tests/evidence/`.

## 1. Tài sản cần bảo vệ và tác nhân

| Tài sản | Vì sao quan trọng |
| --- | --- |
| Chính sách (luật) của phụ huynh | Nếu bị sửa, trẻ vượt được giới hạn hoặc bị chặn sai. |
| Sự kiện sử dụng của trẻ | Dữ liệu cá nhân của trẻ em (Nghị định 13/2023), chỉ phụ huynh và chính trẻ được xem. |
| Token thiết bị, mật khẩu phụ huynh | Lộ ra thì người khác điều khiển được máy trẻ hoặc đọc dữ liệu. |
| Nhật ký thay đổi luật | Cho biết ai đổi gì, lúc nào; mất thì không đối chứng được giữa phụ huynh và trẻ. |
| Khóa `master.key`, tệp CSDL của server | Lộ cả hai thì đọc được dữ liệu và ký được luật giả. |
| Tính sẵn sàng của danh sách miễn chặn | Trẻ phải luôn liên hệ được Tổng đài 111, trường học, cứu hộ. |

| Tác nhân | Khả năng giả định |
| --- | --- |
| **Chính trẻ** (người dùng chuẩn, không phải Administrator) | Biết dùng Google, đổi cài đặt trình duyệt, cài VPN/tiện ích, đổi tên tệp, tắt tiến trình bằng Task Manager. |
| Người lớn lạm dụng (stalkerware) | Có quyền Administrator trên máy của *người lớn khác*, muốn cài agent để theo dõi lén. |
| Kẻ tấn công trên mạng LAN | Nghe lén / giả mạo gói tin giữa agent và server. |
| Phụ huynh của gia đình khác | Có tài khoản hợp lệ trên server, thử đọc dữ liệu không phải của mình (IDOR). |
| Người lấy được tệp của máy chạy server | Chép được CSDL hoặc bản sao lưu, không biết mật khẩu phụ huynh. |

## 2. Bảng STRIDE

Hai kịch bản đề bắt buộc: **chính trẻ là người tấn công** (T1–T6, T14–T17) và **sản phẩm bị lạm dụng để theo dõi người lớn** (T7).

| # | Thành phần | Mối đe dọa | Nhóm STRIDE | Biện pháp | Kết quả kiểm tra |
| --- | --- | --- | --- | --- | --- |
| T1 | Bộ lọc DNS | **Trẻ** đổi DNS của card mạng sang 8.8.8.8 để đi vòng bộ lọc. | Tampering / Elevation of Privilege | Tài khoản trẻ không thuộc Administrators nên không đổi được cài đặt card mạng; `dns_enable.ps1 -BlockOutbound53` chặn cổng 53/853 tới mọi địa chỉ trừ DNS gốc mà bộ lọc dùng. | Đạt một phần: Standard User bị từ chối khi đổi DNS; hỏi 8.8.8.8, 1.1.1.1, 9.9.9.9 đều không được (M3, mục 3.2.1). **Còn hở:** chương trình hỏi thẳng DNS gốc của nhà mạng vẫn nhận IP thật; chấp nhận rủi ro. |
| T2 | Bộ lọc DNS | **Trẻ** bật DNS-over-HTTPS trong Chrome/Firefox, truy vấn đi trong HTTPS nên proxy không thấy. | Tampering | Chặn phân giải 22 máy chủ DoH/DoT phổ biến; trả NXDOMAIN cho `use-application-dns.net` (Firefox tự tắt DoH); `dns_enable.ps1 -DisableBrowserDoH` khóa cài đặt DoH của Chrome, Edge, Firefox. | Đạt một phần: trình duyệt bị khóa (M3, mục 3.2.2), `test_doh_endpoints_and_canary` đạt. **Còn hở:** chương trình gọi DoH bằng địa chỉ IP, hoặc máy chủ DoH ngoài danh sách. |
| T3 | Kiểm soát ứng dụng | **Trẻ** đổi tên `game.exe` thành `notepad.exe` / `explorer.exe` để lách luật theo tên. | Spoofing | Đối chiếu SHA-256, tên gốc ghi trong tệp và chữ ký số; danh sách tiến trình hệ thống chỉ được bảo vệ khi tệp nằm trong `%SystemRoot%`. | Đạt: đóng 10/10 lần, trung bình 0,40 giây (M3, mục 3.2.6); `test_renamed_executable_is_detected_and_terminated`, `test_system_process_protected_only_inside_windows_folder`. Người sửa được cả tên gốc trong tệp và làm đổi mã băm vẫn có thể lách. |
| T4 | Agent service | **Trẻ** kết thúc tiến trình agent bằng Task Manager hoặc `taskkill`. | Denial of Service | Service chạy bằng LocalSystem — người dùng chuẩn không có quyền kết thúc; Recovery Options của SCM tự khởi động lại; mất khay thì service mở lại khay, không mở được mới dừng, để không giám sát lén. | Đạt một phần: trẻ không tắt được service (Access is denied); service bị tắt đột ngột tự chạy lại sau 6,3–6,7 giây. Trẻ tắt ứng dụng khay thì khay tự mở lại sau 3,2–4,4 giây. Service đã dừng được bật lại khi trẻ mở khóa màn hình (`f5_service_restart_20261229.png`). **Còn hở:** chương trình tắt khay liên tục quá 15 giây làm service dừng (M3, mục 3.2.7). |
| T5 | Bộ đệm cục bộ / chính sách | **Trẻ** sửa tệp chính sách hoặc SQLite cục bộ để nới hạn mức, gỡ miền khỏi danh sách chặn. | Tampering | Thư mục `ProgramData\OpenGuardKids` đặt ACL chỉ SYSTEM/Administrators được ghi (`install.ps1`), thư mục con `private` trẻ không đọc được; khóa thiết bị bảo vệ bằng DPAPI; chính sách có `version` + HMAC, agent từ chối bản bị sửa. | Đạt: Standard User không đọc được `private`, không ghi được `ProgramData\OpenGuardKids` và `Program Files`. Bản lưu bị sửa thì dùng mặc định an toàn: `test_tampered_cached_policy_falls_back_to_the_default`. |
| T6 | Đồng hồ hệ thống | **Trẻ** lùi đồng hồ Windows 3 giờ để có thêm giờ chơi. | Tampering | Bộ đếm dùng đồng hồ đơn điệu (`time.monotonic`), đối chiếu giờ server mỗi heartbeat, ghi nhật ký khi lệch quá 120 giây. Bộ chống lặp thông báo cũng dùng đồng hồ đơn điệu. | Đạt: lùi 3 giờ, quota không tăng, server ghi `clock_skew` (M6, mục 6.2). Standard User không đổi được đồng hồ. |
| T7 | Toàn hệ thống | **Lạm dụng làm stalkerware**: người lớn cài agent lên máy của vợ/chồng/đồng nghiệp để theo dõi lén. | Information Disclosure (với nạn nhân) | Không có chế độ ẩn: biểu tượng khay luôn hiện, nếu không hiện được thì agent tự dừng; thông báo khi khởi động; chỉ thu siêu dữ liệu (không URL đầy đủ, không tiêu đề cửa sổ, không phím gõ, không ảnh màn hình); cài đặt cần quyền quản trị và mã ghép; README có mục "Phạm vi sử dụng hợp pháp". | Đạt: mất khay mà không mở lại được trong 15 giây thì service tự dừng (`test_closed_tray_is_reopened_before_the_service_gives_up`); không hiện được biểu tượng thì ứng dụng dừng (`test_icon_that_never_shows_still_fails`). Sự kiện chỉ có 7 trường, server từ chối trường lạ và URL đầy đủ (`test_report_privacy_idempotency_and_child_view`). **Giới hạn:** phần mềm không tự biết người dùng máy là trẻ hay người lớn; chỉ bảo đảm người đó luôn thấy mình đang được ghi nhận. |
| T8 | Kênh agent ↔ server | Kẻ trên LAN giả làm server, đẩy chính sách giả hoặc đọc sự kiện. | Spoofing / Information Disclosure | TLS 1.2+, agent ghim chứng chỉ (certificate pinning); chính sách có HMAC; token truy cập 15 phút gắn device_id. | Đạt: `test_enroll_sync_request_and_pin`, `test_pinned_websocket_command`. |
| T9 | Server API | Phụ huynh gia đình A đổi `child_id` trong URL để xem báo cáo gia đình B (IDOR). | Information Disclosure / Elevation of Privilege | Kiểm tra quyền sở hữu ở server với mọi API (so `parent_id` của trẻ với phiên), không chỉ ẩn nút. | Đạt: `test_access_control_and_csrf`, `test_other_parent_cannot_answer`. |
| T10 | Dashboard | Dò mật khẩu phụ huynh. | Spoofing | scrypt, tối thiểu 10 ký tự, khóa 15 phút sau 5 lần sai (theo tài khoản và theo IP), giới hạn 180 yêu cầu/phút mỗi IP. Chưa có xác thực hai yếu tố (TOTP). | Đạt: `test_login_lockout`. |
| T11 | Bộ lọc DNS | Đầu độc DNS (cache poisoning) — kẻ trên mạng gửi trả lời giả tới proxy. | Spoofing | Proxy chỉ nhận gói trả lời có đúng ID của câu hỏi, mỗi truy vấn dùng socket mới với cổng nguồn ngẫu nhiên do hệ điều hành cấp; proxy không có bộ nhớ đệm nên không bị "nhiễm" lâu dài. | Đạt (mã `_ask_udp`). Chưa hỗ trợ DNSSEC — rủi ro chấp nhận trong phạm vi đồ án. |
| T12 | Bộ lọc DNS | Gói DNS dị dạng (con trỏ nén vòng lặp) làm treo/đứng proxy → mất mạng. | Denial of Service | Giới hạn 20 bước nhảy con trỏ, kiểm tra độ dài trước khi đọc, trả FORMERR cho gói hỏng; mỗi truy vấn chạy trong luồng riêng. | `test_canary_nxdomain_and_malformed_packet` đạt. |
| T13 | Danh sách miễn chặn | Phụ huynh (vô tình hoặc cố ý) chặn Tổng đài 111 / trường học. | Denial of Service (an toàn trẻ) | Danh sách miễn chặn nằm trong mã agent, được xét **trước** mọi luật của phụ huynh. | `test_exempt_list_cannot_be_overridden_by_parent` đạt. |
| T14 | Truy cập trực tiếp bằng IP | Trẻ gõ thẳng địa chỉ IP của trang bị chặn, không cần DNS. | Tampering | DNS proxy không thấy được; phụ huynh có thể chặn cả ứng dụng. Hướng nâng cấp: lọc theo IP bằng Windows Filtering Platform. | **Bị vượt:** ứng dụng có sẵn IP tải được trang (HTTP 200); trình duyệt thường báo lỗi chứng chỉ (M3, mục 3.2.5). Chấp nhận rủi ro. |
| T15 | Bộ lọc DNS | **Trẻ** cài VPN để đưa toàn bộ lưu lượng vào đường hầm mã hóa. | Tampering | Chặn 29 tên miền tải VPN và proxy web; đóng 13 tiến trình VPN theo tên tệp, tên gốc và chữ ký số. | Đạt với Cloudflare WARP, kể cả khi đổi tên (M3, mục 3.2.4). **Còn hở:** VPN ngoài danh sách; ngắt VPN có thể đưa DNS về nhà mạng (lỗi 4, chưa sửa). |
| T16 | Agent service | **Trẻ** tự gỡ phần mềm. | Tampering / Elevation of Privilege | Gỡ cần quyền quản trị và mật khẩu phụ huynh, server kiểm tra đúng máy, đúng phụ huynh; sai 5 lần thì khóa 15 phút. | Đạt: sai mật khẩu thì giữ nguyên, đúng thì gỡ và ghi nhật ký (`f5_uninstall_wrong_pw_20261229.png`, `f5_uninstall_ok_20261229.png`); `test_wrong_password_changes_nothing_then_locks`, `test_other_account_cannot_uninstall`. |
| T17 | Agent service | **Trẻ** khởi động vào Safe Mode hoặc hệ điều hành khác từ USB, khi đó agent không chạy. | Denial of Service | Phần mềm không ngăn được ở tầng BIOS; khuyên phụ huynh đặt mật khẩu BIOS và tắt khởi động từ USB. | **Chưa thử** vì phải khởi động lại máy đang đo. Dự đoán trẻ vượt được (M3, mục 3.2.7). |
| T18 | Luật và lệnh | Người đổi luật hoặc gửi lệnh khóa máy phủ nhận việc mình đã làm. | Repudiation | Mỗi thay đổi ghi người thực hiện, thời điểm, IP, giá trị cũ và mới; trẻ xem được cùng nhật ký nhưng không kèm IP. | Đạt: `ph_lich_su_tat_ca.png`, `test_child_sees_rule_changes_without_ip`. **Giới hạn:** nhật ký giữ 90 ngày; không chống được người có quyền sửa trực tiếp tệp CSDL. |
| T19 | CSDL server | Người khác chép được tệp CSDL hoặc bản sao lưu. | Information Disclosure | Mật khẩu băm scrypt; token phiên, token thiết bị và mã ghép chỉ lưu bản băm; khóa thiết bị mã hóa AES-GCM; dữ liệu giữ 90 ngày. | Đạt một phần: `test_password_hash_uses_random_salt`. **Còn hở:** biệt danh trẻ và sự kiện chưa mã hóa; `master.key` nằm trên cùng máy, nên phải bảo vệ thư mục `.lab-tls`. |
| T20 | Dashboard qua Wi-Fi | Khi bật `-Lan`, người cùng mạng mở được trang đăng nhập, hoặc giả làm server vì trình duyệt đã quen bỏ qua cảnh báo chứng chỉ tự ký. | Spoofing / Information Disclosure | Mặc định server chỉ nghe `127.0.0.1`; `-Lan` phải bật bằng tay, luật tường lửa trong README chỉ cho `LocalSubnet`; vẫn dùng TLS và khóa đăng nhập như T10. | Đạt một phần: `test_login_lockout`. **Còn hở:** trình duyệt điện thoại không ghim chứng chỉ, nên chỉ bật ở mạng tin cậy. |

### Rủi ro còn lại

| Rủi ro | Mối đe dọa | Xử lý |
| --- | --- | --- |
| Kết nối thẳng bằng IP, DoH bằng IP, hỏi thẳng DNS nhà mạng | T1, T2, T14 | Chấp nhận trong phạm vi đồ án; hướng nâng cấp là lọc bằng WFP |
| VPN ngoài danh sách, DNS đổi sau khi ngắt VPN | T15 | Cập nhật danh sách; cần theo dõi cấu hình DNS và tự đặt lại |
| Tắt khay liên tục quá 15 giây làm service dừng | T4 | Chấp nhận: không giám sát khi trẻ không thấy biểu tượng |
| Safe Mode, khởi động từ USB | T17 | Phụ huynh khóa BIOS |
| CSDL chưa mã hóa toàn bộ, khóa nằm cùng máy | T19 | Giới hạn người vào máy chạy server; triển khai thật cần tách nơi giữ khóa |
| Chứng chỉ tự ký khi dùng điện thoại | T20 | Chỉ dùng ở mạng tin cậy; triển khai thật cần chứng chỉ hợp lệ |

## 3. Checklist ASVS

Theo OWASP ASVS 4.0.3, chọn các mục liên quan tới đồ án. Đa số ở mức 1; V2.4.1 thuộc mức 2 nhưng đề bắt buộc.

| Yêu cầu | Thành phần áp dụng | Bằng chứng | Trạng thái |
| --- | --- | --- | --- |
| V2.1.1 Độ dài mật khẩu tối thiểu | Server – auth | `password_hash` từ chối mật khẩu dưới 10 ký tự | Đạt theo đề (10 ký tự); ASVS khuyến nghị 12 |
| V2.2.1 Chống dò mật khẩu tự động | Server – auth | `test_login_lockout` | Đạt |
| V2.4.1 Băm mật khẩu bằng hàm chậm, có muối | Server – auth | scrypt, muối ngẫu nhiên: `test_password_hash_uses_random_salt` | Đạt |
| V3.3.1 Đăng xuất hủy phiên phía server | Server – auth | `/auth/logout` xóa phiên trong CSDL; `test_access_control_and_csrf` | Đạt |
| V3.4.1–V3.4.3 Cookie Secure, HttpOnly, SameSite | Dashboard | `server/routes/auth.py`: đủ ba thuộc tính, hạn 12 giờ | Đạt |
| V4.2.1 Chống IDOR | Server – API | `test_access_control_and_csrf`, `test_other_parent_cannot_answer`, `test_csv_report_is_private_to_the_family` | Đạt |
| V4.2.2 Chống CSRF | Server – API ghi dữ liệu | Kiểm tra `X-CSRF-Token`: `test_access_control_and_csrf` | Đạt |
| V5.1.3 Kiểm tra dữ liệu đầu vào | Bộ lọc DNS, API | `test_canary_nxdomain_and_malformed_packet`, `test_private_or_empty_subject_is_still_rejected` | Đạt |
| V5.3.3 Chống XSS | Dashboard | `app.js` hiển thị dữ liệu bằng `textContent`, không dùng `innerHTML` | Đạt (đọc mã) |
| V5.3.4 Truy vấn CSDL có tham số | Server | `server/models.py` và `server/routes/`: giá trị luôn truyền qua `?` | Đạt (đọc mã) |
| V7.1.1, V7.1.2 Không ghi bí mật và dữ liệu nhạy cảm vào nhật ký | Sự kiện, nhật ký | Sự kiện chỉ 7 trường, tên miền cấp hai; `test_right_password_revokes_and_is_logged` kiểm tra nhật ký không chứa mật khẩu | Đạt |
| V8.3.2 Người dùng xóa, xuất được dữ liệu | Server, agent | `test_erase_generation_and_revocation`, `test_week_report_can_be_exported_as_csv` | Đạt |
| V8.3.4 Xác định dữ liệu nhạy cảm và có chính sách xử lý | Toàn hệ thống | [PRIVACY.md](PRIVACY.md) | Đạt |
| V9.1.1 TLS cho mọi kết nối | Agent ↔ server, dashboard | Thử kết nối thật: TLS 1.1 bị từ chối, 1.2 và 1.3 được nhận; agent ghim chứng chỉ | Đạt |
| V10.3.2 Bảo vệ tính toàn vẹn | Luật và lệnh gửi xuống agent | HMAC-SHA256: `test_pair_policy_and_signature`, `test_tampering`. Bộ cài chưa có chữ ký số | Đạt một phần |
| V14.2.1 Thư viện được cập nhật | Agent, server | Ít thư viện; bộ lọc DNS chỉ dùng thư viện chuẩn của Python. Chưa quét lỗ hổng thư viện | Đạt một phần |
| V14.4.4, V14.4.7 `nosniff`, chống nhúng trang | Server | Đặt `X-Content-Type-Options` và `X-Frame-Options` cho mọi phản hồi | Đạt |
| V14.4.3, V14.4.5 CSP và HSTS | Server | Chưa đặt hai header này | Chưa đạt |
