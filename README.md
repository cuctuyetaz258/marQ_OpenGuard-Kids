# OpenGuard Kids

Bộ khung đồ án quản lý việc sử dụng máy tính của trẻ em trên Windows 10/11 x64. Nhóm đang ở giai đoạn phân công, các mô-đun bên dưới mới là vị trí để triển khai.

| Phần | Người phụ trách | Nội dung |
| --- | --- | --- |
| [agent](agent/) | TV1, TV2 | TV1 phụ trách Windows Service, tray và đồng bộ. TV2 phụ trách DNS và kiểm soát ứng dụng. |
| [server](server/) | TV3 | FastAPI, quản lý thiết bị, phát luật, sự kiện và báo cáo. |
| [dashboard](dashboard/) | TV3 phối hợp TV1 | Giao diện phụ huynh và màn hình minh bạch cho trẻ trên trình duyệt. |
| [tests](tests/) | Cả nhóm | Unit test, kiểm thử tích hợp, dữ liệu thử và ảnh kết quả. |

Xem [phân công và kế hoạch 3 tuần](docs/PLAN.md).

## Cấu trúc thư mục

```text
OpenGuard-Kids/
├── agent/                               # Dịch vụ Windows và giao diện khay của trẻ
│   ├── filters/                         # Lọc ứng dụng và tên miền
│   │   ├── data/
│   │   │   └── categories.csv           # Bảng phân loại tên miền
│   │   ├── app_control.py
│   │   └── dns_proxy.py
│   ├── cache.py                         # Lưu chính sách và sự kiện ngoại tuyến
│   ├── README.md
│   ├── requirements.txt
│   ├── screen_time.py                   # Hạn mức và thời gian sử dụng
│   ├── service.py                       # Vòng đời dịch vụ Windows
│   ├── sync.py                          # Đồng bộ với máy chủ
│   └── tray.py                          # Thông báo và yêu cầu của trẻ
├── dashboard/                           # Giao diện web
│   ├── child/                           # Màn hình minh bạch cho trẻ
│   │   └── README.md
│   └── parent/                          # Bảng điều khiển phụ huynh
│       └── README.md
├── demo/                                # Video trình diễn khi bàn giao
│   └── README.md
├── docs/                                # Tài liệu đồ án
│   ├── AI_USAGE.md
│   ├── PLAN.md
│   ├── PRIVACY.md
│   ├── PRIVACY_CHILD.md
│   └── THREATMODEL.md
├── server/                              # API và lưu trữ dữ liệu
│   ├── migrations/                      # Quản lý phiên bản lược đồ CSDL
│   │   └── README.md
│   ├── routes/                          # Các nhóm API của máy chủ
│   │   ├── audit.py
│   │   ├── auth.py
│   │   ├── commands.py
│   │   ├── enroll.py
│   │   ├── events.py
│   │   ├── heartbeat.py
│   │   ├── policy.py
│   │   ├── reports.py
│   │   └── requests.py
│   ├── main.py
│   ├── models.py
│   ├── requirements.txt
│   └── seed.py                          # Dữ liệu mẫu
├── tests/                               # Kiểm thử tự động
│   ├── evidence/                        # Ảnh kết quả chạy thử
│   │   └── README.md
│   ├── fixtures/                        # Dữ liệu kiểm thử
│   │   └── domains.csv
│   ├── integration/                     # Kiểm thử luồng liên thành phần
│   │   └── README.md
│   └── unit/                            # Kiểm thử từng thành phần
│       └── README.md
├── .gitignore                           # Quy tắc loại trừ file khỏi Git
└── README.md
```

## Hướng dẫn chạy cần hoàn thiện

Khi có bản chạy được, ghi tại đây các lệnh cài Python 3.11+, tạo môi trường, cài phụ thuộc, cấu hình TLS, chạy migration và seed, khởi động server/dashboard, cài dịch vụ Windows và ghép thiết bị. Bổ sung tài khoản demo dành riêng cho dữ liệu mẫu. Kiểm tra toàn bộ hướng dẫn trên Windows sạch trong 15 phút.

## Sản phẩm cần bổ sung trước khi nộp

- [ ] `docs/BaoCao.docx` — 20–30 trang, gồm bảng phân công và tỷ lệ đóng góp thực tế.
- [ ] `docs/BaoCaoKyThuatMang.pdf` — phụ lục đủ M1–M6.
- [ ] `demo/video.mp4` — 5–7 phút, có phụ đề hoặc thuyết minh tiếng Việt.
- [ ] Hoàn thiện PRIVACY, bản dành cho trẻ, THREATMODEL và AI_USAGE trong docs.
- [ ] Chạy ít nhất 15 unit test và 5 ca tích hợp, lưu ảnh kết quả trong tests/evidence.
