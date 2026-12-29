# OpenGuard Kids

Đồ án Mạng máy tính HCMUS: giới hạn thời gian sử dụng Windows, lọc ứng dụng/tên miền và minh bạch quy tắc với trẻ. Bản tích hợp dành cho **máy/ tài khoản thử nghiệm được đồng ý**, không dùng dữ liệu thật của trẻ em.

> **Video demo:** [25TNT1 - HCMUS - Đồ án Mạng máy tính](https://www.youtube.com/watch?v=_vqtxAW02Lg)

| Thành viên | Phần phụ trách |
|---|---|
| Huỳnh Giang Nhật Khang (25122009) | `dashboard/`, `server/`, `agent/tray.py`: trang phụ huynh, API, giao diện trẻ, tài liệu quyền riêng tư |
| Dương Huệ Mẫn (25122010) | `agent/filters/`: DNS proxy cục bộ, danh mục phân loại, chặn ứng dụng, chống vượt rào, mô hình đe dọa |
| Nguyễn Thị Ánh Tuyết (25122048) | `agent/`: Windows Service, tính giờ, hạn mức, đồng bộ, chống chỉnh giờ, phân quyền, script cài/gỡ |

## Phạm vi sử dụng hợp pháp

- Chỉ cài trên máy do phụ huynh hoặc người giám hộ quản lý, cho trẻ mình chăm sóc, và nói trước cho trẻ biết.
- Không cài lên máy của người lớn khác (vợ, chồng, đồng nghiệp...) để theo dõi họ.
- Phần mềm không có chế độ ẩn: biểu tượng khay luôn hiện khi đang ghi nhận; không hiện được thì tự dừng.
- Không ghi phím gõ, ảnh màn hình, nội dung tin nhắn hay địa chỉ trang đầy đủ. Xem [Quyền riêng tư](docs/PRIVACY.md).

## Cấu trúc sản phẩm nộp

| Thư mục / tệp | Nội dung |
|---|---|
| [`agent/`](agent/README.md) | Mã nguồn Windows Service, ứng dụng khay, bộ lọc DNS/ứng dụng, `requirements.txt`, script cài/gỡ |
| [`server/`](server/migrations/README.md) | Máy chủ FastAPI + SQLAlchemy (SQLite WAL), migration, `seed.py` tạo tài khoản mẫu |
| [`dashboard/`](dashboard/parent/README.md) | Giao diện web phụ huynh (dùng được trên điện thoại qua `-Lan`) và màn hình minh bạch cho trẻ |
| [`tests/`](tests/) | 148 unit test + 61 kịch bản tích hợp, kịch bản đo mạng và bằng chứng (`tests/evidence/`) |
| [`docs/BaoCao.docx`](docs/BaoCao.docx) | Báo cáo chính của đồ án (29 trang), gồm phân công và tự đánh giá |
| [`docs/BaoCaoKyThuatMang.pdf`](docs/BaoCaoKyThuatMang.pdf) | Phụ lục kỹ thuật hệ thống và mạng M1–M6 |
| [`docs/PRIVACY.md`](docs/PRIVACY.md) | Bảng dữ liệu – mục đích – thời hạn – người xem (kèm bản cho trẻ [`docs/PRIVACY_CHILD.md`](docs/PRIVACY_CHILD.md)) |
| [`docs/THREATMODEL.md`](docs/THREATMODEL.md) | Phân tích 20 mối đe dọa STRIDE và checklist ASVS |
| [`docs/AI_USAGE.md`](docs/AI_USAGE.md) | Khai báo sử dụng công cụ AI và cách kiểm chứng |
| [`demo/`](demo/README.md) | Video demo [25TNT1 - HCMUS - Đồ án Mạng máy tính](https://www.youtube.com/watch?v=_vqtxAW02Lg), kịch bản demo và công cụ chạy thử không cần cài đặt |
| `README.md` | Hướng dẫn cài đặt trong 15 phút trên Windows sạch và tài khoản demo |

## Cài đặt từng bước (Windows 10/11, mục tiêu ≤ 15 phút)

Mặc định Server và Agent chạy trên cùng một máy thử nghiệm Windows 10/11 (64-bit).

### Yêu cầu trước khi cài
- **Hệ điều hành:** Windows 10 hoặc Windows 11 (x64) có kết nối Internet để tải thư viện Python lần đầu.
- **Python:** Cài [Python 3.11 trở lên](https://www.python.org/downloads/) bản x64. Trong trình cài đặt Python, **bắt buộc tích chọn**:
  - **Add python.exe to PATH**
  - **Install Python for all users** (hoặc đảm bảo `python` chạy được từ PowerShell quản trị)
- **Tài khoản Windows:**
  - 1 tài khoản **Administrator** (tài khoản phụ huynh/quản trị dùng để bật server và chạy trình cài).
  - 1 tài khoản cục bộ **Standard User** dành cho trẻ (ví dụ `Child` hoặc `ChildLab`). Nếu chưa có, trình cài đặt sẽ hỏi để tạo mới giúp bạn.

---

### Bước 1 — Tải mã nguồn
- Tải dự án (**Code → Download ZIP**) rồi giải nén (hoặc `git clone`), ví dụ vào `C:\OpenGuardKids-Src` hoặc thư mục dự án trên ổ đĩa.
- Tránh giải nén vào thư mục chỉ một tài khoản đọc được nếu cần truy cập chéo khi kiểm thử.

### Bước 2 — Khởi động Server & tạo dữ liệu mẫu trên trang phụ huynh
1. Mở thư mục dự án bằng tài khoản **Administrator**, bấm đúp **`1_BAT_SERVER.bat`**.
   - Nếu Windows hiện *"Windows protected your PC"*, chọn **More info → Run anyway**.
2. Ở lần chạy đầu tiên, cửa sổ sẽ tự tạo môi trường ảo `.venv`, sinh chứng chỉ TLS cục bộ trong `.lab-tls/` và chạy `server/seed.py` để tạo tài khoản phụ huynh demo:
   - **Tài khoản demo mặc định:** bấm `Enter` để dùng tên đăng nhập **`parent`** (hoặc tự đặt tên không dấu bất kỳ, ví dụ `me_lan`).
   - **Mật khẩu demo:** nhập mật khẩu từ **10 ký tự trở lên** (ví dụ `OpenGuardDemo2026!`; khi gõ sẽ ẩn ký tự). Hệ thống **không hardcode mật khẩu** trong mã nguồn và lưu bằng băm `scrypt` theo yêu cầu bảo mật F5.
   - Nếu cần tạo thêm tài khoản phụ huynh bằng dòng lệnh:
     ```powershell
     .\.venv\Scripts\python.exe -m server.seed parent
     ```
3. Trình duyệt tự mở **`https://localhost:8443`** (cảnh báo chứng chỉ tự ký → chọn **Advanced / Tiếp tục**). **Giữ nguyên cửa sổ server mở** trong suốt quá trình cài và sử dụng.
4. Đăng nhập trang phụ huynh, tạo hồ sơ thử nghiệm:
   - Nhập tên giả cho trẻ (ví dụ `BeAn`) → bấm **Thêm trẻ**.
   - Trong mục **Quy tắc sử dụng**, chọn hạn mức mẫu (ví dụ `0 giờ 3 phút` để thử khóa nhanh hoặc `2 giờ` để dùng thường), chọn khung giờ, nhập lý do → bấm **Lưu quy tắc**.
   - Bấm **`+ Ghép thiết bị`** để lấy **mã ghép 8 ký tự** (mã có hiệu lực trong 10 phút, dùng một lần).

### Bước 3 — Cài đặt Agent cho tài khoản của trẻ

> **Quan trọng:** Người chạy trình cài phải dùng quyền **Administrator**, còn tài khoản Windows của trẻ **bắt buộc là Standard User đang hoạt động**. Trình cài đặt sẽ **tự động từ chối và dừng lại** nếu phát hiện tài khoản trẻ thuộc nhóm `Administrators` hoặc không xác minh được quyền.

Chọn **đúng 1 trong 3 chế độ** dưới đây (nếu đã cài chế độ này mà muốn đổi sang chế độ khác thì phải chạy mục **Gỡ cài đặt** trước):

1. **Chế độ mặc định (an toàn cho máy thử nghiệm — khuyên dùng khi demo nhanh):**
   - Bấm đúp **`2_CAI_MAY_TRE.bat`** và chọn **Yes** khi Windows hỏi quyền quản trị (UAC).
   - Chế độ này dùng DNS cục bộ cổng `15353`, **không thay đổi DNS của Windows** và chỉ mô phỏng chặn ứng dụng; bộ đếm thời gian, cảnh báo và khóa màn hình Windows vẫn hoạt động thật.
2. **Chế độ bật thêm đóng ứng dụng bị chặn:**
   - Mở PowerShell bằng **Run as administrator** tại thư mục dự án và chạy:
     ```powershell
     powershell -NoProfile -ExecutionPolicy Bypass -File agent\scripts\install.ps1 -EnableAppEnforcement
     ```
3. **Chế độ bật đủ cả lọc DNS toàn máy (cổng 53) và chặn ứng dụng thật (chỉ dùng trên máy lab cô lập):**
   - **Không** chạy `2_CAI_MAY_TRE.bat`. Làm theo [docs/HUONG_DAN_CAI_BO_LOC.md](docs/HUONG_DAN_CAI_BO_LOC.md) từ bước 1 (cài với `-DnsPort 53 -EnableAppEnforcement` và bật `dns_enable.ps1`; đọc trước cách hoàn tác `dns_disable.ps1`).

Trong quá trình chạy trình cài đặt:
- Nhập tên tài khoản Windows của trẻ (ví dụ `Child`, hoặc nhập `C` để trình cài tạo mới tài khoản Standard User và đặt mật khẩu Windows cho trẻ).
- Khi tới bước **`3/5. Ghép với tài khoản phụ huynh`**, nhập **mã ghép 8 ký tự** vừa tạo ở Bước 2 rồi nhấn Enter *(mã tự ẩn khi gõ)*.
- Đợi trình cài hoàn tất các bước `1/5` → `5/5` và hiện thông báo **`XONG`** màu xanh.

### Bước 4 — Kiểm tra sau khi cài đặt
1. Nhấn `Ctrl + Alt + Delete` → **Switch user** → đăng nhập tài khoản Windows của trẻ.
2. Kiểm tra góc dưới bên phải thanh tác vụ (khay hệ thống `∧`) có biểu tượng **OpenGuard Kids**.
3. Mở cửa sổ **OpenGuard Kids**: kiểm tra thời gian còn lại, nút **Ứng dụng ghi nhận gì?** (hộp thoại minh bạch 8 dòng) và mục **Quy tắc và yêu cầu**.
4. Quay lại trang phụ huynh `https://localhost:8443` (tải lại bằng `F5`): xác nhận thiết bị của trẻ hiển thị **`Đang kết nối`**.

Thư mục `.lab-tls` (khóa) và `openguard.sqlite` (dữ liệu) là dữ liệu cục bộ, không được đưa lên Git.

## Dùng trên điện thoại

Phụ huynh mở trang quản lý bằng trình duyệt điện thoại, không cần cài thêm. Điện thoại và máy chạy server phải cùng một Wi-Fi.

1. Mở cổng `8443` cho máy cùng mạng, chỉ làm một lần, trong PowerShell quản trị:

   ```powershell
   New-NetFirewallRule -DisplayName "OpenGuardKids Dashboard LAN" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8443 -RemoteAddress LocalSubnet
   ```

2. Đóng cửa sổ server đang chạy, rồi mở PowerShell tại thư mục dự án:

   ```powershell
   .\1_BAT_SERVER.bat -Lan
   ```

3. Trên điện thoại, mở địa chỉ `https://...:8443` hiện trong cửa sổ đó và chọn tiếp tục khi trình duyệt cảnh báo chứng chỉ.

Không dùng nữa thì đóng cổng, trong PowerShell quản trị:

```powershell
Remove-NetFirewallRule -DisplayName "OpenGuardKids Dashboard LAN"
```

Chỉ bật ở mạng tin cậy. Ngoài mạng này (ví dụ dùng 4G) thì không vào được.

## Gỡ cài đặt

Giữ cửa sổ server đang chạy, mở **PowerShell bằng `Run as administrator`** tại thư mục dự án rồi chạy:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File agent\scripts\uninstall.ps1
```

Nhập đúng **tài khoản và mật khẩu phụ huynh** (sai mật khẩu sẽ bị từ chối và giữ nguyên trạng thái giám sát; đúng mật khẩu sẽ ghi nhận vào nhật ký `audit` trên server, trả lại DNS nếu đã bật bộ lọc, gỡ Windows Service, xóa 2 tác vụ tự khởi chạy và dọn thư mục cài đặt).

> **Lưu ý:** Nếu phiên Windows của trẻ đang đăng nhập lúc gỡ, Windows có thể báo `WARNING: Chưa xóa hết C:\Program Files\OpenGuardKids` do tiến trình khay còn giữ khóa tệp. Khi đó hãy đăng xuất phiên trẻ (hoặc khởi động lại máy) rồi xóa thư mục này trước khi cài lại.

## Lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| `"Windows protected your PC"` | Chọn **More info** → **Run anyway** |
| Báo *"Tài khoản của trẻ thuộc nhóm Administrators"* | Chọn hoặc tạo tài khoản cục bộ loại **Standard User** (không có quyền quản trị) |
| Mã ghép sai hoặc hết hạn | Bấm **+ Ghép thiết bị** trên trang phụ huynh để lấy mã 8 ký tự mới (hạn 10 phút) |
| Không kết nối được `localhost:8443` | Kiểm tra cửa sổ `1_BAT_SERVER.bat` còn đang chạy |
| Báo *"Máy này đã cài rồi"* | Chạy `agent\scripts\uninstall.ps1` để gỡ sạch trước khi cài lại |
| Báo *"Đã nhập sai quá nhiều lần. Hãy thử lại sau 15 phút"* | Cơ chế chống đoán mật khẩu (khóa tạm 15 phút sau 5 lần nhập sai) |
| Bị dừng ở bước `4/5` sau khi đã ghép máy | Xem mục khôi phục bằng `-Resume` trong [agent/README.md](agent/README.md) |
| Trẻ đã đăng nhập sẵn trước lúc cài và chưa thấy khay | Khóa màn hình (`Win + L`) rồi mở khóa lại phiên trẻ hoặc đăng nhập lại để tác vụ `OpenGuardKidsVisibleTray` kích hoạt |

## Chạy thử không cần cài vào Windows

Làm bước 1–3, rồi mở PowerShell tại thư mục dự án và nhập mã ghép:

```powershell
.\.venv\Scripts\python.exe demo/lab_agent.py --server https://localhost:8443 --cert .lab-tls/server.pem
```

## Kiểm thử

Bộ kiểm thử gồm **148 unit test** và **61 test tích hợp** (vượt yêu cầu tối thiểu 15 unit test và 5 kịch bản tích hợp). Ảnh chụp kết quả chạy kèm tại [`tests/evidence/nghiem_thu/pytest_result.png`](tests/evidence/nghiem_thu/pytest_result.png).

```powershell
.\.venv\Scripts\python.exe -m pip install pytest httpx
```

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

## Tài liệu

- [Đối chiếu với yêu cầu của đề](docs/IMPLEMENTATION_STATUS.md) · [Báo cáo kỹ thuật mạng](docs/BaoCaoKyThuatMang.pdf)
- [Giao thức](docs/PROTOCOL.md) · [Quyền riêng tư](docs/PRIVACY.md) · [Dành cho trẻ](docs/PRIVACY_CHILD.md) · [Mô hình đe dọa](docs/THREATMODEL.md)
- [Agent](agent/README.md) · [Khai báo sử dụng AI](docs/AI_USAGE.md) · [Video demo (YouTube)](https://www.youtube.com/watch?v=_vqtxAW02Lg)
