# OpenGuard Kids

Đồ án Mạng máy tính HCMUS: giới hạn thời gian sử dụng Windows, lọc ứng dụng/tên miền và minh bạch quy tắc với trẻ. Bản tích hợp dành cho **máy/ tài khoản thử nghiệm được đồng ý**, không dùng dữ liệu thật của trẻ em.

## Thành phần

| Thành viên | Module | Chức năng |
|---|---|---|
| TV1 | `agent/` | Windows Service, tray, thời gian sử dụng, cache SQLite, HTTPS/WSS |
| TV2 | `agent/filters/` | DNS UDP/TCP, phân nhóm tên miền, SafeSearch, app rule, chống bypass trong lab |
| TV3 | `server/`, `dashboard/parent/` | FastAPI, SQLAlchemy/SQLite, ghép thiết bị, phát luật ký HMAC, báo cáo và điều khiển |
| Cả nhóm | `tests/`, `docs/`, `demo/` | Kiểm thử, báo cáo, hướng dẫn và demo |

## Chạy demo tích hợp an toàn (không đổi DNS hoặc khóa Windows)

Yêu cầu Python 3.11+, PowerShell (Windows). Chạy các lệnh tại thư mục gốc.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r server/requirements.txt -r agent/requirements.txt pytest httpx
.\.venv\Scripts\python.exe -m server.lab_tls --host localhost
$env:OGK_DB = "openguard.sqlite"
$env:OGK_MASTER_KEY = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
$env:OGK_SERVER_HOST = "localhost"
.\.venv\Scripts\python.exe -m server.seed parent
.\.venv\Scripts\python.exe -m uvicorn server.main:create_app --factory --host 127.0.0.1 --port 8443 --ssl-certfile .lab-tls/server.pem --ssl-keyfile .lab-tls/server.key
```

- `server.seed` và server dùng chung CSDL ở `OGK_DB_PATH` (hoặc `OGK_DB`). Mở PowerShell mới thì đặt lại cả ba biến trước khi chạy server.
- Lưu khóa `OGK_MASTER_KEY` riêng an toàn; phải dùng đúng khóa khi mở lại cùng CSDL. Không đưa khóa, file DB hoặc TLS private key lên Git.
- Mở [https://localhost:8443](https://localhost:8443) và xác minh chứng chỉ lab được tạo hiện tại. Chứng chỉ tự ký chỉ dành cho localhost thử nghiệm; không dùng cho production.
- Đăng nhập bằng tài khoản vừa tạo. Thêm trẻ (biệt danh giả), nhấn **Ghép thiết bị**.
- Mở PowerShell thứ hai tại thư mục gốc, chạy Agent mô phỏng:

```powershell
.\.venv\Scripts\python.exe demo/lab_agent.py --server https://localhost:8443 --cert .lab-tls/server.pem
```

Nhập mã ghép từ dashboard. Các lệnh: `status`, `domain example.org`, `more` (xin thêm giờ), `wrong` (báo chặn nhầm), `quit`. Tạo quy tắc chặn tên miền thử nghiệm trên dashboard, gọi lại `domain` sau khi cập nhật. Làm mới dashboard để xem báo cáo, phản hồi yêu cầu và gửi lệnh +15 phút. Demo sử dụng HTTPS/WSS thực, nhưng mô phỏng phiên trẻ, không khóa máy, không sửa mạng.

## Triển khai Agent Windows thực

Xem [agent/README.md](agent/README.md) để tạo thư mục ACL, ghép thiết bị, cài service và mở tray. Chỉ tiến hành trên VM/PC lab có tài khoản standard riêng. Enroll hỗ trợ `--enable-filters --dns-port 15353 --lab-username COMPUTER\Child`; thêm `--enable-app-enforcement` mới đóng ứng dụng thuộc tài khoản lab. DNS port 53 và script đổi DNS/firewall chỉ chạy riêng trên VM theo [hướng dẫn TV2](docs/HUONG_DAN_CAI_BO_LOC.md), không chạy tự động. Khi dừng, thực hiện khôi phục DNS theo hướng dẫn TV2.

## Kiểm thử

```powershell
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
