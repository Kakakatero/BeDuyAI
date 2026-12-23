# Chính sách Quyền riêng tư & Dữ liệu — BeDuyAI

Tài liệu này mô tả toàn bộ dữ liệu được thu thập, lưu trữ và xử lý trong hệ thống **BeDuyAI** (theo yêu cầu mục F3 & trang 9 của đề bài).

---

## 1. Bảng đặc tả dữ liệu (Dành cho đánh giá kỹ thuật)

| Trường / Nhóm dữ liệu | Lưu ở đâu | Mục đích sử dụng | Thời hạn lưu trữ | Ai xem được |
|---|---|---|---|---|
| **Tài khoản phụ huynh** (`users.email`, `users.password_hash`) | Server (`beduyai.db`) | Đăng nhập, xác thực phụ huynh và liên kết thiết bị. Mật khẩu được băm bằng Argon2id (kèm salt), không lưu bản rõ. | Đến khi phụ huynh xóa tài khoản (`DELETE /me`) | Chỉ phụ huynh sở hữu tài khoản |
| **Phiên đăng nhập web** (`sessions.token`, `expires_at`) | Server (`beduyai.db`) & Cookie trình duyệt (`HttpOnly`, `SameSite=Lax`) | Duy trì trạng thái đăng nhập cho trình duyệt (vì HTTP là stateless). | 12 giờ (hoặc đến khi đăng xuất `POST /logout`) | Chỉ hệ thống Server kiểm tra phiên |
| **Mã ghép đôi** (`pairing_codes.code_hash`, `expires_at`, `used`) | Server (`beduyai.db`) | Ghép đôi thiết bị mới của trẻ vào tài khoản phụ huynh mà không cần nhập mật khẩu cha mẹ trên máy trẻ. Lưu dạng băm SHA-256. | 10 phút, dùng 1 lần | Server (phụ huynh chỉ thấy mã gốc lúc tạo trong 10 phút) |
| **Định danh & Token thiết bị** (`devices.device_id`, `last_seen`, `applied_version`, `device_tokens.token_hash`) | Server (`beduyai.db`) & bộ nhớ cục bộ của Agent | Xác thực thiết bị hợp lệ, theo dõi trạng thái trực tuyến (nhịp tim, ngưỡng 90 giây) và phiên bản chính sách đang áp. | Access token: 15 phút; Refresh token: 30 ngày; Device: đến khi gỡ (`DELETE /devices/{id}`) | Phụ huynh sở hữu thiết bị |
| **Chính sách sử dụng** (`policies`: `daily_limit_minutes`, `weekend_limit_minutes`, `blocked_domains`, `schedule_json`, `version`) | Server (`beduyai.db`) & bản sao đệm trên Agent | Lưu hạn mức thời gian ngày thường/cuối tuần, lịch tuần 7×48 và danh sách tên miền chặn; ký HMAC-SHA256 khi gửi xuống Agent. | Đến khi phụ huynh sửa hoặc xóa tài khoản | Phụ huynh (xem/sửa) và Trẻ (chỉ xem trên giao diện minh bạch) |
| **Sự kiện hoạt động** (`events`: `ts`, `device_id`, `child_id`, `type`, `subject`, `duration_sec`, `policy_id`, `event_hash`) | Server (`beduyai.db`) & hàng đợi cục bộ trên Agent | Ghi nhận thời lượng dùng, tên ứng dụng hoặc tên miền cấp hai (không lưu URL đầy đủ), cảnh báo hạn mức, yêu cầu mở khóa để hiển thị báo cáo minh bạch. | Mục tiêu thiết kế: tối đa 90 ngày; phụ huynh có thể xóa ngay bất cứ lúc nào (`DELETE /events`) | Phụ huynh và Trẻ (màn hình "Hôm nay em đã dùng gì") |
| **Nhật ký kiểm toán** (`audit_log`: `ts`, `user_id`, `action`, `detail`) | Server (`beduyai.db`) | Ghi lại các thao tác quan trọng (đăng nhập, thêm/gỡ thiết bị, sửa chính sách, tạo mã ghép đôi, xóa sự kiện) để đảm bảo minh bạch. | Đến khi xóa tài khoản (`DELETE /me`) | Phụ huynh và Trẻ (nguyên tắc minh bạch) |

> **Lưu ý về thu gọn dữ liệu:** Hệ thống chỉ lưu **tên ứng dụng** hoặc **tên miền cấp hai** trong trường `subject`, tuyệt đối không lưu URL đầy đủ, không chụp ảnh màn hình, không ghi phím bấm (keylogger).

---

## 2. Phiên bản dành cho trẻ đọc ("Vì sao có BeDuyAI trên máy của em?")

Chào em! **BeDuyAI** là công cụ giúp em và ba mẹ cùng thống nhất giờ dùng máy tính một cách công bằng và rõ ràng — **không phải phần mềm theo dõi lén**.

* **Ứng dụng có ghi lại gì không?**
  * Có, ứng dụng chỉ ghi lại **em đã mở app nào**, **truy cập tên trang web nào** (ví dụ `wikipedia.org`, không lưu chi tiết em xem bài nào), và **tổng thời gian đã dùng** trong ngày.
  * Ứng dụng **không** chụp màn hình, **không** đọc tin nhắn, **không** ghi lại mật khẩu hay những gì em gõ.
* **Ai xem được thông tin này?**
  * Chỉ có **ba mẹ của em** và **chính em** (qua màn hình *"Hôm nay em đã dùng gì"*).
  * Khi ba mẹ thay đổi giờ chơi hoặc danh sách trang web bị chặn, hệ thống đều ghi lại trong **Nhật ký** để em cũng biết khi nào có thay đổi.
* **Em có thể xin thêm giờ không?**
  * Có! Khi sắp hết giờ, ứng dụng sẽ báo trước để em kịp lưu bài, và em có thể bấm nút gửi yêu cầu xin thêm giờ tới ba mẹ.
