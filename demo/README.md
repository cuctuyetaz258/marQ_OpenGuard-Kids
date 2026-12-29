# Demo sản phẩm (5–7 phút)

- **Video demo (YouTube):** [25TNT1 - HCMUS - Đồ án Mạng máy tính](https://www.youtube.com/watch?v=YyTKSg6P4JI)

Video được quay trên môi trường thử nghiệm dùng tài khoản Standard User và dữ liệu giả lập (bản tệp cục bộ đặt tại `demo/video.mp4` khi nộp gói ngoại tuyến).

## Kịch bản demo

1. **Mở đầu & nguyên tắc minh bạch (45 giây):** giới thiệu NT1–NT6, biểu tượng khay hệ thống, hộp thoại *"Ứng dụng này ghi nhận gì về em?"* và phạm vi thử nghiệm.
2. **Khởi động server & cài đặt Agent (60 giây):** tạo tài khoản phụ huynh demo, thêm hồ sơ trẻ, đặt hạn mức/khung giờ, tạo mã ghép 8 ký tự và ghép thiết bị.
3. **Lọc web & kiểm soát ứng dụng (60 giây):** mở trang bị chặn, kiểm chứng SafeSearch, đổi tên tệp ứng dụng bị chặn vẫn bị nhận diện kèm cửa sổ giải thích lý do và người đặt quy tắc.
4. **Tương tác hai chiều & lệnh khẩn (60 giây):** trẻ bấm *"Xin thêm 15 phút"* / *"Báo chặn nhầm"*; phụ huynh duyệt trên trang quản lý (và trên điện thoại qua `-Lan`), gửi lệnh khóa/mở khóa/cộng giờ qua WebSocket.
5. **Báo cáo, chịu lỗi ngoại tuyến & xóa dữ liệu (90 giây):** xem báo cáo hai chiều, xuất CSV/PDF, ngắt mạng rồi nối lại đồng bộ không trùng, và kiểm chứng *"Xóa toàn bộ dữ liệu"*.
6. **Tổng kết số liệu đo & hạn chế (45 giây):** tóm tắt kết quả M1–M6, kiểm thử tự động và các giới hạn đã xác minh.

## Chạy thử nhanh không cần cài Windows Service

```powershell
.\.venv\Scripts\python.exe demo/lab_agent.py --server https://localhost:8443 --cert .lab-tls/server.pem
```
