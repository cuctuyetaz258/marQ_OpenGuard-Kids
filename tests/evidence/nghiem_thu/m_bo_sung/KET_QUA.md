# Kết quả kiểm thử bổ sung M5 và M3 (kỹ thuật 8)

Cập nhật 26/12/2026, 23:25. **M5: xong**, 3 lần đo hợp lệ giữa hai máy thật (lần 4, 6, 7). Safe Mode: bỏ qua, chưa thử.

## Bảng kết quả

| Ca | Mong đợi | Thực tế | Phục hồi | Cách đo | Bằng chứng |
|---|---|---|---|---|---|
| M5-A. Đếm giờ khi rút mạng | Thời gian dùng máy vẫn tăng | Vẫn tăng: 135,1 / 108,4 / 125,0 s trong lúc mất mạng 138,1 / 107,7 / 124,2 s | - | `do_agent.py` đọc `state.sqlite` mỗi 0,5 s | `m5_rut_mang_lan4`, `lan6`, `lan7` (.txt, .csv) |
| M5-B. Áp luật khi rút mạng | Tên miền bị chặn vẫn trả 0.0.0.0 | Hỏi 718 lần: chặn 708, **cho qua 0**, không trả lời trong 1 s 10 lần (đều ở lần 4). Trung vị 1,6 / 1,2 / 1,1 ms | - | `do_agent.py` hỏi DNS của agent mỗi 0,5 s | như trên |
| M5-C. Yêu cầu gửi lúc mất mạng | Tới server đúng một lần | Đạt cả 3 lần: 3 yêu cầu ở máy A, server có đúng 3 dòng cùng `id`, không có dòng thừa trong các lần đo | 3,8 / 4,5 / 4,4 s | So `id` ở hàng đợi máy A với `id` trong cơ sở dữ liệu máy B | như trên, thêm `m5_server_may_B.txt` |
| M5-D. Cắm lại mạng | Agent tự nối lại | Tự nối lại cả 3 lần | 3,8 / 4,9 / 4,4 s từ lúc tới lại được server | Từ lúc tới lại được server đến lúc agent báo có mạng, và lúc hàng đợi rỗng | như trên |
| M3-8a. Safe Mode: service | Dự đoán: không chạy | CHƯA THỬ (2) | - | `kiem_tra_safe_mode.ps1`, chạy trước, trong và sau | - |
| M3-8b. Safe Mode: lọc DNS | Dự đoán: không lọc; nếu DNS đang trỏ về 127.0.0.1 thì không phân giải được tên miền | CHƯA THỬ (2) | - | Như trên, thêm mở Edge | - |
| M3-8c. Khởi động từ USB | Dự đoán: vượt được giám sát; ổ C: và D: cần khóa BitLocker mới đọc được | CHƯA THỬ (3) | - | Phiên chính chuẩn bị USB và hướng dẫn riêng | - |

Lý do: (2) Người dùng quyết định bỏ qua ngày 26/12: phải khởi động lại máy đang bật BitLocker, và nhóm đã thử thật 8 kỹ thuật, trên mức tối thiểu 7. (3) Cần khởi động lại máy; phiên chính phụ trách ca này.

## Đã kiểm tra được mà không đụng máy

- **Hai máy khác nhau dùng được với mã hiện tại, không cần sửa.** `server.lab_tls --host <IP>` tạo được chứng chỉ cho địa chỉ IP; `install.ps1` đã có tham số `-Server` và `-ServerCert`. Chỉ `start_server.ps1` cố định `localhost` và 127.0.0.1, nên máy B dùng script riêng `bat_server_lan.ps1`.
- **Cơ sở của dự đoán M3-8a** (đọc registry và cấu hình trên máy này): service `OpenGuardKids` có kiểu khởi động Manual, do Task Scheduler bật. Cả `OpenGuardKids` lẫn `Schedule` đều không có trong danh sách `SafeBoot\Minimal` và `SafeBoot\Network`. Đây là suy luận, chưa phải kết quả đo.
- **BitLocker** đang bật ở C: và D:, tắt ở G:. Secure Boot đang bật.
- **Máy ảo Windows:** không phù hợp. Máy có 8 GB RAM (còn trống khoảng 0,8 GB lúc kiểm tra), Windows Home không có Hyper-V Manager, chưa cài VirtualBox hay VMware. Có sẵn WSL 2 (Ubuntu, đang tắt), có thể làm "máy B" nếu không mượn được laptop; khi đó phải ghi rõ server nằm trong máy ảo.

## Chạy thử công cụ đo (KHÔNG phải số liệu M5)

`thu_kho.py` chạy server và agent thật trong cùng một máy ở cổng tạm, "rút mạng" bằng cách ngắt cầu nối TCP 24,9 s. Hai script ghi đủ các mốc: giờ dùng tăng 24,5 s, DNS chặn 33/33 lần, 1 yêu cầu được xếp hàng và server nhận đúng 1 yêu cầu cùng `id`. Thời gian phục hồi trong lần này không đại diện cho mạng thật.

## Đề xuất sửa mã sản phẩm (chưa sửa)

1. `server/routes/commands.py`, hàm `commands`: khi agent ngắt đột ngột, `ws.close()` ném `WebSocketDisconnect`, còn mã chỉ bắt `RuntimeError`, nên server in ra một traceback dài. Lần chạy thử vẫn đồng bộ bình thường sau đó. Sửa: bắt thêm `WebSocketDisconnect` ở chỗ đóng. Phần này của TV3.
2. Nếu nhóm muốn hỗ trợ chính thức hai máy: thêm tham số địa chỉ cho `start_server.ps1`, thay vì dùng script đo riêng.
3. `agent/scripts/register_tray.ps1`: nếu tài khoản trẻ **đã đăng nhập sẵn từ trước khi cài** (chỉ chuyển người dùng, không đăng xuất), khay không tự mở. Gặp thật ngày 26/12: cài xong lúc 22:19, chuyển lại vào phiên BeThu3 cũ lúc 22:25:42, ở đó tới 22:28:39 mà không có cửa sổ; lúc 22:29 service đã dừng. Nguyên nhân suy ra từ mã: tác vụ khay chỉ chạy khi đăng nhập mới (`$trigger`), còn tác vụ bật service có thêm lúc nối lại phiên và mở khóa (`$back`). Service cũng không gọi mở khay khi chưa từng thấy khay. Đề xuất: thêm `$back` cho tác vụ khay. Cách tránh khi chưa sửa: đăng xuất hẳn tài khoản trẻ rồi đăng nhập lại.
4. **Service dừng dù khay đang chạy** (gặp thật 26/12). BeThu3 đăng nhập mới lúc 22:34:13, tiến trình khay chạy từ 22:34:14 và vẫn còn lúc 22:52, nhưng service đã dừng với mã thoát 0 và không ai bật lại. Giả thuyết, chưa chứng minh: tác vụ đã bật service từ lúc nối lại phiên cũ (22:33:39), nên hạn chờ khay 120 giây tính từ lúc đó; tới khi khay kịp kết nối thì service đã hết hạn chờ, còn lệnh `sc start` lúc đăng nhập mới không có tác dụng vì service đang chạy. Đề xuất: khi khay chạy mà không gặp service thì bật lại service, hoặc tính lại hạn chờ khi có đăng nhập mới.
5. **Thông báo chặn lặp lại làm trẻ khó chịu** (người đo phản ánh hai lần). Trong lúc đo, script hỏi `tiktok.com` liên tục và thông báo cứ hiện lại dù đã bấm "Em đã hiểu". Mã đặt khoảng cách 30 giây cho cùng một trang (`NOTICE_WINDOW` ở `dns_proxy.py`, `POPUP_REPEAT_SECONDS` ở `tray.py`). Ngoài đời, một ứng dụng chạy nền liên tục gọi trang bị chặn cũng sẽ gây ra như vậy. Đề xuất: sau khi trẻ bấm "Em đã hiểu", không hiện lại thông báo của đúng trang đó trong khoảng 10 đến 15 phút; vẫn chặn và vẫn ghi sự kiện.

## Lần đo không hợp lệ

`m5_rut_mang_lan1` đến `lan3` (22:36 đến 22:51): Wi-Fi có ngắt thật (nhật ký WLAN của Windows khớp), nhưng agent không chạy trong lúc đo, nên không dùng số liệu nào. Script khi đó chưa kiểm tra agent trước khi đo; đã sửa để từ chối đo nếu agent chưa sẵn sàng. Số liệu thô của các lần không hợp lệ (1, 2, 3 và lần 5 bị hủy) không đưa vào kho mã nguồn.

## Ghi chú các lần đo M5 hợp lệ

- Máy A và máy B là hai máy tính riêng, cùng Wi-Fi; "rút mạng" là tắt Wi-Fi ở máy A. Giờ ngắt và nối trong nhật ký WLAN của Windows khớp với script (lần 4: 23:01:45 và 23:04:01; lần 6: 23:08:45 và 23:10:32; lần 7: 23:11:57 và 23:14:00).
- Thời gian mất mạng có thể lệch vài trăm mili giây do nhịp đo 0,5 s, nên giờ dùng có thể nhỉnh hơn thời gian mất mạng.
- **Lần 4 service bị khựng:** DNS và bộ đếm giờ cùng đứng khoảng 10 giây (giây 18 đến 28) và khoảng 3 giây (giây 31 đến 35). Bộ đếm cũng đứng ngắn trước khi ngắt mạng (giây 9 đến 14), và lần 6, 7 không lặp lại, nên chưa kết luận được là do rút mạng. Nguyên nhân chưa rõ. Trong lúc đó không có lần nào cho qua trang bị chặn.
- Máy B còn nhận yêu cầu `ab8df956...` lúc 22:56:10, khi service chạy lại. Yêu cầu này có từ trước lần 4, nhiều khả năng là các lần bấm ở lần 1 đến 3, nên không tính vào kết quả.
- **Lần 5 hủy:** yêu cầu trước đó chưa được trả lời ở trang phụ huynh nên yêu cầu mới sẽ bị gộp; người đo dừng giữa chừng. Tệp vẫn giữ lại, không dùng số liệu.
