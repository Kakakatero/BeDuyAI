# Chính sách Quyền riêng tư & Dữ liệu — BeDuyAI

Tài liệu này mô tả toàn bộ dữ liệu được thu thập, lưu trữ, mã hóa và xóa trong hệ thống **BeDuyAI** theo yêu cầu F3 và F5 của đề bài (đã cập nhật khớp với `server/main.py` trên nhánh `tich-hop`).

---

## 1. Bảng đặc tả dữ liệu (Dành cho đánh giá kỹ thuật)

| Nhóm dữ liệu / Bảng SQLite | Lưu ở đâu | Mục đích sử dụng | Thời hạn lưu trữ | Ai xem được |
|---|---|---|---|---|
| **Tài khoản (`users`: `email`, `password_hash`, `role`, `parent_id`)** | `server/` (`beduyai.db`) | Đăng nhập và phân quyền 3 vai trò (`parent`, `child`, `admin`). Mật khẩu băm **Argon2id** (có salt), tối thiểu 10 ký tự. | Đến khi phụ huynh xóa tài khoản (`DELETE /me`) | Chỉ chủ tài khoản; admin chỉ xem thống kê hệ thống (`/admin/overview`) |
| **Chống dò mật khẩu (`login_failures`)** | `server/` (`beduyai.db`) | Ghi nhận số lần đăng nhập sai theo email để khóa tạm 15 phút sau 5 lần sai liên tiếp. | Xóa khi đăng nhập đúng hoặc xóa tài khoản | Chỉ hệ thống server |
| **Lần thử theo địa chỉ IP (`login_attempts`: `ip`, `ts`)** | `server/` (`beduyai.db`) | Đếm số lần đăng nhập sai từ một địa chỉ IP để chặn dò mật khẩu. | Chỉ tính trong 15 phút; bản ghi cũ được dọn ở lần ghi sau hoặc mỗi 6 giờ | Chỉ hệ thống server |
| **Phiên đăng nhập (`sessions`: `token`, `user_id`, `expires_at`, `csrf`)** | `server/` (`beduyai.db`) & Cookie trình duyệt (`HttpOnly`, `SameSite=Lax`, `Secure` khi HTTPS) | Duy trì đăng nhập web (HTTP stateless) và xác thực mã chống **CSRF** (`X-CSRF-Token`) cho mọi thao tác ghi. | 12 giờ (hoặc đến khi gọi `POST /logout`) | Chỉ hệ thống server |
| **Mã ghép đôi (`pairing_codes`: `code_hash`, `owner_id`, `expires_at`, `used`)** | `server/` (`beduyai.db`) | Ghép đôi máy trẻ vào tài khoản phụ huynh bằng mã 8 ký tự (điểm ghi nhận sự đồng ý của phụ huynh). Lưu dạng băm SHA-256. | 10 phút, dùng 1 lần | Server (phụ huynh chỉ thấy mã gốc khi tạo) |
| **Thiết bị & Token (`devices`, `device_tokens`)** | `server/` (`beduyai.db`) & bộ nhớ cục bộ của Agent | Quản lý thiết bị thuộc phụ huynh, theo dõi `last_seen`, `applied_version`, `child_id` và xác thực agent bằng token. | Access token: 15 phút; Refresh token: 30 ngày (dùng 1 lần); gỡ máy qua `DELETE /devices/{id}` thu hồi toàn bộ token | Phụ huynh sở hữu thiết bị |
| **Chính sách (`policies`: `daily_limit_minutes`, `weekend_limit_minutes`, `blocked_domains`, `blocked_apps`, `blocked_categories`, `safesearch`, `app_budgets`, `schedule_json`, `version`)** | `server/` (`beduyai.db`) & bản sao đệm trên Agent | Áp giới hạn giờ ngày thường/cuối tuần, lịch tuần 7×48, ứng dụng và tên miền chặn; ký **HMAC-SHA256** khi gửi xuống Agent. | Đến khi phụ huynh sửa hoặc xóa tài khoản | Phụ huynh (xem/sửa) và Trẻ (chỉ xem trên giao diện minh bạch) |
| **Sự kiện hoạt động (`events`: đúng 7 trường chuẩn `ts`, `device_id`, `child_id`, `type`, `subject`, `duration_sec`, `policy_id` + `event_hash`)** | `server/` (`beduyai.db`) & hàng đợi cục bộ trên Agent | Ghi nhận thời gian dùng, tên ứng dụng hoặc tên miền (không lưu URL đầy đủ), lần chặn và yêu cầu xin thêm giờ. | Tự động xóa sau **90 ngày**; phụ huynh có thể xóa ngay cả hai phía qua `DELETE /events` (gửi lệnh `wipe_data` cho Agent) | Phụ huynh sở hữu và Trẻ (màn hình *"Hôm nay em đã dùng gì"*) |
| **Tổng thời gian mỗi ngày (`usage_daily`: `device_id`, `day`, `used_sec`)** | `server/` (`beduyai.db`) | Tính số phút đã dùng và còn lại trong ngày, vẽ báo cáo. | Tự động xóa sau **90 ngày**; xóa ngay cùng lúc với sự kiện qua `DELETE /events` | Phụ huynh sở hữu và Trẻ |
| **Giờ theo nhóm ứng dụng (số giây của nhóm học tập, trò chơi, giải trí trong ngày)** | Chỉ trên máy trẻ (`agent_cache.db`), không gửi lên máy chủ | Áp ngân sách riêng của từng nhóm. Để biết nhóm nào đang dùng, agent đọc mã tiến trình của cửa sổ ở trước, không đọc tiêu đề hay nội dung cửa sổ. | Về 0 khi sang ngày mới | Trẻ (ở biểu tượng khay) |
| **Lệnh khẩn (`commands`)** | `server/` (`beduyai.db`) | Lưu trạng thái lệnh gửi qua WebSocket `/ws/agent` (`lock_now`, `add_time`, `wipe_data`), có chữ ký HMAC và gửi bù khi máy con nối lại. | Tự động xóa sau **90 ngày**, hoặc khi gỡ máy | Phụ huynh sở hữu và Agent của thiết bị đó |
| **Nhật ký kiểm toán (`audit_log`: `ts`, `user_id`, `action`, `detail`, `ip`)** | `server/` (`beduyai.db`) | Ghi nhận mọi thao tác quan trọng kèm địa chỉ IP và giá trị cũ/mới; trường nhạy cảm được **mã hóa AES-GCM**. | Tự động xóa sau **90 ngày**, hoặc khi xóa tài khoản (`DELETE /me`) | Phụ huynh và Trẻ (ẩn các mục đăng nhập/đăng ký riêng của bố mẹ) |

> **Cam kết minh bạch & Không có chế độ ẩn (F5):**
> * BeDuyAI **không có chế độ ẩn (stealth mode)**, không chụp ảnh màn hình, không ghi phím bấm (keylogger), không đọc tin nhắn và không lưu URL đầy đủ.
> * Biểu tượng khay hệ thống (Tray UI) luôn hiển thị trên máy trẻ.
> * Chỉ dùng cho trẻ mình giám hộ hợp pháp, không cài lên thiết bị của người lớn khác.

---

## 2. Phiên bản dành cho trẻ đọc ("Vì sao có BeDuyAI trên máy của em?")

Chào em! **BeDuyAI** là công cụ giúp em và ba mẹ cùng thống nhất giờ dùng máy tính một cách công bằng và rõ ràng — **không phải phần mềm theo dõi lén**.

* **Phần mềm có ghi lại gì không?**
  * Có, nhưng chỉ ghi vừa đủ: **em mở ứng dụng nào**, **tên trang web** (ví dụ `wikipedia.org`, không lưu chi tiết nội dung hay đường dẫn bài viết), và **tổng thời gian đã dùng** trong ngày.
  * Phần mềm **không** chụp màn hình, **không** đọc tin nhắn, **không** ghi mật khẩu hay những gì em gõ.
* **Ai xem được dữ liệu này?**
  * Chỉ có **ba mẹ của em** và **chính em** (qua màn hình *"Hôm nay em đã dùng gì"*).
  * Mỗi khi ba mẹ đổi giờ chơi hoặc danh sách chặn, hệ thống đều ghi lại trong mục **Ai đổi quy tắc?** để em biết rõ.
* **Dữ liệu giữ bao lâu?**
  * Lịch sử hoạt động tự xóa sau **90 ngày**. Ba mẹ cũng có nút xóa toàn bộ dữ liệu trên cả máy chủ lẫn máy của em.
* **Em có thể lên tiếng không?**
  * Có! Khi sắp hết giờ, máy sẽ nhắc trước để em kịp lưu bài, và em có thể bấm **Xin thêm giờ** để gửi lời nhắn tới ba mẹ.
