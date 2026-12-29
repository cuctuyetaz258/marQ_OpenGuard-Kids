# Khai báo sử dụng AI

Nhóm sử dụng các công cụ AI để hỗ trợ lập trình, viết kiểm thử, chẩn đoán lỗi và biên tập tài liệu. Mọi mã nguồn, cấu hình và số liệu trong báo cáo đều được các thành viên trực tiếp rà soát, chạy kiểm chứng trên Windows 11 và đối chiếu với nhật ký, dữ liệu thô trong `tests/evidence/`.

| Công cụ | Phần việc hỗ trợ | Cách kiểm chứng |
| --- | --- | --- |
| ChatGPT / Codex | Tạo khung dự án, Windows Agent (`agent/`), máy chủ và bảo mật (`server/`), trang phụ huynh (`dashboard/`), bộ kiểm thử ban đầu; hỗ trợ chẩn đoán lỗi cài đặt, kiểm tra phân quyền, phục hồi IPC, đo tài nguyên và viết công cụ đối chiếu số liệu M4–M6, NT6. | Thành viên đọc lại mã nguồn, chạy kiểm thử tự động và nghiệm thu trực tiếp trên Windows 11 với tài khoản Standard User; lưu số liệu thô, biên bản và ảnh chụp tại `tests/evidence/` (gồm [regression_20261227.md](../tests/evidence/regression_20261227.md), [windows_20261228.md](../tests/evidence/windows_20261228.md), [windows_20261229.md](../tests/evidence/windows_20261229.md)). |
| Claude (Claude Code) | Sửa các lỗi tìm thấy khi nghiệm thu trên Windows (đồng bộ, khóa máy, ứng dụng khay, bộ lọc DNS), hoàn thiện giao diện trẻ và phụ huynh (xuất báo cáo PDF/CSV, truy cập LAN, nút Báo chặn nhầm trong cửa sổ chặn), script cài/gỡ, kiểm thử hồi quy, mô hình đe dọa và biên tập báo cáo Word, phụ lục kỹ thuật M1–M6. | Chạy bộ kiểm thử tự động trên Windows 11 (bản nhóm đo trước tích hợp đạt `168/168`); cài thật bản hoàn chỉnh và đo từng yêu cầu của đề; lưu số liệu thô và ảnh tại `tests/evidence/nghiem_thu/`. |
| Antigravity | Chạy các ca nghiệm thu lặp lại qua API và chụp màn hình giao diện; hỗ trợ hoàn tất kiểm chứng xóa dữ liệu khi thiết bị ngoại tuyến kết nối lại (F3), kiểm chứng phân quyền cục bộ, phục hồi dịch vụ và cài/gỡ có bấm giờ (F5), bổ sung giám sát âm thanh/ducking cho Phone Link (NT6), tích hợp nhánh mã nguồn, cập nhật `README.md`, `docs/BaoCao.docx` và biên dịch `docs/BaoCaoKyThuatMang.pdf`. | Đối chiếu trực tiếp cơ sở dữ liệu cục bộ, nhật ký Windows và dữ liệu thô/ảnh chụp trong `tests/evidence/`; chạy lại toàn bộ bộ kiểm thử trên bản tích hợp đạt `208/209` (`61/61` test tích hợp, `147/148` unit test; 1 ca kiểm tra chữ ký Cloudflare WARP phụ thuộc phiên bản cài cục bộ); kiểm tra biên dịch LaTeX và đối chiếu khớp số liệu giữa Word và PDF. |

## Nguyên tắc kiểm soát của nhóm

- **Trung thực số liệu:** không đưa số liệu hoặc ảnh chụp giả vào báo cáo; các giới hạn thực nghiệm (cuộc gọi nền Phone Link trên cấu hình iPhone + Intel SST, chưa đo Safe Mode/USB và máy Windows trắng) đều được ghi rõ trong báo cáo và phụ lục.
- **Bảo vệ dữ liệu:** chỉ dùng tài khoản và dữ liệu giả lập khi thử nghiệm; không đưa khóa chứng chỉ (`.lab-tls/`), cơ sở dữ liệu cục bộ (`*.sqlite`) hay mật khẩu lên công cụ AI hoặc kho mã nguồn.
- **Trách nhiệm thành viên:** các thành viên chịu trách nhiệm đọc hiểu mã nguồn, tái lập thực nghiệm và giải trình phần việc được phân công khi bảo vệ đồ án.
