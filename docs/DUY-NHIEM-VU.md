# Hồ sơ thực hiện nhiệm vụ của Duy – Giao diện Web & Tài liệu (BeDuyAI)

Mục tiêu sản phẩm: **Giúp cha mẹ cùng con đặt giờ dùng máy tính một cách minh bạch.**  
Thành viên phụ trách: **Duy** · Người rà soát: **Trình** (bài viết) / **Trí** (tích hợp) · Nhánh làm việc hiện tại: `tich-hop`.  
Thư mục giao diện hiện hành: `dashboard/` (đã chuyển từ `dist/` sang `dashboard/` khi sắp xếp theo đề bài).

---

## 1. T1-21: Đọc `dashboard/app.js` & Sơ đồ thao tác

### 1.1. Cấu trúc `dashboard/app.js` và `dashboard/data.js`
* **`dashboard/data.js` (`window.BeDuyData`):** Khởi tạo dữ liệu mẫu ban đầu cho bản xem trước khi chưa đăng nhập (hồ sơ trẻ, yêu cầu, ứng dụng, tên miền, nhật ký, sự kiện).
* **`dashboard/app.js` chia làm 4 phần rõ ràng:**
  1. **Tầng giao tiếp API (`csrfToken`, `parseApiError`, `api`, `syncFromServer`):** Mọi yêu cầu gọi FastAPI đều gửi kèm cookie phiên (`credentials: 'same-origin'`) và header `X-CSRF-Token` (đọc từ cookie `csrf_token`) cho các thao tác ghi.
  2. **State & tính toán:** Tách bạch dữ liệu thật (`server`) và dữ liệu xem trước (`state`). Hàm `used()`, `serverBonus()`, `quota()`, `remaining()`, `serverRequests()` tính trực tiếp từ API thật.
  3. **Render giao diện theo route:** Gồm các trang cho cha mẹ (`dashboard`, `profiles`, `schedulePage`, `appsPage`, `webPage`, `requestsPage`, `reportsPage`, `auditPage`, `privacyPage`, `account`), các trang cho trẻ (`childPage`, `child-report`, `child-audit`, `aboutPage`) và trang `adminPage`. Mọi chuỗi động đều qua `esc()` để chống XSS.
  4. **Sự kiện & điều hướng hash:** Lắng nghe `click` (`data-action`), `submit`, hộp thoại `<dialog id="modal">`, lưới lịch tuần 7×48 và `window.onhashchange`.

### 1.2. Sơ đồ thao tác người dùng

```mermaid
flowchart TD
    A["Mở Dashboard (#home)"] --> B{"Kiểm tra phiên GET /me"}
    B -- "401 Chưa đăng nhập" --> C["#login: Đăng ký (POST /register) / Đăng nhập (POST /login)"]
    C --> D{"Vai trò trong /me"}
    B -- "200 Hợp lệ" --> D

    D -- "parent" --> E["#profiles: Tạo mã ghép POST /pairing-codes, xem GET /devices, gắn bé, quản lý tài khoản con"]
    D -- "parent" --> F["#schedule: Lưu Quota ngày/cuối tuần & Lịch 7x48 ô (PUT /policy)"]
    D -- "parent" --> G["#apps & #web: Chặn ứng dụng, 6 nhóm nội dung, SafeSearch, tên miền (PUT /policy)"]
    D -- "parent" --> H["#dashboard / #requests: Khóa ngay, Cộng +15p qua POST /devices/{id}/commands (WebSocket)"]
    D -- "parent" --> I["#reports: Báo cáo 1/7/35 ngày (GET /reports/summary) & Xuất CSV (GET /reports/export.csv)"]
    D -- "parent" --> J["#audit & #privacy: Xem nhật ký GET /audit & Xóa 2 bước DELETE /events (wipe_data), DELETE /me"]
    D -- "child" --> K["#child / #child-report / #child-audit: Xem GET /child/today & GET /child/audit"]
    D -- "admin" --> L["#admin: Xem thống kê hệ thống GET /admin/overview"]
```

---

## 2. T1-22: Bảng chỉ ra dữ liệu giả cần nối API & Trạng thái hiện tại

| Vị trí dữ liệu giả trong bản mẫu gốc | API thật đã nối trên nhánh `tich-hop` |
|---|---|
| `#login-form` hardcode `parent@beduyai.test` / `BeDuyDemo2026` | `POST /register`, `POST /login`, `POST /logout`, `GET /me` (cookie `HttpOnly` + `X-CSRF-Token`, khóa 15 phút sau 5 lần sai) |
| `c.quota`, `c.weekend`, `c.schedule`, `c.domains`, `c.apps`, `c.groupRules`, `c.safeSearch` | `GET /policy`, `PUT /policy` (`daily_limit_minutes`, `weekend_limit_minutes`, `schedule`, `blocked_domains`, `blocked_apps`, `blocked_categories`, `safesearch`) |
| `c.devices`, `d.online`, mã ghép sinh bằng `Math.random()` | `POST /pairing-codes`, `GET /devices` (`online`, `last_seen`, `applied_version`), `PUT /devices/{id}/child`, `DELETE /devices/{id}` |
| `reportsPage()` và `chart()` dùng mảng cứng | `GET /reports/summary?days=1\|7\|35`, `GET /reports/export.csv?days=1\|7`, `GET /events` |
| `sendCommand` (khóa ngay, mở khóa, +15 phút) | `POST /devices/{id}/commands` đẩy xuống agent qua WebSocket `/ws/agent` |
| `state.audit` trong `#audit` & `#child-audit` | `GET /audit` (bố mẹ) và `GET /child/audit` (trẻ, ẩn mục riêng của bố mẹ) |
| `delete-data` trong `#privacy` | Xác nhận 2 bước nhập `XAC NHAN` → `DELETE /events` (gửi lệnh `wipe_data` cho agent) hoặc `DELETE /me` |
| Tài khoản trẻ & góc nhìn trẻ | `POST/GET/DELETE /child-accounts`, `GET /child/today`, `GET /child/audit` |
| Trang quản trị `#admin` | `GET /admin/overview` |

---

## 3. T2-21, T2-22, T3-21, T3-22: Điểm kiểm tra chính

* **Bắt và hiện lỗi (`parseApiError`):** Hiển thị rõ lỗi `401` (hết phiên), `403` (sai quyền / thiếu CSRF), `409` (trùng dữ liệu), `422` (Pydantic validation, ví dụ quota `5000`), `429` (giới hạn tần suất), và mất kết nối server.
* **Minh bạch với con (`#child`, `#child-report`, `#child-audit`):** Trẻ xem cùng quy tắc, giới hạn phút hôm nay, top ứng dụng, số lần chặn và các lần bố mẹ đổi quy tắc.
* **Kiểm thử tự động:** Chạy `pytest` trên thư mục `tests/` (xem kết quả mới nhất ở Chương 5 của `docs/BaoCao.md`).

---

## 4. Phần việc còn lại cho buổi họp & demo 28/12

* Tham gia chốt 6 nhóm phân loại theo đề, số ngày `N` mất kết nối (`fail-closed`), và tỉ lệ % đóng góp.
* Đọc chéo phần viết của Trí (`3.3`, `4.2`, `5.2`, `5.4`).
* Bổ sung ảnh chụp thật vào `docs/BaoCao.md` (Hình 3.4 tổng quan, 3.5 báo cáo, 3.6 góc của con, 3.7 trên điện thoại thật, 5.1 & 5.2 kết quả `pytest`).
* Quay và dựng video demo 5–7 phút sau buổi demo chung 28/12.
* Cài thử lần cuối theo `README.md` và luyện vấn đáp cá nhân.
