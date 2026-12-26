# OpenGuard Kids

Đồ án Mạng máy tính HCMUS: giới hạn thời gian sử dụng Windows, lọc ứng dụng/tên miền và minh bạch quy tắc với trẻ. Bản tích hợp dành cho **máy/ tài khoản thử nghiệm được đồng ý**, không dùng dữ liệu thật của trẻ em.

| Thành viên | Phần phụ trách |
|---|---|
| TV1 | `agent/`: Windows Service, biểu tượng khay, tính giờ, đồng bộ |
| TV2 | `agent/filters/`: lọc DNS, chặn ứng dụng; báo cáo kỹ thuật mạng |
| TV3 | `server/`, `dashboard/`: máy chủ và trang phụ huynh |

## Cài đặt (Windows 10/11)

Server và Agent chạy trên cùng một máy thử nghiệm.

1. **Chuẩn bị.** Cài [Python 3.11 trở lên](https://www.python.org/downloads/) bản x64, chọn **Add python.exe to PATH** và **Install Python for all users**. Tải dự án (**Code** → **Download ZIP**) rồi giải nén.
2. **Bật server.** Bấm đúp **`1_BAT_SERVER.bat`**. Lần đầu, đặt tên đăng nhập (chữ không dấu, ví dụ `me_lan`) và mật khẩu phụ huynh (từ 10 ký tự). Trang <https://localhost:8443> tự mở; trình duyệt cảnh báo chứng chỉ tự ký thì chọn tiếp tục. Giữ nguyên cửa sổ này.
3. **Lấy mã ghép.** Đăng nhập, thêm một trẻ (tên giả), bấm **+ Ghép thiết bị**. Mã có hạn 10 phút.
4. **Cài cho trẻ.** Bấm đúp **`2_CAI_MAY_TRE.bat`**, đồng ý cấp quyền quản trị, nhập tên tài khoản Windows của trẻ và mã ghép. Đợi dòng `XONG`.
5. **Kiểm tra.** Dùng **Switch user** vào tài khoản của trẻ: OpenGuard Kids tự mở, trang phụ huynh hiện "Đang kết nối".

Hai chức năng phải bật riêng:

- **Đóng ứng dụng bị chặn:** thay bước 4 bằng lệnh sau trong PowerShell quản trị.

  ```powershell
  powershell -ExecutionPolicy Bypass -File agent\scripts\install.ps1 -EnableAppEnforcement
  ```

- **Lọc web cho cả máy:** xem [hướng dẫn bộ lọc](docs/HUONG_DAN_CAI_BO_LOC.md).

Thư mục `.lab-tls` (khóa) và `openguard.sqlite` (dữ liệu) không được đưa lên Git.

## Gỡ cài đặt

Khi server đang chạy, mở PowerShell quản trị rồi nhập tài khoản và mật khẩu phụ huynh:

```powershell
powershell -ExecutionPolicy Bypass -File agent\scripts\uninstall.ps1
```

## Lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| "Windows protected your PC" | **More info** → **Run anyway** |
| Mã ghép sai hoặc hết hạn | Tạo mã mới trên trang phụ huynh |
| Không kết nối được `localhost:8443` | Bấm đúp `1_BAT_SERVER.bat` |
| Máy này đã cài rồi | Gỡ trước khi cài lại |
| Báo thử lại sau 15 phút | Đã nhập sai mật khẩu 5 lần |

## Chạy thử không cần cài vào Windows

Làm bước 1–3, rồi mở PowerShell tại thư mục dự án và nhập mã ghép:

```powershell
.\.venv\Scripts\python.exe demo/lab_agent.py --server https://localhost:8443 --cert .lab-tls/server.pem
```

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m pip install pytest httpx
```

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

## Tài liệu

- [Đối chiếu với yêu cầu của đề](docs/IMPLEMENTATION_STATUS.md) · [Báo cáo kỹ thuật mạng](docs/BaoCaoKyThuatMang.pdf)
- [Giao thức](docs/PROTOCOL.md) · [Quyền riêng tư](docs/PRIVACY.md) · [Dành cho trẻ](docs/PRIVACY_CHILD.md) · [Mô hình đe dọa](docs/THREATMODEL.md)
- [Agent](agent/README.md) · [Khai báo sử dụng AI](docs/AI_USAGE.md)
