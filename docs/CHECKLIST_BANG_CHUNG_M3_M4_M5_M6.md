# Checklist thu bằng chứng cho M3, M4.4, M5, M6 (phần TV2 tổng hợp)

Tài liệu này là quy trình để **bạn tự chạy trên máy của mình** và lưu kết quả vào `tests/evidence/`. Mọi thử nghiệm chỉ làm trên máy của chính bạn hoặc máy lab của nhóm, không dùng máy người khác và không có trẻ em thật (đúng DANH MỤC CẤM của đề). Tên miền thử chỉ dùng miền trong `tests/fixtures/domains.csv`.

Quy ước tên tệp: `m3_<kỹ-thuật>_<mô-tả>.png|pcap|txt`. Sau khi có tệp, cập nhật cột "Kết quả thử nghiệm thực tế" của dòng tương ứng trong `docs/BaoCaoKyThuatMang.md`, ghi tên tệp bằng chứng.

---

## Phần A. M3 – bằng chứng cho từng kỹ thuật vượt rào

### Chuẩn bị chung
1. Bật bộ lọc theo `HUONG_DAN_CAI_BO_LOC.md`, mục 4 (Administrator).
2. Cài Wireshark (có `tshark`). Liệt kê card mạng: `tshark -D`. Ghi lại số của card Wi-Fi/Ethernet thật và của `Adapter for loopback traffic capture`.
3. Tạo thư mục lưu: `tests\evidence\` (đã có).
4. Mỗi thử nghiệm: **chụp màn hình có hiện ngày giờ** và lưu kèm lệnh đã chạy.

### A1. VPN / Proxy công cộng (M3 dòng 4) – ưu tiên cao nhất
Mục tiêu chứng minh hai điều: (1) VPN làm lệnh chặn DNS mất tác dụng, (2) biện pháp đối phó (chặn app VPN theo tên + SHA-256) hoạt động.

**A1.1 – Đường cơ sở (chưa bật VPN)**
```powershell
nslookup tiktok.com                       # kỳ vọng 0.0.0.0
tshark -i <số card Wi-Fi> -f "udp port 53 or tcp port 853" -a duration:20 -w tests\evidence\m3_vpn_01_baseline.pcap
# trong lúc bắt gói, ở cửa sổ khác chạy lại: nslookup tiktok.com
```
Kỳ vọng: không có gói DNS nào ra card Wi-Fi (bộ lọc trả lời tại chỗ trên loopback).

**A1.2 – Bật VPN**
- Dùng một ứng dụng VPN miễn phí của nhà cung cấp uy tín (ví dụ Cloudflare WARP). Cài trên máy của bạn, **gỡ sau khi thử xong**. Chỉ tải từ trang chính thức của nhà cung cấp.
- Kết nối VPN, rồi:
```powershell
Get-DnsClientServerAddress | Format-Table InterfaceAlias, ServerAddresses > tests\evidence\m3_vpn_02_dns_after_vpn.txt
tshark -i <số card Wi-Fi> -a duration:20 -w tests\evidence\m3_vpn_03_tunnel.pcap
# trong lúc bắt gói: mở trình duyệt, thử vào một miền đang bị chặn (ví dụ trang trong nhóm "social")
```
Ghi lại: (a) có vào được trang bị chặn không, (b) lưu lượng ra card Wi-Fi chỉ còn là một luồng mã hóa tới máy chủ VPN, không còn truy vấn DNS thường. (Giao thức tunnel phụ thuộc ứng dụng; ghi đúng cái bạn quan sát được, đừng viết theo giả định.)
Chụp ảnh `m3_vpn_04_browser_bypass.png`.

**A1.3 – Biện pháp đối phó: chặn app VPN**
```powershell
Get-FileHash "C:\Program Files\<thư mục app VPN>\<file>.exe" -Algorithm SHA256
```
Thêm vào `blocked_apps` của chính sách thử (ví dụ bản sao `agent/filters/data/sample_policy.json`):
```json
{"name": "<file>.exe", "sha256": "<hash vừa lấy>", "label": "Ứng dụng VPN (thử nghiệm)"}
```
Chạy `python -m agent.filters --policy <file chính sách thử>` rồi mở app VPN. Kỳ vọng: tiến trình bị kết thúc và có thông báo lý do. Chụp `m3_vpn_05_app_blocked.png`.
Thử thêm: đổi tên file exe (bản sao) rồi mở, xem còn bị nhận ra nhờ SHA-256 không.

**Cần ghi trung thực trong báo cáo:** nếu VPN đã chạy trước khi bộ lọc khởi động, hoặc app có nhiều tiến trình/bản cập nhật đổi mã băm, biện pháp này có thể không bắt được. Ghi lại kết quả thật, kể cả khi đối phó thất bại; "có nêu rõ giới hạn" cũng là điểm của LO3.

### A2. Đổi DNS thủ công sang 8.8.8.8 (M3 dòng 1, F2 NÊN CÓ)
> Lưu ý hành vi script: `-BlockOutbound53` chặn cổng 53/853 tới **mọi máy chủ trừ DNS upstream đã lưu**. Nếu DNS gốc của máy bạn chính là 8.8.8.8 thì 8.8.8.8 nằm trong danh sách được phép và thử nghiệm sẽ không chặn. Hãy kiểm tra `C:\ProgramData\OpenGuardKids\upstream_dns.txt` trước.

```powershell
Get-Content C:\ProgramData\OpenGuardKids\upstream_dns.txt > tests\evidence\m3_dns_01_upstream_list.txt
Get-NetFirewallRule -Group OpenGuardKids | Format-Table DisplayName, Enabled, Action > tests\evidence\m3_dns_02_firewall_rules.txt
nslookup tiktok.com 8.8.8.8                          # kỳ vọng: timeout nếu 8.8.8.8 không phải upstream
nslookup tiktok.com 1.1.1.1                          # kỳ vọng: timeout (cùng lý do)
Resolve-DnsName tiktok.com -Server 8.8.8.8 -DnsOnly  # lưu kết quả/lỗi
```
Đổi DNS bằng giao diện với tài khoản **Standard User** (không phải Admin): chụp thông báo từ chối của Windows `m3_dns_03_standard_user_denied.png`.
Ghi rõ giới hạn: nếu trẻ hỏi thẳng IP upstream gốc thì firewall cho qua (đã nêu trong báo cáo, kèm bằng chứng bằng lệnh `nslookup tiktok.com <IP upstream>`).

### A3. DoH trong Chrome (F2 NÊN CÓ, M3 dòng 2)
1. **Trước khi áp chính sách** (tạm chạy `dns_disable.ps1` phần DoH, hoặc dùng hồ sơ Chrome sạch): vào `chrome://settings/security`, bật "Use secure DNS", chọn Cloudflare hoặc Google, mở trang bị chặn. Chụp `m3_doh_01_before_policy.png`.
2. **Sau khi áp chính sách** (`dns_enable.ps1 -DisableBrowserDoH`, mở lại Chrome): vào `chrome://policy`, chụp thấy `DnsOverHttpsMode = off` và mục secure DNS bị khóa `m3_doh_02_policy_locked.png`.
3. Chạy `python tests\network\dns_query.py use-application-dns.net` → kỳ vọng NXDOMAIN (canary cho Firefox). Lưu dòng kết quả.
4. Ghi rõ trong báo cáo: DoH tới địa chỉ IP **không có trong** `doh_endpoints.txt` thì tầng DNS không chặn được (giới hạn đã nêu).

### A4. Truy cập thẳng bằng IP (M3 dòng 5)
Với một trang mô phỏng của nhóm (`*.ogk.test` không phân giải ra Internet nên **không dùng được**); dùng miền công khai an toàn bị chặn trong bộ test (ví dụ trong nhóm "social"):
```powershell
Resolve-DnsName <miền thử> -Server 1.1.1.1 -DnsOnly      # chạy khi bộ lọc TẮT, để biết IP thật
```
Bật bộ lọc lại, thử mở `https://<IP>` trong trình duyệt, chụp `m3_ip_01_result.png` (lỗi chứng chỉ, 404, hoặc vào được). Ghi đúng kết quả. Đồng thời bắt gói `m3_ip_02.pcap` chứng minh không có truy vấn DNS nào tới proxy.

### A5. Kết thúc tiến trình / Safe Mode / tài khoản khác (M3 dòng 7, 8, 9)
Ba dòng này phụ thuộc Windows Service của TV1 (hiện `service.py` còn trống). Chỉ thử được sau khi TV1 có service.
- **Kết thúc tiến trình:** đăng nhập tài khoản Standard, mở Task Manager, "End task" tiến trình agent; chụp thông báo "Access denied" `m3_kill_01.png`. Dừng service rồi đo thời gian SCM khởi động lại (`sc qfailure <tên service>`).
- **Safe Mode:** khởi động Safe Mode trên máy thử, chạy `nslookup tiktok.com`, chụp `m3_safemode_01.png`. (Kỳ vọng bộ lọc không chạy; ghi nhận giới hạn.)
- **Tài khoản khác:** đăng nhập tài khoản Standard thứ hai, kiểm tra bộ lọc còn hiệu lực; chụp `m3_account_01.png`.
Nếu chưa có service, ghi trong báo cáo "chưa thử, chờ TV1", **không** ghi kết quả suy đoán vào cột thực nghiệm.

---

## Phần B. Khung ghép số liệu của TV1 và TV3 (M4.4, M5.2, M6)
Báo cáo đã có sẵn các ô `[Chờ ...]`. Dưới đây là mẫu tệp để TV1/TV3 gửi lại cho bạn, để bạn dán đúng định dạng và tính p50/p95 thống nhất (nearest-rank, như phần DNS).

### B1. M4.4 – độ trễ đổi luật và lệnh khẩn (TV3 + TV1), tối thiểu 30 mẫu mỗi loại
`tests/evidence/policy_latency_raw.csv`
```
run,type,t_click_utc,t_applied_utc,latency_s,note
1,normal_policy,2026-12-20T09:00:00.000Z,2026-12-20T09:00:37.412Z,37.412,
1,urgent_lock,...,...,...,
```
`type` thuộc {`normal_policy`, `urgent_lock`, `urgent_unlock`, `urgent_plus15`}. Ghi `t_click` ở phía server (lúc nhận thao tác) và `t_applied` ở phía agent (lúc áp xong) trên **cùng một máy** hoặc đã đồng bộ giờ, nếu không phép đo vô nghĩa. Tiêu chí: luật thường ≤ 60 giây, lệnh khẩn ≤ 5 giây.

### B2. M4.3 – CPU/RAM toàn bộ agent (TV1), 30 mẫu rảnh + 30 mẫu cao điểm
Tái dùng `tests/network/measure_filter_resources.py` làm mẫu (đã đo bộ lọc 26,7 MB RAM; CPU 0,18% rảnh, 5,07% cao điểm). TV1 đo thêm tiến trình service và tray, cùng định dạng cột để ghép bảng.

### B3. M5.2 – ba kịch bản chịu lỗi (TV1, TV3)
Mỗi kịch bản điền: hành vi mong đợi (đã có sẵn trong báo cáo), **hành vi thực tế quan sát được**, **thời gian phục hồi đo được (giây)**, tệp bằng chứng (log/ảnh).
1. Mất mạng: rút mạng, tạo ≥1 sự kiện, nối lại; chứng minh server chỉ ghi một lần (gửi lại cùng `batch_id`).
2. Server ngừng: tắt server, kiểm tra bộ lọc vẫn chặn, hàng đợi sự kiện tăng; bật lại và đo thời gian đồng bộ xong.
3. Agent bị kết thúc: dừng service, đo giây đến khi DNS proxy mở lại cổng 53.

### B4. M6 – đồng bộ thời gian (TV1)
- Lùi đồng hồ hệ thống 3 giờ khi đang có quota; chụp quota trước và sau (không được tăng) và log sự kiện "clock_skew".
- So bộ đếm với đồng hồ bấm tay ít nhất 60 phút, ghi sai số mỗi giờ (≤ ±30 giây).
- Ghi ngưỡng cảnh báo lệch giờ (báo cáo đang ghi 120 giây) cho khớp với mã thật của TV1.

---

## Phần C. Trước khi nộp
- [ ] Mỗi dòng M3 có tên tệp bằng chứng, hoặc ghi rõ "chưa thử vì ...".
- [ ] Không dòng nào trong cột "thực nghiệm" là suy đoán.
- [ ] Xuất lại `BaoCaoKyThuatMang.pdf` từ bản `.md` đã cập nhật (nhúng các ảnh bằng chứng).
- [ ] Gỡ ứng dụng VPN đã cài thử và chạy `dns_disable.ps1` để trả máy về như cũ.
