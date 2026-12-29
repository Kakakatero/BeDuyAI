# AI_USAGE - phần của Trình (máy chủ, bản đầu của web, bảo mật, tích hợp)

## 1. Công cụ

- Claude (Anthropic), dùng qua ứng dụng Claude trên máy Mac của Trình, từ 11/2026 đến 12/2026. Trong tháng 12 có dùng model Claude Opus 5.6.
- Phần lớn mã nguồn máy chủ, bộ test và bản đầu của giao diện web do AI viết theo yêu cầu của Trình. Trình chạy thử, phản hồi, quyết định và commit.

## 2. Cách làm việc với AI

- Chia thành từng việc nhỏ, mỗi việc một commit (ví dụ mã ghép đôi `34df937`, token thiết bị `adfb738`, WebSocket `4af70e9`, CSRF `cb79097`, HTTPS `08ea209`).
- AI viết code và test, giải thích bằng tiếng Việt. Trình áp vào máy, chạy `pytest`, chạy thử trên trình duyệt rồi mới commit và push.
- Chỗ nào chưa hiểu (HMAC, cookie, token, CSRF, TLS, WebSocket) Trình hỏi lại.
- Khóa bí mật (`.env`, `certs/`) không đưa vào Git. Khóa ký quy tắc không gửi cho AI.

## 3. AI đã làm gì

| Phần | AI làm | Trình làm |
|---|---|---|
| Máy chủ `server/main.py`: API, SQLite, ghép đôi, token, quy tắc có chữ ký, nhận sự kiện, WebSocket, báo cáo, tài khoản con, quản trị | Viết code theo từng việc | Đặt yêu cầu theo đề, chạy máy chủ, thử qua web, commit |
| Bảo mật F5: Argon2id, khóa sau 5 lần sai, CSRF, TLS với CA của nhóm, AES-GCM cho nhật ký | Đề xuất cách làm, viết code và test | Tạo khóa và chứng chỉ trên máy mình, giữ khóa, thử kết nối https từ máy Windows |
| Giao diện web `dashboard/`: bản đầu; sau khi Duy nối API thì chỉnh lại bố cục, màu, chữ | Viết HTML/CSS/JS | Xem trên màn hình thật, chỉ ra chỗ chưa ổn, chọn hướng sửa |
| Tích hợp ba phần vào nhánh `tich-hop`, sắp thư mục theo đề | Soạn bản vá và lệnh | Áp bản vá, chạy test, push |
| Agent: giao diện popup, xóa cache DNS khi quy tắc đổi (`c2e013e`, `ed97ba7`) | Viết code và test | Phát hiện vấn đề khi chạy trên máy Windows, yêu cầu sửa |
| Test `tests/test_server.py` (97), `tests/test_tich_hop.py` (5) | Viết test | Chạy trên máy Mac, đọc kết quả |
| Tài liệu: `README.md`, `docs/GIAO-TIEP-AGENT.md`, sườn báo cáo, nháp mục 2.3, 3.1, 3.2, 4.1 và hình của các mục này | Soạn nháp, vẽ hình | Đặt yêu cầu bám theo đề, chọn cách chia chương |

## 4. Kiểm chứng phần AI viết

- 102 test tự động (`python -m pytest tests`) đều qua trên máy Mac của Trình, lần chạy gần nhất là tối 28/12.
- Cài agent từ đầu trên một máy Windows 10 Pro chưa có Python, Git và BeDuyAI (26/12); 61 test của agent đều qua. Tối 28/12 chạy lại trên bản mới: 119 test đều qua.
- Chạy thật hai máy qua https trong mạng LAN (26/12): ghép đôi được, khóa máy từ web được, chặn và bỏ chặn tên miền được.
- Cũng trong lần thử đó, khóa HMAC trên máy Windows bị dán sai: agent từ chối lệnh và web báo "chữ ký HMAC sai". Dán lại đúng khóa thì lệnh chạy. Điều này cho thấy bước kiểm chữ ký hoạt động thật.

## 5. Chỗ chưa đúng và cách phát hiện

- Chặn lại một trang vừa bỏ chặn thì không có tác dụng ngay. Trình thấy khi thử trên máy Windows; nguyên nhân là cache DNS. Đã sửa ở `ed97ba7`: agent xóa cache DNS của Windows khi quy tắc đổi và giới hạn TTL 30 giây. Trang đang mở sẵn vẫn cần đóng trình duyệt.
- `pip install` lỗi `UnicodeDecodeError` trên máy Windows mới vì `agent/requirements.txt` có chú thích tiếng Việt. Đã sửa ở `c2e013e` bằng cách khai báo UTF-8 ở dòng đầu.
- Giao diện AI làm ra có chỗ chưa dùng được: thanh menu phải cuộn, trang nhật ký lệch dòng, màu chói, lộ từ kỹ thuật với phụ huynh. Trình xem trên màn hình thật, chỉ ra và yêu cầu sửa trước khi commit `fb668c1`.
- Nhật ký thiếu địa chỉ IP ở các mục tạo mã ghép, thêm máy, ghép máy, gửi lệnh và kết quả lệnh, dù đề bắt buộc. Trí ghi nhận khi cập nhật bảng STRIDE ngày 28/12. Đã sửa và thêm test `test_every_audit_entry_has_ip`; test này đỏ với code cũ.

## 5b. Phần AI viết ngày 29/12

Claude viết ngân sách giờ theo nhóm ứng dụng, lệnh gỡ cài đặt bằng mật khẩu phụ huynh, bảng xếp 6 nhóm phân loại theo đề và test đi kèm (`agent/group_budget.py`, `agent/go_cai_dat.py`, `server/phan_loai.py`, các phần liên quan trong `main.py`, `agent_service.py`, `app_monitor.py`, `tray_ui.py`, `dashboard/app.js`). Test tự động đạt trên máy Linux với thư viện Windows giả lập; trên Windows 10 thật 136 test đạt.

## 6. Đo trên hai máy ngày 28 và 29/12, và phần chưa kiểm chứng

AI hướng dẫn từng bước, Trình thao tác trên hai máy và gửi lại ảnh, nhật ký để đối chiếu. Kết quả nằm ở `docs/measurements/M4_M5_hai_may.md`:

- Lệnh khẩn qua Wi-Fi và HTTPS: 30/30 mẫu, p95 là 286 ms.
- Mất mạng, máy chủ dừng, agent bị tắt: agent vẫn giữ quy tắc và tự nối lại; service tự bật lại sau 5,7 giây.
- Quy tắc mới qua Wi-Fi: 30/30 mẫu, p95 là 50,3 giây.
- Khóa màn hình thật: khoảng 2,7 giây khi bấm trên web, khoảng 3,4 giây khi hết ô lịch, mỗi phép một lần.
- Xóa dữ liệu ở cả hai bên; thử phá agent bằng một tài khoản Windows thường dành riêng cho trẻ.

Chưa kiểm chứng:

- Gỡ cài đặt bằng mật khẩu phụ huynh trên máy thật.
