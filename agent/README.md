# Windows Agent · TV1

Agent gồm dịch vụ Windows và biểu tượng khay trong phiên của trẻ. Dịch vụ quản lý luật, quota và SQLite. Tray hiển thị tác giả, lý do, báo cáo và gửi yêu cầu. Khi vắng tray quá 5 giây sau lần kết nối đầu tiên, dịch vụ dừng. Khi khởi động, dịch vụ dành tối đa 30 giây để tray kết nối.

## Chạy kiểm thử từ thư mục gốc

```powershell
python -m pip install -r agent/requirements.txt
python -m unittest discover -s tests/unit -p test_member1.py -v
python -m pip install cryptography
python -m unittest discover -s tests/integration -p test_agent_tls.py -v
```

## Ghép thiết bị trong phòng lab

Cần Python x64 từ 3.11 có Tk, các gói trong `agent/requirements.txt` (pywin32, pystray, pillow...), một tài khoản Windows standard cho trẻ, và server thực hiện giao thức bên dưới. Đặt mã dịch vụ và Python ở vị trí chỉ administrator được ghi, ví dụ dưới Program Files. Đường dẫn mạng và chứng chỉ dưới đây là ví dụ. Dùng chứng chỉ máy chủ ở dạng PEM, một chứng chỉ trong file, đúng tên máy chủ.

### Cài bằng một lệnh

Đặt dự án ở đường dẫn không dấu, ví dụ `C:\OpenGuardKids`. Chép `server.pem` (do `server.lab_tls` tạo trên máy chủ) vào `.lab-tls\`. Mở PowerShell bằng "Run as administrator" tại thư mục gốc:

```powershell
powershell -ExecutionPolicy Bypass -File agent\scripts\install.ps1 -Server https://localhost:8443 -ChildAccount "$env:COMPUTERNAME\Child"
```

Script cài thư viện, tạo thư mục dữ liệu, hỏi mã ghép 8 ký tự, cài service, tạo lối tắt Start Menu và mở biểu tượng khay mỗi khi trẻ đăng nhập. Script không đổi DNS của Windows. Sau đó mở "OpenGuard Kids" trong tài khoản của trẻ, rồi chạy `Start-Service OpenGuardKids` ở cửa sổ quản trị.

### Gỡ cài đặt

```powershell
powershell -ExecutionPolicy Bypass -File agent\scripts\uninstall.ps1
```

Phải nhập tài khoản và mật khẩu phụ huynh. Server kiểm tra mật khẩu (sai 5 lần thì khóa 15 phút), thu hồi thiết bị và ghi "Gỡ OpenGuard Kids khỏi máy của trẻ" vào nhật ký. Sai mật khẩu hoặc không gặp được server thì máy không bị thay đổi gì. Mật khẩu không được lưu trên máy của trẻ.

Đây là quy trình gỡ hợp pháp, không phải cơ chế chống gỡ: người có quyền Administrator vẫn dừng và gỡ service được bằng công cụ của Windows. Vì vậy tài khoản của trẻ phải là tài khoản standard. Nếu server không còn dữ liệu của máy này, gỡ tay bằng bốn lệnh: `agent\scripts\dns_disable.ps1` (nếu đã bật DNS toàn máy), `python agent/service.py stop`, `python agent/service.py remove`, `Unregister-ScheduledTask -TaskName OpenGuardKidsVisibleTray`.

### Cài từng bước (khi cần tìm lỗi)

Trong PowerShell quản trị, ở bản đầu tiên trên máy sạch, sửa tên tài khoản và đường dẫn PEM cho đúng máy thử:

```powershell
$childAccount = "$env:COMPUTERNAME\Child"
$agentData = Join-Path $env:ProgramData OpenGuardKids
New-Item -Type Directory -Force -Path $agentData | Out-Null   # có thể đã có sẵn từ script DNS của TV2
icacls $agentData /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' "${childAccount}:(OI)(CI)RX"
if ($LASTEXITCODE) { throw 'ACL failed' }
$agentPrivate = New-Item -Type Directory -Force -Path (Join-Path $agentData private)
icacls $agentPrivate.FullName /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F'
if ($LASTEXITCODE) { throw 'Private ACL failed' }
Copy-Item .\.lab-tls\server.pem $agentPrivate.FullName   # tệp do server.lab_tls tạo
python agent/enroll.py https://localhost:8443   # đổi thành địa chỉ server của nhóm
python agent/service.py install
```

Đăng nhập phiên của trẻ và chạy `python agent/tray.py`. Từ cửa sổ quản trị chạy `python agent/service.py start`. Tray tiếp tục kết nối trong khi chờ dịch vụ. Khi đóng cửa sổ bằng nút X, biểu tượng còn ở khay. Nhấp biểu tượng để mở lại. Nếu không hiện được biểu tượng, tray tự thoát và service tự dừng. Cổng DNS mặc định là 15353, vì UDP 5353 bị mDNS của Windows giữ (WinError 10013). Windows tự xử lý màn hình khóa và việc đăng nhập lại. Lệnh unlock gỡ yêu cầu khóa của phụ huynh. Hạn mức và lịch vẫn áp dụng. Để gỡ dịch vụ, dùng `python agent/service.py stop` rồi `python agent/service.py remove`.

## Giao thức đề xuất để tích hợp với TV3

| Điểm kết nối | Dữ liệu agent sử dụng |
| --- | --- |
| POST /enroll | Mã 8 ký tự và fingerprint. Phản hồi gồm device_id, child_id, refresh_token và hmac_key dạng hex. |
| POST /auth/refresh | Gửi device_id và refresh_token. Nhận access_token, expires_in tính bằng giây, tùy chọn refresh_token mới. |
| POST /heartbeat | Gửi device_id, policy_version, used_seconds, status. Nhận policy_version, server_time (Unix giây), commands và child_view. Dữ liệu child_view lấy cùng nguồn báo cáo của dashboard, gồm summary dạng chuỗi, responses và history dạng danh sách chuỗi. |
| GET /policy | Trả envelope gồm policy và signature. policy gồm id, version, author, reason, weekday_minutes, weekend_minutes, slots và expires_at (Unix giây). slots gồm 7 chuỗi 48 ký tự 0/1 theo giờ địa phương, bắt đầu từ thứ Hai. |
| POST /events và /requests | Body gồm items, mỗi mục chứa id và data. Agent gửi Idempotency-Key và chỉ xóa mục khi accepted_ids có đúng id. Server phải ghi id và dữ liệu trong cùng giao dịch. |
| WSS /commands | Sau khi kiểm tra chứng chỉ, frame đầu mang access_token. Server gửi id và type (lock, unlock, add_15 hoặc erase). Agent trả ack chứa id sau khi ghi thay đổi. |

Chữ ký là HMAC-SHA256 dạng hex trên JSON UTF-8 của policy, sắp khóa, giữ nguyên Unicode, dùng dấu phẩy và hai chấm liền. TV2 gọi `Agent.report_block(kind, subject, author, reason)` từ bộ lọc trong cùng tiến trình. Giao diện đọc lý do và tác giả ở lần cập nhật kế tiếp.

**Quyết định cần nhóm xác nhận.** Khi luật hết hạn, agent hiển thị thông báo và cho phép sử dụng máy. Máy chủ chọn expires_at. Đồng hồ quota dùng monotonic trong phiên, đối chiếu giờ server theo heartbeat và lưu mốc giờ trong SQLite để hạn chế lùi giờ khi khởi động lại. Khi giờ hệ thống lệch quá 120 giây so với mốc tham chiếu, agent ghi độ lệch vào cache và log.

## Nghiệm thu và quay demo

| Mục | Thao tác và bằng chứng cần giữ |
| --- | --- |
| M4 | Lấy PID của service và tray. Chạy `python agent/measure.py idle.csv idle SERVICE_PID TRAY_PID` khi rảnh và lặp lại với `peak.csv peak` khi xử lý sự kiện. Mỗi lần thu 30 mẫu mỗi tiến trình. |
| M5 | Khi ngắt mạng và khi dừng server, kiểm tra quota tiếp tục chạy. Tạo yêu cầu rồi nối lại, đối chiếu đúng một bản ghi. Khởi động lại service, đối chiếu quota và hàng đợi đã lưu. Ghi thời điểm, kết quả thực tế và thời gian phục hồi từng ca. |
| M6 | Dùng đồng hồ bấm tay độc lập trong một giờ hoạt động, so chênh lệch với used_seconds. Thử khóa, idle trên 5 phút và lùi đồng hồ 3 giờ riêng. Ghi sai số, mục tiêu tối đa 30 giây/giờ. |
| Video | Quay biểu tượng khay, lý do chặn do TV2 trả về, cảnh báo quota, ân hạn và thao tác xin thêm giờ. Ghép cảnh phụ huynh duyệt từ TV3 với cảnh nhận phản hồi của trẻ. Tổng video nhóm 5–7 phút. |

Các phép đo trên máy trẻ, tích hợp TV2/TV3 và video cần bản triển khai của nhóm cùng một phiên Windows tương tác trên máy thử.


## TV1 + TV2 integration

See root README and docs/PROTOCOL.md for implemented contract. Enrollment accepts --enable-filters --dns-port 15353 and --lab-username COMPUTER\Child. Use --enable-app-enforcement only on an isolated consenting test account. New enrollment stores identity in device.dpapi protected by machine DPAPI and private ACL.

### Optional visible-tray start on logon (VM only)

After enrollment, register the tray for the designated standard lab account using agent/scripts/register_tray.ps1, providing the installed Python executable and agent folder. The tray is not hidden. Service remains manually started and stops if the tray is missing. Remove the task using Unregister-ScheduledTask -TaskName OpenGuardKidsVisibleTray when uninstalling. Do not run the script on a real child account before acceptance testing.
