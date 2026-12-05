# Mô hình Mối đe dọa (Threat Model - STRIDE) — BeDuyAI

Tài liệu phân tích các mối đe dọa bảo mật theo mô hình **STRIDE** và đối chiếu kiểm soát an toàn cho hệ thống **BeDuyAI** (theo yêu cầu mục F5 & trang 7–9 của đề bài).

---

## 1. Bảng phân tích STRIDE (8 mối đe dọa)

| # | Loại (STRIDE) | Kịch bản tấn công / Mối đe dọa | Tác nhân | Biện pháp phòng chống trong hệ thống | Trạng thái hiện tại |
|---|---|---|---|---|---|
| 1 | **S — Spoofing** (Giả mạo) | Kẻ tấn công hoặc **chính trẻ** giả mạo request để gọi API của phụ huynh hoặc giả danh thiết bị khác gửi sự kiện giả. | Trẻ / Người ngoài | Phụ huynh xác thực bằng Argon2id + Cookie `HttpOnly`; Agent xác thực bằng Access Token (15 phút) gắn chặt với `device_id`; kiểm tra `device_id == token_device` ở `/agent/policy` và `/agent/events`. | Đã hiện thực trong `main.py` |
| 2 | **T — Tampering** (Sửa đổi dữ liệu) | Chặn bắt trên đường truyền (MITM) để sửa gói tin JSON chính sách từ Server gửi xuống Agent (ví dụ tăng `quota_minutes` lên 9999). | Trẻ / Kẻ tấn công trên LAN | Server ký đối tượng `policy` chuẩn hóa (`canonical_json`) bằng **HMAC-SHA256** với khóa bí mật `BEDUYAI_POLICY_KEY`; Agent kiểm tra chữ ký trước khi áp dụng. | Đã hiện thực trong `main.py`; TLS 1.2+ đang trong lộ trình hoàn thiện |
| 3 | **T — Tampering** (Sửa đổi cục bộ) | **Chính trẻ là người tấn công:** Lùi đồng hồ hệ thống Windows để kéo dài thời gian sử dụng hoặc sửa file cấu hình/cache của Agent. | Chính trẻ | Agent dùng đồng hồ đơn điệu (*monotonic clock*) và đối chiếu thời gian Server; thư mục cấu hình/cache giới hạn quyền ghi cho `SYSTEM`/`Administrators`, tài khoản trẻ là Standard User. | Thiết kế ở Agent; cần kiểm thử ACL trên máy Windows sạch |
| 4 | **R — Repudiation** (Chối bỏ) | Phụ huynh hoặc người dùng phủ nhận đã thay đổi chính sách, xóa dữ liệu hoặc gỡ thiết bị. | Phụ huynh / Admin | Bảng `audit_log` ghi lại dấu thời gian UTC (`ts`), `user_id`, `action` (`login`, `policy_updated`, `device_added`, `device_removed`, `events_deleted`, `pairing_code_created`). | Đã hiện thực trong `main.py` (cần bổ sung ghi IP & giá trị cũ/mới chi tiết hơn) |
| 5 | **I — Information Disclosure** (Lộ thông tin) | Lộ mật khẩu khi bị rò rỉ DB, hoặc khai thác **IDOR** (đổi `device_id` trong URL/JSON để xem sự kiện thiết bị nhà khác). | Kẻ tấn công / Người dùng khác | Mật khẩu băm **Argon2id** (có salt); mọi truy vấn `/events`, `/devices`, `/agent/...` đều kiểm tra `owner_id = user["id"]` ở tầng SQL (trả `403`/`404` nếu sai chủ). | Đã hiện thực trong `main.py` |
| 6 | **I — Information Disclosure** (Nghe lén mạng) | Nghe lén gói tin HTTP trên mạng Wi-Fi/LAN để lấy trộm Cookie phiên đăng nhập hoặc Bearer Token. | Kẻ tấn công cùng mạng | Bắt buộc dùng **HTTPS (TLS 1.2+)** kèm ghim chứng chỉ (*certificate pinning*) trên Agent khi triển khai thực tế. | Chưa bật TLS ở bản lab (`http://`), đã ghi nhận trong `README.md` |
| 7 | **D — Denial of Service** (Từ chối dịch vụ) | Gửi hàng loạt sự kiện trùng lặp để làm tràn DB, hoặc đoán bừa mã ghép đôi 8 ký tự (brute-force), hoặc kết thúc tiến trình Agent. | Trẻ / Kẻ tấn công | Chống trùng sự kiện bằng `event_hash UNIQUE` + `INSERT OR IGNORE`, giới hạn tối đa 100 sự kiện/lô; mã ghép đôi dùng 1 lần (`UPDATE ... used = 1`) và hết hạn 10 phút; Agent chạy dưới quyền `LocalSystem` với Service Recovery. | Đã hiện thực chống trùng & giới hạn lô; cần bổ sung rate-limit đoán mã ghép đôi |
| 8 | **E — Elevation of Privilege / Abuse** (Lạm dụng thành **Stalkerware**) | **Sản phẩm bị lạm dụng để theo dõi người lớn (stalkerware):** Người cài đặt bật chế độ ẩn để theo dõi lén người khác. | Người dùng xấu | Nguyên tắc thiết kế minh bạch: **không có chế độ ẩn**, luôn hiển thị Tray UI trên màn hình người dùng; nếu không hiển thị được biểu tượng thì Agent phải tự dừng; trẻ được xem nhật ký thay đổi và màn hình *"Hôm nay em đã dùng gì"*. | Thiết kế bắt buộc trong kiến trúc Agent & Dashboard |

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
