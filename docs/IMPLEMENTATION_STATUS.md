# Đối chiếu với yêu cầu của đề (26/12/2026)

Nghiệm thu trên Windows 11: cài bản hoàn chỉnh, trẻ là tài khoản Standard User, server và agent cùng một máy. Bằng chứng ở `tests/evidence/nghiem_thu/`.

**Cập nhật ngày 29/12/2026.** Bảng tổng hợp dùng minh chứng của nhóm ngày 26/12 và [nghiệm thu TV1 ngày 28](../tests/evidence/tv1_windows_20261228.md) và [29/12](../tests/evidence/tv1_windows_20261229.md). Mã local TV1 đã được tích hợp lên nền `origin/main` (`2fbfc70`), giữ đủ xuất PDF/CSV, `-Lan`, nút Báo chặn nhầm trong cửa sổ chặn và toàn bộ bản sửa F1/F3/F5/NT6.

**Đạt**: đã chạy thật và có bằng chứng. **Một phần**: chạy được nhưng còn hở. **Chưa có**: chưa làm. **Chưa thử**: có mã nhưng chưa kiểm tra trên máy thật.

## Nguyên tắc

| Mục | Kết quả | Bằng chứng / ghi chú |
|---|---|---|
| NT1 Trẻ biết mình được hỗ trợ | Đạt | `nt1_minh_bach.png`; mất khay mà không mở lại được thì service tự dừng |
| NT2 Tối thiểu dữ liệu | Đạt | Sự kiện chỉ có 7 trường; server từ chối URL đầy đủ |
| NT3 Trẻ có tiếng nói | Đạt | `nt3_da_ghi_nhan.png`, `ph_yeu_cau.png`, `tre_tra_loi.png` |
| NT4 Giải thích khi chặn | Đạt | `f2_thong_bao_chan_2.png` |
| NT5 Minh bạch hai chiều | Đạt | `tre_hom_nay.png`, `tre_quy_tac.png` |
| NT6 An toàn được ưu tiên | Một phần | Miễn chặn miền khẩn cấp (5/5), nút Khẩn cấp 111 và hoãn khóa 300s khi `Phone Link` ở phía trước. Bản sửa TV1 bổ sung `IAudioVolumeDuckNotification` + `Hands-Free HF` (45/45 test qua), nhưng [đo NT6 v3 ngày 29/12](../tests/evidence/tv1_nt6_v3_1608_20261229.jpg) cho thấy trên iPhone + *Intel SST Bluetooth Audio* (offload tầng nhân), cả 5 kênh API người dùng đều không đổi. |

## Chức năng

| Mục | Mức | Kết quả | Bằng chứng / ghi chú |
|---|---|---|---|
| F1 Hạn mức ngày thường, cuối tuần | Bắt buộc | Đạt: khóa sau 59–61s (26/12) và 60,46s lưu bài ở ca đúng hạn mức 3 phút (28/12) | `f1_het_gio_12_phut.txt`, `tv1_f1_20261228.csv` |
| F1 Lịch 7×48, khóa trong 5 giây | Bắt buộc | Đạt: khóa sau 1,5s (26/12) và 1,52s Winlogon / 2,98s Agent (29/12) | `f1_het_gio_va_lich.txt`, `tv1_f1_schedule_20261229.csv` |
| F1 Sai số ≤ ±30 giây mỗi giờ | Bắt buộc | Đạt: lệch −3,7s ở mốc gần 60 phút nhất (max 5,1s; dòng cuối 3.616s lệch −3,5s) | `f1_chinh_xac_60_phut.csv` |
| F1 Không tính khi khóa hoặc rảnh quá 5 phút | Bắt buộc | Đạt: khóa thì tính thêm 0 giây, rảnh thì ngừng tính sau 300 giây | `f1_het_gio_va_lich.txt` |
| F1 Nhắc 10/5/1 phút, 60 giây lưu bài | Bắt buộc | Đạt | `f1_nhac_1.png` đến `f1_nhac_3.png`; mốc 10 phút xem `f1_het_gio_12_phut.txt` |
| F1 Lùi đồng hồ 3 giờ | Bắt buộc | Đạt | `m6_lui_dong_ho.txt`, `m6_so_sanh.png` |
| F1 Hạn mức theo nhóm ứng dụng | Nên có | **Chưa có** | |
| F2 Chặn ứng dụng theo tên và SHA-256 | Bắt buộc | Đạt | 10/10 lần, trung bình 0,40 giây, kể cả khi đổi tên (`f2_doi_ten_van_chan.png`) |
| F2 Lọc DNS | Bắt buộc | Đạt | 50/50 miền cần chặn, 0/20 chặn nhầm |
| F2 Bảng phân loại 6 nhóm | Bắt buộc | Đạt | 224 mục |
| F2 SafeSearch | Bắt buộc | Đạt | `f2_safesearch_google.png`, `f2_safesearch_bing.png` |
| F2 DNS-over-HTTPS | Nên có | Một phần | Trình duyệt bị khóa; chương trình gọi DoH bằng địa chỉ IP vẫn lọt |
| F2 Đổi DNS sang 8.8.8.8 | Nên có | Đạt | `m3_dns_thu_cong.txt` |
| F3 Sự kiện, biểu đồ, top 10, màn hình của trẻ | Bắt buộc | Đạt | `ph_bao_cao.png`, `tre_hom_nay.png` |
| F3 Lưu 90 ngày, xóa toàn bộ | Bắt buộc | Đạt trong test tự động và phiên lab giao diện `F3-Test` (29/12) | [Đã sửa lỗi hồi lại 73s và nghiệm thu giao diện 8445](../tests/evidence/tv1_f3_ui_after_20261229.csv) (gồm thiết bị ngoại tuyến nối lại, không hồi dữ liệu cũ) |
| F3 Xuất báo cáo tuần PDF/CSV | Nên có | Đạt | Đã tích hợp từ nhánh chính; 2 test tích hợp xuất CSV và phân quyền gia đình qua trên bản hợp nhất |
| F4 Nhiều trẻ, nhiều thiết bị | Bắt buộc | Đạt trong test tự động | |
| F4 Luật ≤ 60 giây, lệnh khẩn ≤ 5 giây | Bắt buộc | Đạt | Đổi luật p95 = 11,94s; mở khóa→ACK p95 = 2,54s; bổ sung 90 mẫu WSS mô phỏng p95 = 1,52–1,60s; log Windows khóa 2,64s, cộng giờ 0,39–0,46s |
| F4 Phiên bản, HMAC, nhật ký kiểm toán | Bắt buộc | Đạt | `ph_lich_su_tat_ca.png`, `tv1_childlab_history_20261229.png` |
| F4 Gỡ bằng mật khẩu phụ huynh | Nên có | Đạt | Sai mật khẩu bị từ chối; đúng mật khẩu gỡ & ghi `audit` (`tv1_f5_uninstall_ok_20261229.png`) |
| F5 Mật khẩu, phiên, TLS, token, phân quyền | Bắt buộc | Đạt | Xem `THREATMODEL.md`, `tv1_f5_reject_admin_20261229.png` (`install.ps1` từ chối Admin) |
| F5 Đặc quyền cục bộ | Bắt buộc | Một phần | `ChildLab` bị chặn 4/4 thao tác (`tv1_f5_childlab_acl_20261229.jpg`), khay tự mở lại, tác vụ mở khóa bật lại Service đã dừng (`PID 8952 → 42552`), cài lại mất `263,89s`; còn hở nếu tắt khay liên tục |

Mục "Có thì tốt" chưa làm: thưởng giờ theo nhiệm vụ, nhắc nghỉ mắt 20-20-20, tạm nghỉ 2 giờ, TOTP, proxy lọc theo đường dẫn.

## Hồ sơ nộp

| Tệp | Kết quả |
|---|---|
| `BaoCaoKyThuatMang.pdf` (M1–M6) | Đủ sáu mục; đã đo rút mạng giữa hai máy; Safe Mode/USB chưa thử |
| Báo cáo Word 20–30 trang và tỷ lệ đóng góp | Đã chốt [BaoCao.docx](BaoCao.docx) (**29 trang**, đã cập nhật Mục lục và đồng bộ với PDF); nhóm xác nhận tỷ lệ đóng góp thực tế |
| `demo/video.mp4` 5–7 phút | **Chưa có** |
| README cài trong 15 phút trên máy sạch | Chưa bấm giờ trên máy ảo Windows sạch |
| `PRIVACY.md`, `THREATMODEL.md`, `AI_USAGE.md` | Có; `AI_USAGE.md` cần cả nhóm xác nhận |
| Tối thiểu 15 unit test, 5 integration test | Đạt trên bản tích hợp: **208/209** (148 unit + 61 integration; 61/61 integration đạt, 1 unit test chữ ký Cloudflare WARP phụ thuộc phiên bản cài cục bộ) |
