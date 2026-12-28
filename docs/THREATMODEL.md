# Mô hình Mối đe dọa (Threat Model - STRIDE) — BeDuyAI

Tài liệu phân tích các mối đe dọa bảo mật theo mô hình **STRIDE** và đối chiếu kiểm soát an toàn cho hệ thống **BeDuyAI** (theo yêu cầu mục F5 & trang 7–9 của đề bài).

---

## 1. Bảng phân tích STRIDE (10 mối đe dọa)

| # | Loại (STRIDE) | Kịch bản tấn công / Mối đe dọa | Tác nhân | Biện pháp phòng chống trong hệ thống | Trạng thái hiện tại |
|---|---|---|---|---|---|
| 1 | **S — Spoofing** (Giả mạo) | Kẻ tấn công hoặc **chính trẻ** giả mạo request để gọi API của phụ huynh hoặc giả danh thiết bị khác gửi sự kiện giả. | Trẻ / Người ngoài | Phụ huynh xác thực bằng Argon2id + Cookie `HttpOnly`; Agent xác thực bằng Access Token (15 phút) gắn chặt với `device_id`; kiểm tra `device_id == token_device` ở `/agent/policy` và `/agent/events`. | Đã hiện thực trong `server/main.py` |
| 2 | **T — Tampering** (Sửa đổi dữ liệu) | Chặn bắt trên đường truyền (MITM) để sửa gói tin JSON chính sách từ Server gửi xuống Agent (ví dụ tăng `quota_minutes` lên 9999). | Trẻ / Kẻ tấn công trên LAN | Server ký đối tượng `policy` chuẩn hóa (`canonical_json`) bằng **HMAC-SHA256** với khóa bí mật `BEDUYAI_POLICY_KEY`; Agent kiểm tra chữ ký trước khi áp dụng. | Đã hiện thực: ký ở `server/main.py`, kiểm tra ở `agent/agent_service.py` (`verify_hmac`). Khóa HMAC còn nằm trên máy trẻ, nên đổi sang chữ ký khóa công khai |
| 3 | **T — Tampering** (Sửa đổi cục bộ) | **Chính trẻ là người tấn công:** Lùi đồng hồ hệ thống Windows để kéo dài thời gian sử dụng hoặc sửa file cấu hình/cache của Agent. | Chính trẻ | Agent đo giờ bằng đồng hồ đơn điệu (*monotonic clock*), lấy ngày giờ theo header `Date` của máy chủ mỗi 60 giây và cảnh báo khi giờ Windows lệch quá 5 phút. Cache, token và log nằm trong thư mục `private` chỉ `SYSTEM`/`Administrators` đọc được; tài khoản trẻ là Standard User nên không đổi được giờ Windows. | Đã đo ngày 28/12: lùi 3 giờ, lùi 1 ngày, tiến 1 ngày đều không được thêm giờ (M6). Còn lại: khởi động máy khi không có mạng thì agent phải tin giờ Windows, lúc đó chỉnh tiến 1 ngày vẫn được quota mới. Chưa thử quyền thư mục bằng tài khoản trẻ |
| 4 | **R — Repudiation** (Chối bỏ) | Phụ huynh hoặc người dùng phủ nhận đã thay đổi chính sách, xóa dữ liệu hoặc gỡ thiết bị. | Phụ huynh / Admin | Bảng `audit_log` ghi thời điểm UTC, `user_id`, hành động. Mọi mục đều kèm IP; đổi quy tắc và gắn máy với bé có thêm giá trị cũ và mới. IP, giá trị cũ và mới được mã hóa AES-256-GCM khi có `BEDUYAI_DATA_KEY`. Trẻ xem được nhật ký này. | Đã hiện thực trong `server/main.py`, có test (`test_every_audit_entry_has_ip`) |
| 5 | **I — Information Disclosure** (Lộ thông tin) | Lộ mật khẩu khi bị rò rỉ DB, hoặc khai thác **IDOR** (đổi `device_id` trong URL/JSON để xem sự kiện thiết bị nhà khác). | Kẻ tấn công / Người dùng khác | Mật khẩu băm **Argon2id** (có salt); mọi truy vấn `/events`, `/devices`, `/agent/...` đều kiểm tra `owner_id = user["id"]` ở tầng SQL (trả `403`/`404` nếu sai chủ). | Đã hiện thực trong `server/main.py` |
| 6 | **I — Information Disclosure** (Nghe lén mạng) | Nghe lén gói tin HTTP trên mạng Wi-Fi/LAN để lấy trộm Cookie phiên đăng nhập hoặc Bearer Token. | Kẻ tấn công cùng mạng | Máy chủ chạy **HTTPS/WSS (TLS 1.2+)** bằng chứng chỉ do CA của nhóm ký; agent chỉ tin CA đó (`server_ca_file`), gặp chứng chỉ khác thì dừng trước khi gửi token. | Đã hiện thực, có test từ chối chứng chỉ lạ, sai tên, hết hạn (`agent/test_tls.py`). `server_url` mặc định trong `agent/config.json` vẫn là `http://127.0.0.1:8000`, phải đổi sang `https://` khi cài trên máy khác |
| 7 | **D — Denial of Service** (Từ chối dịch vụ) | Gửi hàng loạt sự kiện trùng lặp để làm tràn DB, hoặc đoán bừa mã ghép đôi 8 ký tự (brute-force), hoặc kết thúc tiến trình Agent. | Trẻ / Kẻ tấn công | Chống trùng bằng `event_hash UNIQUE` + `INSERT OR IGNORE`, tối đa 100 sự kiện/lô; mã ghép đôi dùng 1 lần, hết hạn sau 10 phút, một IP nhập sai 20 lần trong 15 phút thì bị chặn; Agent chạy bằng `LocalSystem` với Service Recovery. | Đã hiện thực chống trùng, giới hạn lô và giới hạn đoán mã. Chưa thử Windows tự bật lại service |
| 8 | **E — Elevation of Privilege / Abuse** (Lạm dụng thành **Stalkerware**) | **Sản phẩm bị lạm dụng để theo dõi người lớn (stalkerware):** Người cài đặt bật chế độ ẩn để theo dõi lén người khác. | Người dùng xấu | **Không có chế độ ẩn**: Tray UI luôn hiện, không hiện được biểu tượng thì Tray UI tự thoát. Tray UI im lặng quá 15 giây thì Agent ngừng ghi trang web và ứng dụng đã dùng, mở lại Tray UI, nhưng vẫn chặn và đếm giờ để trẻ không thoát luật bằng cách tắt biểu tượng. Trẻ xem được nhật ký thay đổi và màn hình *"Hôm nay em đã dùng gì"*. | Đã hiện thực, có test (`agent/test_private_data.py`, `agent/test_tray_guard.py`). Chưa thử mở lại Tray UI khi chạy dạng service. Đề ghi agent phải tự dừng: nhóm cần chốt và ghi lý do ở mục 4.3 |
| 9 | **E — Elevation of Privilege** (Leo thang quyền) | **Chính trẻ là người tấn công:** Sửa file `.py` hoặc `blocked_domains.json` trong thư mục cài Agent. Service chạy bằng `SYSTEM` nên mã của trẻ cũng chạy bằng quyền cao nhất. | Chính trẻ | Cài Agent và Python vào `C:\Program Files`, nơi nhóm Users chỉ được đọc; kiểm tra lại bằng `icacls` (`agent/README.md` mục 5). | Ngày 05/12 xác nhận thư mục trên ổ `D:` cho Users ghi (M3 mục 12). Chưa thử bản cài trong `C:\Program Files` |
| 10 | **S — Spoofing** (Giả mạo cục bộ) | **Chính trẻ là người tấn công:** Một chương trình khác đọc `local_token`, tắt Tray UI rồi báo thay với service rằng không ai chạm máy, để không bị đếm giờ và không bị khóa. | Chính trẻ | Token chỉ chặn được trang web lạ và máy khác, vì Tray UI chạy bằng tài khoản của trẻ nên trẻ đọc được token. Hướng sửa: service tự kiểm tra việc rảnh tay và khóa máy, không dựa vào Tray UI. | **Chưa vá.** Thử mô phỏng ngày 28/12: Agent ngừng đếm giờ và không khóa (`docs/measurements/m3/20261228-tray-gia`) |

---

## 2. Checklist kiểm soát bảo mật (tham chiếu OWASP ASVS)

| Hạng mục | Yêu cầu | Trạng thái trong `main.py` |
|---|---|---|
| Băm mật khẩu | Argon2id hoặc scrypt | Đạt (`argon2.PasswordHasher`) |
| Phiên làm việc | Cookie `HttpOnly`, `SameSite=Lax`, hủy phiên khi logout | Đạt (`sessions` table + `delete_cookie`) |
| Chống IDOR | Kiểm tra quyền sở hữu ở tầng truy vấn SQL | Đạt (`WHERE owner_id = ?`) |
| Chống CSRF & Rate Limit | Token CSRF cho thao tác ghi, khóa tạm sau 5 lần sai | Cần bổ sung thêm ở bản hoàn thiện |
| Kênh truyền | TLS 1.2+ & Certificate Pinning | Đang hoàn thiện (hiện chạy HTTP ở lab) |
| Dữ liệu nhạy cảm | Mã hóa trường nhạy cảm bằng AES-GCM | Đang hoàn thiện |
