# Đối chiếu với yêu cầu của đề (26/12/2026)

Nghiệm thu trên Windows 11: cài bản hoàn chỉnh, trẻ là tài khoản Standard User, server và agent cùng một máy. Bằng chứng ở `tests/evidence/nghiem_thu/`.

**Đạt**: đã chạy thật và có bằng chứng. **Một phần**: chạy được nhưng còn hở. **Chưa có**: chưa làm. **Chưa thử**: có mã nhưng chưa kiểm tra trên máy thật.

## Nguyên tắc

| Mục | Kết quả | Bằng chứng / ghi chú |
|---|---|---|
| NT1 Trẻ biết mình được hỗ trợ | Đạt | `nt1_minh_bach.png`; mất khay mà không mở lại được thì service tự dừng |
| NT2 Tối thiểu dữ liệu | Đạt | Sự kiện chỉ có 7 trường; server từ chối URL đầy đủ |
| NT3 Trẻ có tiếng nói | Đạt | `nt3_da_ghi_nhan.png`, `ph_yeu_cau.png`, `tre_tra_loi.png` |
| NT4 Giải thích khi chặn | Đạt | `f2_thong_bao_chan_2.png` |
| NT5 Minh bạch hai chiều | Đạt | `tre_hom_nay.png`, `tre_quy_tac.png` |
| NT6 An toàn được ưu tiên | Một phần | Miền khẩn cấp không bao giờ bị chặn; hoãn khóa khi đang gọi điện mới có test tự động, chưa thử cuộc gọi thật |

## Chức năng

| Mục | Mức | Kết quả | Bằng chứng / ghi chú |
|---|---|---|---|
| F1 Hạn mức ngày thường, cuối tuần | Bắt buộc | Đạt: máy khóa 59–61 giây sau lời nhắc hết giờ | Đo hạn mức cuối tuần; `f1_het_gio_12_phut.txt`, `f1_het_gio_va_lich.txt` |
| F1 Lịch 7×48, khóa trong 5 giây | Bắt buộc | Đạt: khóa sau 1,5 giây | `f1_het_gio_va_lich.txt` |
| F1 Sai số ≤ ±30 giây mỗi giờ | Bắt buộc | Đạt: lệch −3,5 giây sau 60 phút | `f1_chinh_xac_60_phut.csv` |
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
| F3 Lưu 90 ngày, xóa toàn bộ | Bắt buộc | Đạt trong test tự động | Nút xóa chưa bấm thử trên bản cài thật |
| F3 Xuất báo cáo tuần PDF/CSV | Nên có | Đạt | `ph_bao_cao.png`, `ph_xuat_pdf.png`, `ph_xuat_bao_cao.csv` (dữ liệu mẫu); PDF tạo qua hộp thoại in của trình duyệt |
| F4 Nhiều trẻ, nhiều thiết bị | Bắt buộc | Đạt trong test tự động | |
| F4 Luật ≤ 60 giây, lệnh khẩn ≤ 5 giây | Bắt buộc | Đạt | p95 là 11,94 giây và 2,54 giây, 30 lần mỗi loại |
| F4 Phiên bản, HMAC, nhật ký kiểm toán | Bắt buộc | Đạt | `ph_lich_su_tat_ca.png` |
| F4 Gỡ bằng mật khẩu phụ huynh | Nên có | Đạt | Có ghi sự kiện gỡ (`ph_lich_su_device.png`) |
| F5 Mật khẩu, phiên, TLS, token, phân quyền | Bắt buộc | Đạt | Xem `THREATMODEL.md` |
| F5 Đặc quyền cục bộ | Bắt buộc | Một phần | Trẻ không sửa được service, tệp, DNS; tắt khay thì khay tự mở lại sau 3,2–4,4 giây; còn hở nếu có chương trình tắt khay liên tục |

Mục "Có thì tốt" chưa làm: thưởng giờ theo nhiệm vụ, nhắc nghỉ mắt 20-20-20, tạm nghỉ 2 giờ, TOTP, proxy lọc theo đường dẫn.

## Hồ sơ nộp

| Tệp | Kết quả |
|---|---|
| `BaoCaoKyThuatMang.pdf` (M1–M6) | Đủ sáu mục; đã đo rút mạng giữa hai máy; Safe Mode/USB chưa thử |
| `BaoCao.docx` 20–30 trang, có tỷ lệ đóng góp | Có bản 27 trang; đã điền tên, MSSV, phần việc, mức hoàn thành; từng thành viên cần đọc lại phần tự đánh giá |
| `demo/video.mp4` 5–7 phút | **Chưa có** |
| README cài trong 15 phút trên máy sạch | Chưa bấm giờ trên máy ảo Windows sạch |
| `PRIVACY.md`, `THREATMODEL.md`, `AI_USAGE.md` | Có; `AI_USAGE.md` cần cả nhóm xác nhận |
| Tối thiểu 15 unit test, 5 integration test | Đạt: 168 test qua |
