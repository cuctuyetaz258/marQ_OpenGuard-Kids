# OpenGuard Kids — Phân công và kế hoạch 3 tuần

## 1. Tổng quan công việc

| Phụ trách | Phần việc | Trách nhiệm chính | Sản phẩm bàn giao |
| --- | --- | --- | --- |
| TV1 | Windows Agent và giao diện trẻ | Đếm thời gian dùng máy, áp luật trên Windows và giải thích cho trẻ khi máy bị khóa hoặc ứng dụng bị chặn. | Windows Service, giao diện khay hệ thống và bộ nhớ đệm ngoại tuyến. |
| TV2 | Bộ lọc và thực nghiệm mạng | Quyết định ứng dụng hoặc tên miền nào được phép truy cập. Kiểm chứng độ chính xác, độ trễ và giới hạn của bộ lọc. | Bộ lọc DNS và ứng dụng, danh mục phân loại, bộ kiểm thử và phụ lục mạng. |
| TV3 | Máy chủ và dashboard phụ huynh | Cho phụ huynh ghép thiết bị, đặt luật, xem báo cáo và phản hồi yêu cầu của trẻ. Quản lý quyền truy cập dữ liệu. | API, cơ sở dữ liệu và dashboard dùng được trên điện thoại. |
| Cả nhóm | Tích hợp và bàn giao | Nối ba phần thành một hệ thống, kiểm thử từ đầu đến cuối và chuẩn bị sản phẩm nộp. | Bản cài chạy được, kết quả kiểm thử, báo cáo và video demo. |

## 2. Mô tả chi tiết công việc

| Chủ trì | Đầu việc | Công việc cụ thể | Kết quả cần đạt |
| --- | --- | --- | --- |
| TV1 | Service và giao diện khay | Chạy service trên Windows 10/11 x64. Đặt biểu tượng và thông báo trong phiên của trẻ. Hiển thị dữ liệu được ghi nhận, thời gian còn lại, lý do chặn và người đặt luật. | Trẻ nhìn thấy agent khi hoạt động và hiểu vì sao thao tác vừa bị chặn. |
| TV1 | Hạn mức và khung giờ | Áp hạn mức riêng ngày thường/cuối tuần và khung giờ 30 phút. Dừng đếm khi máy khóa hoặc không thao tác quá 5 phút. Cảnh báo khi còn 10, 5 và 1 phút, cho 60 giây để lưu bài. | Thử hạn mức 3 phút và khóa ngoài khung giờ trong 5 giây. Giữ quyền gọi khẩn cấp của hệ điều hành. |
| TV1 | Kết nối và vận hành ngoại tuyến | Ghép thiết bị với server, gửi heartbeat mỗi 60 giây, nhận luật và lệnh khẩn. Kiểm tra tính toàn vẹn của luật, lưu luật và sự kiện chờ gửi trong SQLite cục bộ. | Mất mạng vẫn đếm giờ theo luật đã lưu. Khi kết nối lại, gửi lại cùng một lô sự kiện vẫn chỉ ghi nhận một lần. |
| TV1 | Yêu cầu và báo cáo của trẻ | Tạo hai thao tác xin thêm giờ và báo chặn nhầm. Hiển thị phản hồi của phụ huynh, báo cáo sử dụng và lịch sử thay đổi luật bằng ngôn ngữ dễ hiểu. | Trẻ theo dõi được yêu cầu đến khi có phản hồi. Số liệu cùng ngày khớp với dashboard phụ huynh. |
| TV1 | Khả năng phục hồi và độ chính xác | Đo CPU/RAM của agent. Thử mất kết nối, server ngừng và service khởi động lại. Đối chiếu bộ đếm với đồng hồ bấm tay. | Bàn giao số đo cho M4 và kết quả M5–M6. Sai số tối đa 30 giây/giờ. Lùi giờ hệ thống 3 giờ không làm tăng hạn mức. |
| TV2 | Lọc tên miền và ứng dụng | Triển khai DNS proxy tại 127.0.0.1:53 để lọc miền và miền con. Kiểm tra ứng dụng bằng tên tiến trình và SHA-256. Gửi lý do chặn cho giao diện của TV1. | Miền được phép phân giải bình thường. Ứng dụng thuộc danh sách chặn vẫn được nhận diện khi đổi tên. |
| TV2 | Phân loại nội dung theo tuổi | Chuẩn bị ít nhất 200 mục thuộc 6 nhóm trong đề, gắn chính sách mặc định cho trẻ 6–11 tuổi. Cấu hình SafeSearch và danh sách miễn chặn cho trường học, tổng đài 111 và cứu hộ. | Có bảng phân loại bàn giao. Xác nhận SafeSearch bằng nslookup và trình duyệt. Các miền miễn chặn luôn truy cập được. |
| TV2 | Đánh giá bộ lọc | Ghi kỳ vọng và kết quả trên bộ 50 miền cần chặn và 20 miền giáo dục. Đo độ trễ DNS khi bật và tắt agent. | Chặn đúng ít nhất 48/50 miền và không chặn nhầm miền giáo dục nào. Báo cáo độ trễ p50, p95 kèm số liệu thô. |
| TV2 | Phụ lục mạng và mô hình đe dọa | Minh họa luồng DNS bằng bản bắt gói, so sánh bốn phương án lọc, đánh giá giới hạn trong ít nhất 7 tình huống của đề. Ghép số đo và kết quả phục hồi từ TV1, TV3. | Phụ lục đủ M1–M6, mỗi phép đo hiệu năng có ít nhất 30 mẫu. THREATMODEL.md có ít nhất 8 mối đe dọa theo STRIDE và biện pháp tương ứng. |
| TV3 | Ghép thiết bị và quản lý dữ liệu | Xây API FastAPI và CSDL SQLite cho phụ huynh, trẻ, thiết bị. Tạo mã ghép 8 ký tự có hiệu lực 10 phút, ghi nhận đồng ý và cấp token gắn với thiết bị. | Mã hết hạn bị từ chối. Một phụ huynh quản lý được nhiều trẻ và thiết bị theo đúng quyền. |
| TV3 | Phát luật và gửi lệnh | Cho phụ huynh sửa hạn mức, khung giờ, danh sách miền và app trên dashboard. Phát luật có phiên bản và chữ ký hoặc HMAC. Gửi lệnh khẩn qua WebSocket. | Đo thời gian từ thao tác trên dashboard đến khi máy trẻ áp dụng. Luật thường có hiệu lực trong 60 giây, lệnh khóa, mở khóa và cộng 15 phút dưới 5 giây. |
| TV3 | Báo cáo và phản hồi yêu cầu | Nhận sự kiện theo schema F3. Tổng hợp theo ngày/tuần, top 10 app/miền và số lần chặn. Cho phụ huynh duyệt hoặc từ chối từng yêu cầu của trẻ. | Hai giao diện dùng cùng dữ liệu báo cáo. Quyết định của phụ huynh xuất hiện trên máy trẻ. |
| TV3 | Bảo mật và quyền riêng tư | Xác thực phụ huynh, bảo vệ phiên, kiểm tra quyền theo gia đình và ghi nhật ký thay đổi. Áp thời hạn lưu 90 ngày, hỗ trợ xóa dữ liệu trên server và thiết bị. | Hai tài khoản gia đình chỉ truy cập được dữ liệu của mình. Thiết bị kết nối lại sau khi xóa không làm dữ liệu cũ xuất hiện lại. |
| Cả nhóm | Thống nhất giao thức | TV3 đặc tả cấu trúc luật, sự kiện và lệnh. TV1 xác nhận cách nhận và lưu trên máy trẻ. TV2 xác nhận trường cần để lọc và giải thích quyết định. | Có mẫu dữ liệu chung và sơ đồ các luồng. Ghi rõ cách xử lý khi luật hết hạn sau N ngày mất mạng và lý do chọn N. |
| Cả nhóm | Kiểm thử tích hợp | Mỗi người viết ít nhất 5 unit test. Kiểm tra 5 luồng gồm ghép thiết bị và áp luật, chặn và báo cáo, xin thêm giờ, đồng bộ ngoại tuyến, xóa dữ liệu hai phía. | Thư mục tests có ít nhất 15 unit test và 5 ca tích hợp tự động, kèm kết quả chạy trên bản bàn giao. |
| Cả nhóm | Đóng gói và trình bày | TV1 đóng gói agent và ghép video. TV2 hoàn thiện phụ lục mạng, thử cài trên Windows sạch. TV3 ghép báo cáo chính, README, dữ liệu mẫu và tài liệu quyền riêng tư. Mỗi người ghi phần đóng góp và cách kiểm chứng phần có dùng AI. | README hướng dẫn chạy trong 15 phút. Báo cáo chính 20–30 trang, tài liệu PRIVACY, THREATMODEL, AI_USAGE và video demo tiếng Việt 5–7 phút. |

## 3. Kế hoạch thực hiện theo tuần

### Tuần 1 — Chạy được luồng chặn tên miền từ đầu đến cuối

| Phụ trách | Việc cần làm | Đầu ra |
| --- | --- | --- |
| TV1 | Dựng Windows Service và giao diện khay. Ghép thiết bị, nhận luật từ server và hiển thị lý do do bộ lọc trả về. | Agent trên máy thử nhận được luật mới và thông báo cho trẻ khi miền bị chặn. |
| TV2 | Dựng DNS proxy cục bộ, thử với một miền được phép và một miền cần chặn. Bắt gói để minh họa đường đi của truy vấn DNS. | Bộ lọc chạy trong agent và có bản bắt gói cho mục M1. |
| TV3 | Tạo cơ sở dữ liệu, mã ghép thiết bị và dashboard tối giản. Viết API phát luật có phiên bản và nhận sự kiện chặn. | Phụ huynh thêm được một luật và xem được sự kiện từ đúng thiết bị. |
| Cả nhóm | Thống nhất mẫu dữ liệu cho luật, sự kiện, lệnh và yêu cầu. Dùng cùng một thiết bị thử để nối ba phần. | Bộ mẫu dùng chung và một ca kiểm thử tích hợp chạy lại được. |

**Kiểm tra cuối tuần.** Phụ huynh thêm một miền vào danh sách chặn trên dashboard. Máy trẻ nhận luật, chặn miền và hiển thị lý do. Phụ huynh thấy sự kiện tương ứng trên dashboard.

### Tuần 2 — Hoàn thiện các chức năng cho trẻ và phụ huynh

| Phụ trách | Việc cần làm | Đầu ra |
| --- | --- | --- |
| TV1 | Hoàn thiện hạn mức, khung giờ, cảnh báo và ân hạn. Thêm bộ nhớ đệm ngoại tuyến, xử lý lệnh khẩn, hai nút gửi yêu cầu và màn hình báo cáo của trẻ. | Agent tiếp tục đếm khi mất mạng, đồng bộ khi có mạng và hiển thị phản hồi của phụ huynh. |
| TV2 | Tích hợp kiểm soát ứng dụng theo tên và SHA-256. Hoàn thiện danh mục 200 mục, SafeSearch và danh sách miễn chặn. Chạy bộ thử 50 miền cần chặn và 20 miền giáo dục. | Danh mục phân loại, bảng kỳ vọng và kết quả thực tế cho từng miền, kết quả thử ứng dụng đổi tên. |
| TV3 | Hoàn thiện đăng nhập, phân quyền theo gia đình, cấu hình luật, lệnh khẩn, duyệt yêu cầu và báo cáo. Bổ sung nhật ký thay đổi, thời hạn lưu và luồng xóa dữ liệu. | Dashboard dùng được trên điện thoại. Trẻ nhận được quyết định của phụ huynh và xem được cùng số liệu báo cáo. |
| Cả nhóm | Chốt cách xử lý khi luật ngoại tuyến hết hạn. Chạy thử các luồng chức năng F1–F5 trên cùng một bản tích hợp, ghi lỗi và người phụ trách sửa. | Có bản dùng để kiểm thử và danh sách lỗi tái hiện được. |

**Kiểm tra cuối tuần.** Cho trẻ xin thêm giờ và phụ huynh duyệt trên điện thoại. Kiểm tra hạn mức mới trên máy trẻ. Sau đó ngắt mạng, tạo một sự kiện, kết nối lại và xác nhận báo cáo chỉ ghi sự kiện một lần.

### Tuần 3 — Kiểm thử, đo đạc và bàn giao

| Phụ trách | Việc cần làm | Đầu ra |
| --- | --- | --- |
| TV1 | Đo CPU/RAM, sai số bộ đếm và khả năng phục hồi. Hoàn thiện M5–M6, hướng dẫn cài agent và ghép video demo. | Số liệu gốc, kết quả so với đồng hồ bấm tay, bản agent và video tiếng Việt 5–7 phút. |
| TV2 | Đo độ trễ DNS có và không có agent. Tổng hợp M1–M6, mô hình đe dọa và kết quả kiểm thử bộ lọc. Làm theo README trên Windows sạch. | Phụ lục mạng có p50/p95, tài liệu THREATMODEL và kết quả cài thử. |
| TV3 | Đo độ trễ từ lúc đổi luật hoặc gửi lệnh đến lúc agent thực thi. Kiểm tra quyền giữa hai gia đình và xóa dữ liệu khi thiết bị ngoại tuyến. Ghép báo cáo, README và dữ liệu mẫu. | Bảng số đo, kết quả kiểm tra quyền và xóa dữ liệu, bộ server/dashboard có hướng dẫn chạy. |
| Cả nhóm | Mỗi người hoàn thiện ít nhất 5 unit test. Chạy 5 ca tích hợp ở bảng chi tiết, sửa lỗi và chạy lại trên bản dùng để quay demo. Rà tài liệu quyền riêng tư, khai báo AI và phần đóng góp. | Ít nhất 15 unit test và 5 ca tích hợp tự động có kết quả. Mỗi phép đo hiệu năng có ít nhất 30 mẫu. |

**Kiểm tra cuối tuần.** Một thành viên cài và chạy bản bàn giao trên Windows sạch theo README trong 15 phút. Cả nhóm đối chiếu kết quả kiểm thử, số đo và video với đúng phiên bản được nộp.

