# Quyền riêng tư và dữ liệu

Chỉ chạy trong lab với dữ liệu tổng hợp. Trẻ và phụ huynh được thông báo qua cửa sổ/tray; dịch vụ dừng khi không nhận được tray.

| Dữ liệu | Mục đích | Lưu giữ | Ai truy cập |
|---|---|---|---|
| Biệt danh trẻ, ID thiết bị | Ghép thiết bị, phân quyền | Đến khi quản trị/xóa tài khoản; nguyên mẫu chưa có xóa tài khoản hoàn chỉnh | Phụ huynh sở hữu; Agent của trẻ |
| `ts` | Thời điểm sự kiện theo UTC, dùng để tổng hợp theo ngày giờ Việt Nam | 90 ngày, có thể xóa sớm | Phụ huynh và trẻ xem báo cáo |
| `device_id` | Gắn sự kiện với máy đã ghép, hỗ trợ xóa riêng một máy | Theo sự kiện | Agent và máy chủ, phụ huynh quản lý máy |
| `child_id` | Gắn với hồ sơ trẻ. Máy chủ xác định trẻ qua thiết bị đã xác thực | Theo quan hệ ghép, không có cột riêng trong bảng sự kiện | Agent và máy chủ, phụ huynh quản lý hồ sơ |
| `type` | Phân biệt mở, đóng, chặn ứng dụng, truy vấn hoặc chặn miền, cảnh báo, khóa và yêu cầu hoặc cấp ngoại lệ | Theo sự kiện | Phụ huynh và trẻ xem kết quả tổng hợp |
| `subject` | Tên tệp ứng dụng hoặc tên miền, để trống với sự kiện không có đối tượng | Theo sự kiện | Phụ huynh và trẻ xem báo cáo |
| `duration_sec` | Thời lượng tính bằng giây, tùy loại có thể là mốc cảnh báo hoặc số giây được thêm | Theo sự kiện | Phụ huynh và trẻ xem số liệu |
| `policy_id` | Xác định quy tắc áp dụng lúc ghi nhận sự kiện | Theo sự kiện | Agent và máy chủ dùng để đối chiếu |
| Yêu cầu và phản hồi | Xin thêm giờ, báo chặn nhầm | Mốc dọn 90 ngày, xóa theo thiết bị hoặc trẻ | Cùng phạm vi |
| Trạng thái phiên âm thanh Phone Link | Hoãn khóa khi có dấu hiệu gọi điện | Chỉ xử lý trong bộ nhớ, không ghi âm, không gửi trạng thái này | Ứng dụng khay trên máy trẻ |
| Luật, audit old/new, người đặt, thời điểm, IP | Minh bạch và kiểm toán | Luật hiện tại đến khi thay đổi; audit 90 ngày | Phụ huynh sở hữu, trẻ thấy audit không kèm IP |
| Salt + scrypt hash, hash session/access/refresh/pairing | Xác thực | Phiên 12h; access 15 phút; pairing 10 phút; refresh đến thu hồi | Server |
| HMAC key riêng từng thiết bị | Xác thực luật/lệnh | Đến thu hồi; AES-GCM trên server; DPAPI + ACL khi enroll Windows mới | Server và thiết bị |

Không ghi URL đầy đủ, nội dung web, phím bấm, ảnh màn hình, âm thanh, nội dung tài liệu hoặc tin nhắn. Tên ứng dụng và tên miền chỉ là siêu dữ liệu. Quyền truy cập của hệ điều hành bảo vệ CSDL và bộ nhớ cục bộ. CSDL chưa được mã hóa toàn bộ.

Agent dọn hàng đợi, thông báo chặn và báo cáo khi khởi động và theo chu kỳ một giờ trong vòng đồng bộ, kể cả khi máy chủ không trả lời. Báo cáo tổng hợp 4 tuần được bỏ sớm để tránh giữ dữ liệu nguồn quá 90 ngày. Máy chủ dọn khi ghép thiết bị, nhận heartbeat hoặc đọc báo cáo. Nếu hệ thống dừng hoặc máy chủ không có hoạt động, dữ liệu có thể chờ tới lần dọn tiếp theo.

Phụ huynh có thể xóa sự kiện và yêu cầu của một máy hoặc của mọi máy thuộc một trẻ. Máy chủ đặt lại số giây sử dụng và tăng phiên bản dữ liệu (`generation`). Thiết bị còn hiệu lực nhận lệnh xóa, dọn hàng đợi, thời gian đã dùng, báo cáo, ứng dụng đang ghi nhận và lần chặn, rồi xác nhận bằng ACK. Máy ngoại tuyến thực hiện sau khi kết nối lại. Hồ sơ, thông tin ghép, quy tắc và nhật ký kiểm toán vẫn còn. Lệnh này không xóa bản sao lưu bên ngoài.
