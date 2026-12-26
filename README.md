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

- Cài [Python 3.11 trở lên](https://www.python.org/downloads/) bản x64: chọn **Add python.exe to PATH**, rồi **Customize installation** → **Install Python for all users** (nếu không, tài khoản của trẻ không mở được ứng dụng). Cài [Git](https://git-scm.com/) (hoặc tải mã nguồn dạng ZIP).
- Mở PowerShell bằng **Run as administrator**, dùng cửa sổ này cho mọi bước. Đường dẫn dự án không được có dấu tiếng Việt.

```powershell
git clone https://github.com/cuctuyetaz258/marQ_OpenGuard-Kids.git C:\OpenGuardKids
cd C:\OpenGuardKids
# Chỉ quản trị viên được sửa mã, vì service chạy bằng quyền SYSTEM
icacls . /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F" "*S-1-5-32-545:(OI)(CI)RX"
# Tài khoản thường để đóng vai trẻ (Windows hỏi mật khẩu cho tài khoản này)
net user Child * /add
```

### Bước 2. Tạo server (chỉ làm một lần)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r server/requirements.txt -r agent/requirements.txt
.\.venv\Scripts\python.exe -m server.lab_tls --host localhost
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))" | Set-Content -Encoding ascii .lab-tls\master.key
$env:OGK_DB = "openguard.sqlite"
.\.venv\Scripts\python.exe -m server.seed parent
```

Lệnh cuối tạo tài khoản phụ huynh tên `parent` và hỏi mật khẩu (từ 10 ký tự). Thư mục `.lab-tls` chứa khóa bí mật và tệp `openguard.sqlite` chứa dữ liệu: cả hai không được đưa lên Git. Mất `master.key` thì không mở lại được dữ liệu cũ.

### Bước 3. Chạy server và tạo mã ghép

Mỗi lần mở lại máy, chạy bốn lệnh này (từ thư mục gốc) và giữ nguyên cửa sổ:

```powershell
$env:OGK_DB = "openguard.sqlite"
$env:OGK_SERVER_HOST = "localhost"
$env:OGK_MASTER_KEY = (Get-Content .lab-tls\master.key).Trim()
.\.venv\Scripts\python.exe -m uvicorn server.main:create_app --factory --host 127.0.0.1 --port 8443 --ssl-certfile .lab-tls/server.pem --ssl-keyfile .lab-tls/server.key
```

Mở <https://localhost:8443>. Trình duyệt cảnh báo vì đây là chứng chỉ tự ký của phòng lab (hạn 14 ngày); chọn tiếp tục. Đăng nhập, thêm một trẻ (tên giả), bấm **+ Ghép thiết bị** để lấy mã 8 ký tự (hạn 10 phút).

### Bước 4. Cài Agent

Mở **cửa sổ PowerShell quản trị thứ hai** tại `C:\OpenGuardKids`:

```powershell
powershell -ExecutionPolicy Bypass -File agent\scripts\install.ps1 -Server https://localhost:8443 -ChildAccount "$env:COMPUTERNAME\Child"
```

Nhập mã ghép khi được hỏi (mã không hiện khi gõ). Có dòng `XONG` là cài được. Sau đó:

1. Đăng nhập vào tài khoản `Child` (dùng **Switch user** để server vẫn chạy). "OpenGuard Kids" tự mở; nếu chưa thấy, mở từ Start Menu.
2. Quay lại cửa sổ quản trị, chạy `Start-Service OpenGuardKids`. Trang phụ huynh hiện thiết bị "Đang kết nối".

Service dừng khi biểu tượng khay không chạy, để trẻ luôn biết máy đang được quản lý. Sau khi khởi động lại máy, cần chạy lại bước 3 và `Start-Service OpenGuardKids`.

Mặc định Agent quản lý thời gian và **chỉ ghi nhận** ứng dụng bị cấm. Hai chức năng sau phải bật riêng:

- Đóng ứng dụng bị cấm của tài khoản trẻ: thêm `-EnableAppEnforcement` vào lệnh cài.
- Lọc web cho toàn máy (đổi DNS của Windows): làm theo [hướng dẫn bộ lọc](docs/HUONG_DAN_CAI_BO_LOC.md), chỉ trên máy ảo hoặc máy lab.

### Gỡ cài đặt

Server phải đang chạy. Trong PowerShell quản trị:

```powershell
powershell -ExecutionPolicy Bypass -File agent\scripts\uninstall.ps1
```

Nhập tài khoản và mật khẩu phụ huynh. Đúng thì script trả lại DNS, gỡ service, xóa dữ liệu trên máy và ghi vào "Lịch sử thay đổi". Sai mật khẩu hoặc không gặp được server thì không gỡ gì. Chi tiết và cách cài từng bước: [agent/README.md](agent/README.md).

### Lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| `Mã ghép sai hoặc đã hết hạn` | Tạo mã mới trên trang phụ huynh rồi chạy lại lệnh cài |
| `Không kết nối được tới https://localhost:8443` | Server ở bước 3 chưa chạy, hoặc cửa sổ đã đóng |
| `Máy này đã cài rồi` | Chạy `uninstall.ps1` trước khi cài lại |
| `Python đang cài riêng cho ...` | Gỡ Python, cài lại với **Install Python for all users**, xóa thư mục `.venv` rồi làm lại bước 2 (giữ nguyên `.lab-tls`, chỉ chạy hai lệnh đầu) |
| Service tự dừng sau khoảng 30 giây | "OpenGuard Kids" chưa mở trong tài khoản của trẻ. Mở rồi chạy lại `Start-Service OpenGuardKids` |
| Trang phụ huynh báo sai mật khẩu nhiều lần | Đợi 15 phút (khóa sau 5 lần sai) |

## Chạy thử bằng Agent mô phỏng (không cài gì vào Windows)

Làm bước 1 đến 3 ở trên để có server và mã ghép. Mở PowerShell thứ hai tại thư mục gốc, chạy Agent mô phỏng:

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
| `server/seed.py`, `server/lab_tls.py` | Tạo tài khoản và TLS localhost |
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
