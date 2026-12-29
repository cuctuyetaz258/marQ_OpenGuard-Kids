# Kiểm thử lại Agent Windows ngày 27/12/2026

Chạy trong repo gốc, nhánh `fix/nghiem-thu-windows`, trên các thay đổi cục bộ chưa commit từ `5539d99766d9d21e34ff2152e8d9a26d82cc67be`. Máy chạy Windows 11 build 26300, Python 3.13.4 x64, pytest 9.2.0, pywin32 312, pycaw 20260927 và websockets 15.0.1. Dùng môi trường `.venv` của repo. `pip check` không phát hiện xung đột.

## Kết quả

| Phạm vi | Kết quả | Thời gian |
|---|---|---:|
| TV1 và các luồng tích hợp liên quan | 101 qua, 0 lỗi, 1 cảnh báo | 92,22 s |
| Unit và integration toàn dự án, tách riêng ca đóng tiến trình | 178 qua, 1 lỗi, 1 ca tách riêng, 1 cảnh báo | 124,18 s |
| Ca nhận diện ứng dụng đổi tên | Qua khi giới hạn duyệt tiến trình ở PID và đường dẫn của tiến trình thử do test tạo | Chạy riêng |

Hai bộ pytest có các ca trùng nhau. Không cộng hai dòng để tính số test. Cảnh báo đến từ Starlette TestClient dùng httpx. Ca chạy riêng dùng bản sao tạm của PING.EXE gửi tới 127.0.0.1, nhận diện bằng SHA-256 rồi đóng đúng tiến trình con. Không chạy bộ duyệt tiến trình toàn máy trong ca này.

**Lỗi còn lại thuộc TV2.** [test_signer_info_real_warp](../unit/test_filter_apps.py#L274) qua kiểm tra chữ ký nhưng không khớp tên sản phẩm tại dòng 286. WARP trên máy là 2024.6.415.0, ProductName `Cloudflare WARP`. [Danh mục đã nghiệm thu](../../agent/filters/data/vpn_signers.csv) ghi `Cloudflare One Client` cho phiên bản 2026.9.4083.0. Giữ nguyên danh mục và phép kiểm tra.

## Những gì đã kiểm chứng ở TV1

- [Test Windows](../unit/test_windows_agent.py) phân tích cả hai script PowerShell và chạy riêng hàm kiểm tra với tài khoản giả. Hàm cho phép tài khoản thường, từ chối quản trị viên, tài khoản tắt và trường hợp không đọc được nhóm. IPC trên loopback phục hồi sau kết nối im lặng và từ chối sai khóa.
- F1 với hạn mức 3 phút mô phỏng có nhắc 60 giây ở giây 120, hết hạn ở 180 và yêu cầu khóa ở 240 ngay cả khi chuyển sang trạng thái rảnh. Trạng thái đã được tuần tự hóa rồi nạp lại. Ca lùi 3 giờ dùng đồng hồ giả và khởi động lại Agent, giữ hạn mức, ghi đúng một cảnh báo khi trực tuyến.
- [Test phục hồi](../integration/test_sync_recovery.py) kiểm tra mất ACK sau khi server ghi, dữ liệu 89 và 91 ngày, sự kiện quá hạn ngay trước gửi, xóa theo trẻ trên ba thiết bị, phản hồi cũ sau khi xóa, giới hạn 7 trường sự kiện và cộng 900 giây đúng một lần khi sang ngày theo UTC+7.
- NT4 và NT5 dùng dữ liệu giả của 11 ứng dụng và 11 miền. Báo cáo ngày và tuần phía trẻ khớp API phụ huynh. Kiểm tra bổ sung bằng Tk trên cửa sổ ẩn thấy mỗi kỳ có 10 ứng dụng, 10 miền, 7 ngày và 4 tuần. Khay hiển thị đếm ngược lưu bài, lần chặn gần nhất, lý do và người đặt luật.
- NT6 đọc được API trạng thái Core Audio trên Windows ngoài sandbox. Test dùng trạng thái phiên âm thanh giả. Kiểm tra bổ sung cho lệnh khóa, ngoài lịch và hết hạn mức ở giây 0, 3, 305, 311, 315. Khi chuyển cửa sổ và vẫn có âm thanh ở giây 305, cả ba trường hợp đều tiếp tục hoãn. Khi tín hiệu ngừng từ giây 311, cả ba đều cho phép khóa ở giây 315. Chưa gọi điện hay khóa máy thật.

## F4 và M4.4 trên loopback

[90 dòng dữ liệu](wss_loopback_20261227.csv) từ [chương trình đo](../network/measure_agent_commands.py). Chạy FastAPI và Agent với SQLite, tài khoản và chứng chỉ tạm. Đã mở WSS trước khi đo. Mốc 0 đặt ngay trước POST HTTPS của phụ huynh. Đơn vị là giây theo đồng hồ đơn điệu. Phân vị tính theo nearest-rank, tức lấy phần tử thứ 15 và 29 sau khi sắp xếp 30 mẫu tăng dần.

| Lệnh | Đúng kết quả dưới 5 s | p50 áp dụng | p95 áp dụng | p95 thấy ACK | p95 trả cho khay mô phỏng | Chậm nhất tới khay |
|---|---:|---:|---:|---:|---:|---:|
| Khóa | 30/30 | 0,291 | 0,510 | 0,521 | 1,518 | 1,520 |
| Bỏ lệnh khóa | 30/30 | 0,277 | 0,518 | 0,531 | 1,526 | 1,638 |
| Cộng 900 giây | 30/30 | 0,268 | 0,511 | 0,522 | 1,603 | 1,611 |

`verified_s` đo tới lúc Agent đã kiểm tra chữ ký, `applied_s` tới khi ghi xong trạng thái, `ack_observed_s` tới lúc quan sát được ACK trong SQLite máy chủ. `desktop_s` là lúc hàm `Agent.desktop()` trả quyết định đúng ở nhịp mô phỏng 1,5 giây. Mỗi lệnh kế tiếp gửi sau khi quan sát xong lệnh trước nên thời gian tới khay thường gần một nhịp. Không có mẫu timeout. Phép đo không bao gồm trình duyệt, IPC tới khay thật hay thời gian Windows đổi màn hình. Bỏ lệnh khóa chỉ gỡ yêu cầu khóa của Agent, trẻ vẫn cần tự đăng nhập Windows.

## Chạy lại

Mở Windows PowerShell tại thư mục gốc với môi trường đã cài thư viện server, Agent và test. Giữ riêng các lần chạy. Chương trình đo chỉ tạo tệp mới và từ chối ghi đè.

```powershell
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q -ra --tb=short tests/unit/test_member1.py tests/unit/test_acceptance_agent.py tests/unit/test_first_logon.py tests/unit/test_lock_bypass.py tests/unit/test_copy_python.py tests/unit/test_windows_agent.py tests/integration/test_acceptance_sync.py tests/integration/test_agent_tls.py tests/integration/test_requests.py tests/integration/test_sync_recovery.py tests/integration/test_e2e.py
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q -ra --tb=short tests/unit tests/integration --deselect=tests/integration/test_filter_integration.py::test_renamed_executable_is_detected_and_terminated
.\.venv\Scripts\python.exe -B tests/network/measure_agent_commands.py tests/evidence/tv1_wss_loopback_rerun.csv
```

## Còn cần kiểm tra trên máy thử

1. Bấm giờ cài sạch với tài khoản trẻ Standard User, đăng nhập mới, phiên có sẵn, chuyển người dùng, mở khóa và khởi động lại. Ghi mốc khay, IPC, service, DNS và hạn mức khi mất mạng hoặc service gặp lỗi.
2. Thử 3 phút và 60 giây lưu bài bằng đồng hồ độc lập. Đối chiếu thời điểm khóa màn hình thật và lúc khay cập nhật số phút được cộng với lệnh từ dashboard.
3. Thử Phone Link với cuộc gọi thông thường được đồng ý, đổi cửa sổ và chuyển tai nghe qua mốc 300 giây. Trạng thái âm thanh có thể nhận nhầm hoặc bỏ sót cuộc gọi. Không gọi số cứu hộ để thử.

Kết quả này tách riêng với [minh chứng ngày 26/12](nghiem_thu/). Chưa đo lại CPU/RAM, mất mạng hai máy hay độ lệch đồng hồ trong 60 phút trên bản sửa.
