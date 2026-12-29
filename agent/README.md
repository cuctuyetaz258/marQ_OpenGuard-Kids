# Agent trên máy của trẻ

**Service** chạy với quyền SYSTEM để tính giờ, lọc và đồng bộ. **Ứng dụng khay** chạy trong phiên của trẻ để hiện thời gian còn lại, quy tắc, lý do bị chặn và gửi yêu cầu. Trẻ chọn **Hôm nay** hoặc **7 ngày qua** để xem tối đa 10 ứng dụng, 10 tên miền và biểu đồ 7 ngày, 4 tuần. Mục **Quy tắc và yêu cầu** hiện lần chặn gần nhất, các phản hồi và tối đa 20 thay đổi mà máy chủ trả về. Thông báo trùng nội dung trong 30 giây được gộp.

## Cài

Cách thông thường ở [README chính](../README.md). Khi cần tham số, chạy trong PowerShell quản trị:

```powershell
powershell -ExecutionPolicy Bypass -File agent\scripts\install.ps1 -ChildAccount Child -DnsPort 15353 -EnableAppEnforcement
```

Script chép agent và một bản Python riêng vào `C:\Program Files\OpenGuardKids`, trẻ đọc được nhưng không sửa được. Tài khoản của trẻ phải là tài khoản standard. Dùng `-DnsPort 53` nếu sẽ bật lọc web cho cả máy.

Nếu trẻ đã đăng nhập khi cài, trình cài yêu cầu Windows mở khay trong phiên của trẻ. Khi trẻ đăng nhập, mở khóa hoặc nối lại phiên, Windows chạy tác vụ khay và tác vụ bật service. Lần đầu service đợi tối đa 120 giây cho khay kết nối. Sau đó, nếu mất tín hiệu 4 giây, service yêu cầu mở lại khay và thử lại mỗi 5 giây. Quá 15 giây mất tín hiệu thì service tự dừng. Một lần chờ đọc hoặc ghi IPC có giới hạn 2 giây, kể cả khi bắt tay.

### Khôi phục khi bị dừng ở bước 4/5

Nếu Windows đã đăng ký service nhưng không khởi động được, xem **Event Viewer → Windows Logs → Application → Python Service**. Lỗi 1053 kèm lỗi thiếu mô-đun servicemanager có thể xuất hiện khi host pythonservice.exe không tìm thấy thư viện của môi trường ảo. Bộ cài đặt tệp [pythonservice._pth](scripts/pythonservice._pth) cạnh host để khai báo các thư mục của bản Python riêng.

Nếu đã ghép thành công, service đang dừng và chưa có hai tác vụ, có thể tiếp tục bước 4–5 từ repo trong PowerShell quản trị. Giữ nguyên tài khoản và địa chỉ server lúc ghép. Ví dụ cho phiên nghiệm thu TV1 dùng cổng 8444.

~~~powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File agent\scripts\install.ps1 -Resume -ChildAccount ChildLab -Server https://localhost:8444
~~~

Lệnh này giữ bản Python, thông tin ghép máy và cấu hình bộ lọc đã cài. Không cần mã ghép mới. Nếu đã có hai tác vụ và service chỉ dừng sau thời gian chờ khay, hãy đăng nhập đúng tài khoản trẻ và kiểm tra biểu tượng trước khi cân nhắc sửa cài đặt.

## Khi hết giờ

Ngày và lịch theo giờ Việt Nam (UTC+7). Sau khi hết hạn mức, trẻ có 60 giây để lưu bài. Mốc kết thúc được lưu trên máy và vẫn tính khi trẻ ngừng thao tác. Khóa theo lệnh phụ huynh hoặc ngoài lịch có hiệu lực ngay khi Agent xử lý, có xét ngoại lệ gọi điện.

Với Phone Link, Agent cho tối đa 300 giây để quay số khi ứng dụng ở phía trước. Trước khi gọi `LockWorkStation`, khay kiểm tra phiên âm thanh Windows của `YourPhone.exe`, `PhoneExperienceHost.exe` và `YourPhoneAppProxyHost.exe`, kể cả ở nền. Khi tên tiến trình không đủ, khay kiểm tra định danh gói Phone Link của phiên âm thanh đang hoạt động. Khay không lưu định danh này. Sau khi phát hiện phiên hoạt động, khay đợi trạng thái ngừng liên tục ít nhất 3 giây. Nếu không đọc được trạng thái, khay tiếp tục chờ khi đã phát hiện hoạt động hoặc Phone Link đang ở phía trước.

Đây là dấu hiệu gián tiếp. Âm thanh khác của Phone Link có thể làm chậm khóa. Cuộc gọi dùng tiến trình khác hoặc chưa được phát hiện khi thiết bị âm thanh gặp lỗi có thể bị bỏ sót. Khi nghiệm thu, chỉ dùng cuộc gọi thử có đồng ý giữa hai người trong nhóm. Không gọi số cứu hộ để thử.

## Gỡ

```powershell
powershell -ExecutionPolicy Bypass -File agent\scripts\uninstall.ps1
```

Cần đúng mật khẩu phụ huynh và server đang chạy; việc gỡ được ghi vào nhật ký. Nếu server không còn dữ liệu của máy, gỡ tay trong PowerShell quản trị: chạy `agent\scripts\dns_disable.ps1`, `python agent/service.py stop`, `python agent/service.py remove`, xóa hai tác vụ `OpenGuardKids*` trong Task Scheduler, rồi xóa `C:\Program Files\OpenGuardKids` và `C:\ProgramData\OpenGuardKids`.

## Khi mất kết nối

Agent dùng quy tắc đã lưu trong 7 ngày. Hết hạn, hoặc bản lưu bị sửa, thì dùng quy tắc mặc định: 2 giờ ngày thường, 3 giờ cuối tuần, bộ lọc vẫn chạy. Giao thức với server: [PROTOCOL.md](../docs/PROTOCOL.md).
