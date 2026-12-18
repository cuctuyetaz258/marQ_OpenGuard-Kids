# Cài và chạy bộ lọc OpenGuard Kids (phần TV2) trên Windows 10/11

> Phạm vi: DNS proxy + kiểm soát ứng dụng (`agent/filters`). Phần Windows Service và tray của TV1 sẽ bọc bộ lọc này; khi TV1 xong, mục "Chạy" ở dưới được thay bằng lệnh cài service.
> **Chưa chạy thử trên Windows sạch.** Các bước dưới đây viết từ mã nguồn và script trong repo. Người thử cài lần đầu hãy ghi lại bước nào lỗi để sửa tài liệu.

## 1. Yêu cầu
- Windows 10/11 x64, PowerShell, quyền Administrator (cổng 53 và đổi DNS cần quyền này).
- Python 3.11 trở lên, có `pip`. (Dùng Python từ python.org, tick "Add python.exe to PATH".)
- Git, hoặc giải nén bản nộp vào một thư mục, ví dụ `C:\OpenGuard-Kids`.

## 2. Cài thư viện
Mở PowerShell trong thư mục dự án:

```powershell
cd C:\OpenGuard-Kids
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r agent\requirements.txt      # pywin32, psutil
pip install pytest                          # chỉ để chạy kiểm thử
```

## 3. Kiểm tra nhanh trước khi bật (không đổi hệ thống)
```powershell
python -m pytest tests -q                   # kỳ vọng: 30 passed
```
Chạy bộ lọc trên cổng phụ, không đụng cấu hình DNS của máy:

```powershell
python -m agent.filters --port 15353 --no-apps
# cửa sổ PowerShell thứ hai:
python tests\network\dns_query.py tiktok.com --port 15353      # kỳ vọng 0.0.0.0 (bị chặn)
python tests\network\dns_query.py hcmus.edu.vn --port 15353    # kỳ vọng IP thật
```

## 4. Bật bộ lọc thật (cổng 53, Administrator)
1. Mở PowerShell bằng "Run as administrator".
2. Bật chuyển DNS sang `127.0.0.1` (script lưu DNS gốc vào `C:\ProgramData\OpenGuardKids` để khôi phục sau):
   ```powershell
   powershell -ExecutionPolicy Bypass -File agent\scripts\dns_enable.ps1 -BlockOutbound53 -DisableBrowserDoH
   ```
   - `-BlockOutbound53`: thêm luật tường lửa chặn cổng 53/853 tới mọi máy chủ, trừ DNS upstream đã lưu.
   - `-DisableBrowserDoH`: đặt chính sách tắt DNS-over-HTTPS cho Chrome, Edge, Firefox (mở lại trình duyệt để áp dụng).
3. Chạy bộ lọc:
   ```powershell
   python -m agent.filters
   ```
   Giữ cửa sổ này mở (Ctrl+C để dừng). Windows hiện thông báo của tường lửa lần đầu thì cho phép.

## 5. Kiểm chứng
```powershell
nslookup tiktok.com                # kỳ vọng 0.0.0.0
nslookup www.google.com            # kỳ vọng CNAME forcesafesearch.google.com
nslookup hcmus.edu.vn              # kỳ vọng IP thật
python tests\network\eval_filter.py --live     # bộ 50 miền chặn + 20 miền giáo dục
```
Kết quả đã đo của nhóm: 50/50 chặn đúng, 0/20 chặn nhầm (xem `tests/evidence/filter_eval_live.md`).

## 6. Tắt và khôi phục
```powershell
# Ctrl+C ở cửa sổ đang chạy bộ lọc, rồi (Administrator):
powershell -ExecutionPolicy Bypass -File agent\scripts\dns_disable.ps1
```
Script khôi phục DNS gốc từng card mạng, gỡ luật tường lửa nhóm `OpenGuardKids` và gỡ chính sách DoH. **Làm bước này trước khi gỡ dự án**, nếu không máy sẽ mất DNS vì `127.0.0.1` không còn ai trả lời.

## 7. Lỗi thường gặp
| Hiện tượng | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| `PermissionError` hoặc không bind được cổng 53 | Chưa chạy bằng Administrator, hoặc cổng 53 đang bị chiếm (ví dụ ICS/Hyper-V/WSL) | `netstat -ano \| findstr :53`, tắt tiến trình chiếm cổng hoặc dùng `--port` khác để thử |
| Mất mạng sau khi bật `dns_enable.ps1` | Bộ lọc chưa chạy | Chạy `python -m agent.filters`, hoặc chạy `dns_disable.ps1` |
| Duyệt web chậm lần đầu | DNS upstream của nhà mạng chậm (đã đo p95 ~264 ms) | Chạy lại, hoặc đổi upstream bằng `--upstream` |
| Chrome vẫn vào được trang bị chặn | DoH chưa tắt hoặc trình duyệt chưa mở lại | Mở lại trình duyệt, vào `chrome://policy` kiểm tra `DnsOverHttpsMode = off` |
| Vẫn vào được một trang bị chặn bằng cách khác | VPN, proxy trình duyệt hoặc truy cập thẳng IP | Đây là giới hạn đã nêu ở mục M3 của phụ lục |

## 8. Việc còn phải xác nhận khi thử trên máy sạch
- [ ] `pip install -r agent\requirements.txt` chạy được trên Python bản cài mới.
- [ ] `python -m agent.filters` tự tìm đúng đường dẫn dữ liệu (`agent/filters/data`) khi chạy từ thư mục dự án.
- [ ] Tổng thời gian từ máy sạch đến lúc `nslookup tiktok.com` ra `0.0.0.0` (đề yêu cầu cài trong 15 phút).
