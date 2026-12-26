# Bật lọc web cho cả máy

Chỉ làm trên máy thử nghiệm: các lệnh này đổi DNS và tường lửa của Windows. Chạy trong PowerShell quản trị, tại thư mục dự án.

1. Cài agent với cổng DNS 53:

   ```powershell
   powershell -ExecutionPolicy Bypass -File agent\scripts\install.ps1 -DnsPort 53 -EnableAppEnforcement
   ```

2. Đăng nhập tài khoản của trẻ để bộ lọc chạy, rồi bật:

   ```powershell
   powershell -ExecutionPolicy Bypass -File agent\scripts\dns_enable.ps1 -BlockOutbound53 -DisableBrowserDoH
   ```

   `-BlockOutbound53` chặn hỏi DNS bên ngoài; `-DisableBrowserDoH` tắt DNS-over-HTTPS của Chrome, Edge, Firefox.

3. Kiểm tra: `nslookup tiktok.com` phải trả `0.0.0.0`, `nslookup hcmus.edu.vn` phải trả IP thật.

Tắt lọc và trả lại DNS ban đầu:

```powershell
powershell -ExecutionPolicy Bypass -File agent\scripts\dns_disable.ps1
```

| Hiện tượng | Cách xử lý |
|---|---|
| Mất mạng sau khi bật | Bộ lọc chưa chạy: đăng nhập tài khoản trẻ, hoặc chạy `dns_disable.ps1` |
| Vẫn vào được trang bị chặn | Mở lại trình duyệt; xem các giới hạn ở mục M3 của báo cáo |
| Cổng 53 bị chiếm | Tắt ICS, Hyper-V hoặc WSL đang giữ cổng này |
