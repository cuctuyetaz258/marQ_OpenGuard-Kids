# Báo cáo kỹ thuật mạng (M1–M6) — mã nguồn LaTeX

Bản PDF đã biên dịch: [`../BaoCaoKyThuatMang.pdf`](../BaoCaoKyThuatMang.pdf).

## Cấu trúc

| Tệp | Nội dung | Phụ trách |
|---|---|---|
| `main.tex` | Trang bìa, mục lục, danh sách các phần | Cả nhóm (điền tên, MSSV ở trang bìa) |
| `preamble.tex` | Gói lệnh, định dạng chung | Thường không cần sửa |
| `sections/tom_tat.tex` | Tóm tắt kết quả chính | TV2 (cập nhật khi có số liệu mới) |
| `sections/m1.tex` | M1. Luồng gói tin | TV2 |
| `sections/m2.tex` | M2. So sánh phương án lọc | TV2 |
| `sections/m3.tex` | M3. Kỹ thuật vượt rào | TV2; TV1 bổ sung 3.2.7 sau khi có Windows Service |
| `sections/m4.tex` | M4. Độ chính xác, hiệu năng | 4.1–4.3: TV2 · dòng "Toàn bộ agent": TV1 · 4.4: TV3 + TV1 |
| `sections/m5.tex` | M5. Chịu lỗi | 5.1: TV2 · 5.2: TV1 + TV3 |
| `sections/m6.tex` | M6. Đồng bộ thời gian | TV1 (so giờ với server: TV3) |
| `figures/` | Sơ đồ M1 (`m1_luong_dns.tex` là nguồn TikZ, `.pdf` là bản đã dựng) | TV2 |

Ảnh bằng chứng để ở `tests/evidence/` của kho mã và chèn bằng
`\includegraphics{tests/evidence/ten_anh.png}`.

## Cách điền số liệu

Ô chưa có số liệu được viết bằng lệnh `\cho{TV1}`, khi in ra thành chữ nghiêng *Chờ TV1*.
Khi có số, thay cả lệnh bằng con số. Ví dụ trong `sections/m4.tex`:

```latex
Toàn bộ agent, lúc rảnh & 30 & \cho{TV1} & \cho{TV1} & \cho{TV1} & \cho{TV1} \\
```

thành

```latex
Toàn bộ agent, lúc rảnh & 30 & 0,42 & 1,10 & 58,3 & 60,1 \\
```

Một số lưu ý khi viết LaTeX:

- Ký tự `%`, `&`, `_`, `#` phải viết là `\%`, `\&`, `\_`, `\#` (trừ trong `\nolinkurl{...}`).
- Tên tệp, lệnh, địa chỉ viết trong `\nolinkurl{...}` để tự xuống dòng, ví dụ `\nolinkurl{dns_latency_raw.csv}`.
- Trong M3, mỗi kỹ thuật giữ đủ 8 mục `\mucnho{...}` theo thứ tự: Mô tả, Cách kiểm thử, Kết quả,
  Đánh giá, Biện pháp đã áp dụng, Hạn chế còn lại, Hướng phát triển, Bằng chứng.

## Biên dịch

- **Trên máy (Windows):** cài MiKTeX, rồi chạy từ thư mục gốc kho mã:
  `powershell -ExecutionPolicy Bypass -File docs\bao_cao_ky_thuat_mang\build.ps1`
  Kết quả ghi vào `docs/BaoCaoKyThuatMang.pdf`.
- **Trên Overleaf:** tải lên cả thư mục này cùng thư mục `tests/evidence/` (giữ đúng cấu trúc
  `docs/bao_cao_ky_thuat_mang/` và `tests/evidence/`), chọn trình biên dịch **XeLaTeX**, tệp chính `main.tex`.
