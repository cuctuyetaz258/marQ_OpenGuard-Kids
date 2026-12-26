# OpenGuard Kids

Đồ án Mạng máy tính HCMUS: giới hạn thời gian sử dụng Windows, lọc ứng dụng/tên miền và minh bạch quy tắc với trẻ. Bản tích hợp dành cho **máy/ tài khoản thử nghiệm được đồng ý**, không dùng dữ liệu thật của trẻ em.

## Thành phần

| Thành viên | Module | Chức năng |
|---|---|---|
| TV1 | `agent/` | Windows Service, tray, thời gian sử dụng, cache SQLite, HTTPS/WSS |
| TV2 | `agent/filters/` | DNS UDP/TCP, phân nhóm tên miền, SafeSearch, app rule, chống bypass trong lab |
| TV3 | `server/`, `dashboard/parent/` | FastAPI, SQLAlchemy/SQLite, ghép thiết bị, phát luật ký HMAC, báo cáo và điều khiển |
| Cả nhóm | `tests/`, `docs/`, `demo/` | Kiểm thử, báo cáo, hướng dẫn và demo |

## Cài đặt trên máy sạch (Windows 10/11)

Hướng dẫn này chạy server và Agent trên **cùng một máy thử nghiệm**. Không dùng trên máy hoặc tài khoản thật của trẻ em.

### Bước 1. Chuẩn bị

1. Cài [Python 3.11 trở lên](https://www.python.org/downloads/) bản x64: chọn **Add python.exe to PATH**, rồi **Customize installation** → **Install Python for all users**.
2. Tải dự án: nút **Code** → **Download ZIP**, rồi giải nén (hoặc `git clone`).

### Bước 2. Bật server

Bấm đúp **`1_BAT_SERVER.bat`**. Lần đầu, đặt mật khẩu cho tài khoản phụ huynh `parent` (từ 10 ký tự). Trang <https://localhost:8443> tự mở; trình duyệt cảnh báo vì đây là chứng chỉ tự ký của phòng lab, chọn tiếp tục.

Đăng nhập, thêm một trẻ (tên giả), bấm **+ Ghép thiết bị** để lấy mã 8 ký tự (hạn 10 phút). Giữ nguyên cửa sổ server.

### Bước 3. Cài cho tài khoản của trẻ

Bấm đúp **`2_CAI_MAY_TRE.bat`**, đồng ý cấp quyền quản trị, rồi nhập tên tài khoản Windows của trẻ (chưa có thì được hỏi tạo mới) và mã ghép. Đợi dòng `XONG`.

### Bước 4. Kiểm tra

Dùng **Switch user** để đăng nhập tài khoản của trẻ. OpenGuard Kids tự mở, biểu tượng nằm ở khay hệ thống, và trang phụ huynh hiện thiết bị "Đang kết nối". Từ lần sau, mỗi khi trẻ đăng nhập ứng dụng tự chạy; chỉ cần bật lại server bằng `1_BAT_SERVER.bat`.

Mặc định Agent quản lý thời gian và **chỉ ghi nhận** ứng dụng bị cấm. Hai chức năng sau phải bật riêng:

- Đóng ứng dụng bị cấm của tài khoản trẻ: cài bằng lệnh `powershell -ExecutionPolicy Bypass -File agent\scripts\install.ps1 -EnableAppEnforcement` (PowerShell quản trị).
- Lọc web cho toàn máy (đổi DNS của Windows): làm theo [hướng dẫn bộ lọc](docs/HUONG_DAN_CAI_BO_LOC.md), chỉ trên máy ảo hoặc máy lab.

### Hai tệp .bat làm gì

Mở bằng Notepad là đọc được. Mỗi tệp chỉ gọi một script PowerShell:

| Tệp | Script | Các việc theo thứ tự |
|---|---|---|
| `1_BAT_SERVER.bat` | [`server/start_server.ps1`](server/start_server.ps1) | Cài thư viện → tạo chứng chỉ TLS và khóa mã hóa → đặt mật khẩu phụ huynh → chạy server. Các lần sau chỉ chạy server |
| `2_CAI_MAY_TRE.bat` | [`agent/scripts/install.ps1`](agent/scripts/install.ps1) | Chép agent vào `Program Files` → tạo thư mục dữ liệu chỉ quản trị viên được ghi → ghép bằng mã → cài service → tạo lối tắt và tự mở khi trẻ đăng nhập |

Thư mục `.lab-tls` chứa khóa bí mật, `openguard.sqlite` chứa dữ liệu; cả hai không được đưa lên Git. Mất `.lab-tls\master.key` thì không mở lại được dữ liệu cũ.

### Gỡ cài đặt

Server phải đang chạy. Trong PowerShell quản trị:

```powershell
powershell -ExecutionPolicy Bypass -File agent\scripts\uninstall.ps1
```

Nhập tài khoản và mật khẩu phụ huynh. Đúng thì script trả lại DNS, gỡ service, xóa dữ liệu trên máy và ghi vào "Lịch sử thay đổi". Sai mật khẩu hoặc không gặp được server thì không gỡ gì. Chi tiết và cách cài từng bước: [agent/README.md](agent/README.md).

### Lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| Windows hiện "Windows protected your PC" | Tệp tải từ mạng nên Windows hỏi lại: **More info** → **Run anyway** |
| `Cần Python 3.11 trở lên` | Cài Python theo bước 1, đóng cửa sổ rồi mở lại tệp `.bat` |
| `Python đang cài riêng cho một tài khoản` | Gỡ Python, cài lại với **Install Python for all users** |
| `Mã ghép sai hoặc đã hết hạn` | Tạo mã mới trên trang phụ huynh rồi nhập lại |
| `Không kết nối được tới https://localhost:8443` | Server chưa chạy. Bấm đúp `1_BAT_SERVER.bat` |
| `Máy này đã cài rồi` | Gỡ cài đặt trước khi cài lại |
| Trang phụ huynh báo thử lại sau 15 phút | Đã nhập sai mật khẩu 5 lần, đợi hết 15 phút |

## Chạy thử bằng Agent mô phỏng (không cài gì vào Windows)

Làm bước 1 và 2 ở trên để có server và mã ghép. Mở PowerShell thứ hai tại thư mục gốc, chạy Agent mô phỏng:

```powershell
.\.venv\Scripts\python.exe demo/lab_agent.py --server https://localhost:8443 --cert .lab-tls/server.pem
```

Nhập mã ghép từ dashboard. Các lệnh: `status`, `domain example.org`, `more` (xin thêm giờ), `wrong` (báo chặn nhầm), `quit`. Tạo quy tắc chặn tên miền thử nghiệm trên dashboard, gọi lại `domain` sau khi cập nhật. Làm mới dashboard để xem báo cáo, phản hồi yêu cầu và gửi lệnh +15 phút. Demo sử dụng HTTPS/WSS thực, nhưng mô phỏng phiên trẻ, không khóa máy, không sửa mạng.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m pip install pytest httpx
.\.venv\Scripts\python.exe -m pytest tests -q
```

Suite có unit test quota, DNS/app rules, kiểm chứng TLS/pin, API integration, E2E Agent + server + DNS decision. Kiểm thử chữ ký Authenticode cần Windows và PowerShell Security module; kiểm thử phần mềm thực tế có thể skip nếu không có điều kiện. Xem [tình trạng tích hợp](docs/IMPLEMENTATION_STATUS.md).

## Cấu trúc thư mục

| Đường dẫn | Nội dung |
|---|---|
| `agent/runtime.py`, `agent/screen_time.py`, `agent/cache.py` | Engine quota, outbox, đồng bộ |
| `agent/service.py`, `agent/tray.py`, `agent/enroll.py`, `agent/device_identity.py` | Windows service, tray, pairing, DPAPI |
| `agent/sync.py`, `agent/filter_runtime.py` | TLS pin, HMAC, TV2 lifecycle và callback |
| `agent/filters/`, `agent/scripts/` | TV2 DNS, app controller, category data, script lab |
| `server/main.py`, `server/models.py`, `server/security.py` | API và WSS, schema migration v1, token/scrypt/AES-GCM |
| `1_BAT_SERVER.bat`, `2_CAI_MAY_TRE.bat` | Bật server; cài Agent cho tài khoản của trẻ |
| `server/seed.py`, `server/lab_tls.py`, `server/start_server.ps1` | Tạo tài khoản và TLS localhost, bật server |
| `server/migrations/` | Hướng dẫn version schema |
| `server/routes/` | Khung phân module từ plan; API hiện tập trung tại main.py |
| `dashboard/parent/` | Giao diện HTML/CSS/JS responsive, dùng cùng origin |
| `dashboard/child/` | Hướng dẫn giao diện trẻ ở tray Windows |
| `tests/unit/`, `tests/integration/` | Unit và các ca tích hợp |
| `tests/evidence/`, `tests/network/`, `tests/fixtures/` | Bằng chứng, phép đo lab và dữ liệu tổng hợp |
| `docs/` | Plan, protocol, quyền riêng tư, threat model, báo cáo |
| `demo/lab_agent.py` | Agent mô phỏng an toàn |

## Tài liệu

- [Plan 3 tuần](docs/PLAN.md) · [Protocol](docs/PROTOCOL.md) · [Tình trạng triển khai](docs/IMPLEMENTATION_STATUS.md)
- [Privacy](docs/PRIVACY.md) · [Dành cho trẻ](docs/PRIVACY_CHILD.md) · [Threat model](docs/THREATMODEL.md) · [AI usage](docs/AI_USAGE.md)
- [Báo cáo kỹ thuật mạng](docs/BaoCaoKyThuatMang.pdf) — phần thực nghiệm TV1/TV3 cần chốt bằng dữ liệu thật.

Chưa phải bản nghiệm thu cuối: cần kiểm tra Windows Service/tray trong VM, đo M4–M6, rà soát an toàn và hoàn thành báo cáo DOCX/video. Không ghi kết quả giả.
