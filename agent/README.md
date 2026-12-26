# Agent trên máy của trẻ

Agent gồm hai phần: **service** (quyền SYSTEM) tính giờ, lọc và đồng bộ; **ứng dụng khay** (quyền của trẻ) hiện thời gian còn lại, quy tắc, lý do bị chặn và gửi yêu cầu. Khay bị tắt thì service tự mở lại; quá 15 giây không mở lại được thì service tự dừng, để không giám sát mà trẻ không biết.

## Cài

Cách thông thường ở [README chính](../README.md). Khi cần tham số, chạy trong PowerShell quản trị:

```powershell
powershell -ExecutionPolicy Bypass -File agent\scripts\install.ps1 -ChildAccount Child -DnsPort 15353 -EnableAppEnforcement
```

Script chép agent và một bản Python riêng vào `C:\Program Files\OpenGuardKids`, trẻ đọc được nhưng không sửa được. Tài khoản của trẻ phải là tài khoản standard. Dùng `-DnsPort 53` nếu sẽ bật lọc web cho cả máy.

## Gỡ

```powershell
powershell -ExecutionPolicy Bypass -File agent\scripts\uninstall.ps1
```

Cần đúng mật khẩu phụ huynh và server đang chạy; việc gỡ được ghi vào nhật ký. Nếu server không còn dữ liệu của máy, gỡ tay trong PowerShell quản trị: chạy `agent\scripts\dns_disable.ps1`, `python agent/service.py stop`, `python agent/service.py remove`, xóa hai tác vụ `OpenGuardKids*` trong Task Scheduler, rồi xóa `C:\Program Files\OpenGuardKids` và `C:\ProgramData\OpenGuardKids`.

## Khi mất kết nối

Agent dùng quy tắc đã lưu trong 7 ngày. Hết hạn, hoặc bản lưu bị sửa, thì dùng quy tắc mặc định: 2 giờ ngày thường, 3 giờ cuối tuần, bộ lọc vẫn chạy. Giao thức với server: [PROTOCOL.md](../docs/PROTOCOL.md).
