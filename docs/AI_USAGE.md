# Khai báo sử dụng AI

| Công cụ | Phần việc | Cách kiểm chứng |
| --- | --- | --- |
| ChatGPT / Codex | Tạo khung thư mục ban đầu | Nhóm cần rà lại cấu trúc theo mục 8 của đề trước khi nộp. |
| Antigravity AI (TV2) | Hỗ trợ triển khai mô-đun lọc DNS (`agent/filters/*`), kiểm soát ứng dụng SHA-256, dữ liệu 224 miền, script đo đạc, phụ lục M1–M6, mô hình STRIDE và tài liệu/slide giải thích | Chạy tự động 24/24 unit & integration test (`pytest`), chạy đánh giá thực tế trên 50+20 miền (đạt 50/50 chặn đúng, 0/20 chặn nhầm), kiểm chứng SafeSearch bằng `nslookup`/`Resolve-DnsName`, đo thực nghiệm độ trễ DNS (60 mẫu), CPU/RAM (30 mẫu) và chịu lỗi upstream (lưu số liệu thô tại `tests/evidence/`). |
