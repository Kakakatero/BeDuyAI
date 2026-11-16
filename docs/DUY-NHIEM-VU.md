# Hồ sơ thực hiện nhiệm vụ của Duy – Giao diện Web & Nối API (BeDuyAI)

Mục tiêu sản phẩm: **Giúp cha mẹ cùng con đặt giờ dùng máy tính một cách minh bạch.**  
Thành viên phụ trách: **Duy** · Người rà soát: **Trí** · Phối hợp Backend: **Trình**.  
File bằng chứng JSON thực nghiệm: [docs/bang-chung-kiem-thu.json](file:///c:/Users/ACERR/Desktop/beduyai/docs/bang-chung-kiem-thu.json).

---

## 1. T1-21: Đọc `dist/app.js` bản gốc & Sơ đồ thao tác

### 1.1. Phân tích cấu trúc `dist/app.js` bản gốc (363 dòng) và `dist/data.js` (33 dòng)
Khi mới nhận giao diện mẫu trong thư mục `dist/`:
* **`dist/data.js` (`window.BeDuyData`):** Khởi tạo toàn bộ dữ liệu giả trong bộ nhớ trình duyệt gồm 2 hồ sơ trẻ (`an`, `minh`), danh sách `requests`, 5 `apps` mẫu, 6 `domains` mẫu, 1 dòng `audit`, 1 dòng `events`, `blocked`, `profiles`, `auth`.
* **`dist/app.js` chia làm 4 phần rõ ràng:**
  1. **Phần 1 – State & Helper (`dòng 7–102`):** Đọc/ghi `localStorage` với khóa `'beduyai-prototype-v1'`, các hàm `child()`, `device()`, `used()`, `quota()`, `remaining()`, `audit()`, `addEvent()`, `policyChanged()`.
  2. **Phần 2 – Render giao diện theo route (`dòng 104–228`):** Mỗi màn hình là một hàm trả về chuỗi HTML (`home`, `dashboard`, `profiles`, `schedulePage`, `appsPage`, `webPage`, `requestsPage`, `reportsPage`, `auditPage`, `privacyPage`, `childPage`, `aboutPage`, `settingsPage`, `loginPage`, `requirementsPage`, `adminPage`), dùng `esc()` để chống XSS.
  3. **Phần 3 – Hộp thoại `<dialog id="modal">` & `actions` / `submit` (`dòng 230–346`):** Xử lý click theo thuộc tính `data-action="..."`, xử lý submit form (`#quota-form`, `#login-form`, `#domain-form`, `#request-form`,...) và kéo-thả lưới lịch tuần `bindSchedule()`.
  4. **Phần 4 – Điều hướng Hash (`dòng 348–363`):** Lắng nghe `window.onhashchange` (`#home`, `#login`, `#dashboard`, `#schedule`, `#web`, `#requests`, `#reports`, `#audit`, `#privacy`, `#child`, `#child-report`, `#child-audit`, `#about`) kèm View Transitions API.

### 1.2. Sơ đồ thao tác người dùng (sau khi nối API)

```mermaid
flowchart TD
    A["Mở http://127.0.0.1:8000 (#home)"] --> B{"Kiểm tra phiên GET /me"}
    B -- "401 Chưa đăng nhập" --> C["#login: Đăng ký (POST /register) / Đăng nhập (POST /login)"]
    C --> D["#dashboard: Tổng quan cha mẹ"]
    B -- "200 Hợp lệ" --> D

    D --> E["#profiles: Gán thiết bị POST /devices, Nhịp tim POST /heartbeat, Thu hồi DELETE /devices/{id}"]
    D --> F["#schedule: Lưu Quota ngày/cuối tuần & Lịch 7x48 ô qua PUT /policy"]
    D --> G["#web: Thêm/bỏ tên miền chặn qua PUT /policy"]
    D --> H["#requests: Nhận unlock_request từ GET /events & Duyệt +15 phút (override_granted)"]
    D --> I["#reports: Biểu đồ & Bảng sự kiện thật GET /events + Xuất CSV/JSON"]
    D --> J["#audit & #privacy: Xem nhật ký GET /audit & Xóa dữ liệu 2 bước DELETE /events, DELETE /me"]
    D --> K["#child / #child-report / #child-audit: Góc của con xem cùng dữ liệu minh bạch & gửi Xin thêm giờ"]
```

---

## 2. T1-22: Bảng chỉ ra dữ liệu giả trong `dist/` và cách nối API

| Vị trí dữ liệu giả trong bản mẫu gốc | Vấn đề của bản gốc | Cách đã nối API thật (`dist/app.js` + `main.py`) |
|---|---|---|
| `#login-form` kiểm tra cứng `parent@beduyai.test` / `BeDuyDemo2026` | Không xác thực thật, chỉ bật cờ `state.auth.session = true` trong `localStorage` | Nối `POST /register`, `POST /login`, `POST /logout`, `GET /me` dùng cookie `HttpOnly` |
| `c.quota`, `c.weekend`, `c.schedule` trong `#quota-form` và `save-schedule` | Chỉ lưu vào `localStorage`, không lên server | Nối `GET /policy` và `PUT /policy` (`daily_limit_minutes`, `weekend_limit_minutes`, `schedule`), tự tăng `policy_version` |
| `c.domains` trong `#web` (`#domain-form`) | Chỉ đổi mảng cục bộ | Đồng bộ trực tiếp với `blocked_domains` của `GET /policy` và `PUT /policy` |
| `c.devices` và `d.online` trong `#profiles` | Danh sách máy cố định `pc-an`, `laptop-minh`; trạng thái online giả | Nối `POST /devices`, `GET /devices`, `DELETE /devices/{id}` và cập nhật `online` thật dựa trên `POST /heartbeat` (`last_seen <= 90s`) |
| `reportsPage()` hardcode `[['Paint',20],['Word',12],...]` và `chart()` hardcode `[used(),65,52,80,60,105,90]` | Báo cáo không phản ánh sự kiện thật | Tính toán hoàn toàn từ `GET /events` (`used()`, `chart()`, Top ứng dụng, Top tên miền, số lần chặn); loại trừ `override_granted` khỏi thời lượng đã dùng |
| `state.requests` & nút `Duyệt +15 phút` | Lưu cục bộ, hoặc gửi `override_granted` nhưng chưa cộng vào quota hiển thị | Đọc `unlock_request` thật từ `GET /events`; khi duyệt gửi `override_granted` (`duration_sec: 900`) và hàm `serverBonus()` cộng `+15 phút` vào `quota()` |
| `state.audit` trong `#audit` & `#child-audit` | Mảng mẫu cố định | Nối `GET /audit` hiển thị lịch sử thật (`login`, `device_added`, `device_removed`, `policy_updated`, `events_deleted`) cho cả bố mẹ và con |
| Nút `delete-data` trong `#privacy` | Chỉ đặt `c.erased = true` trong trình duyệt | Hộp thoại xác nhận 2 bước (nhập `XAC NHAN`) gọi thật `DELETE /events` hoặc `DELETE /me` trên SQLite |

---

## 3. T2-21 & T2-22: Nối Quota, Hiện lỗi & Báo cáo từ Event thật

### 3.1. Cơ chế bắt và hiển thị lỗi (`parseApiError` trong `dist/app.js`)
* **Lỗi `422 Unprocessable Entity` (FastAPI Pydantic):** Khi nhập quota ngoài `0..1440` (hoặc bấm nút **`Thử lỗi 422 (5000p)`** trên `#schedule`), server trả mảng `detail`, hàm `parseApiError()` đọc tên trường và hiển thị ngay dưới form:  
  `Lỗi dữ liệu (HTTP 422): daily_limit_minutes: Input should be less than or equal to 1440`.
* **Lỗi `409 Conflict`:** Khi đăng ký trùng email hoặc gán trùng `device_id` tại `#profiles`, hiển thị rõ: `Thiết bị đã được đăng ký (HTTP 409)`.
* **Lỗi `401 Unauthorized` & `403 Forbidden`:** Khi hết hạn cookie phiên hoặc gửi sự kiện cho thiết bị không thuộc quyền sở hữu, thông báo lỗi hiển thị trên đầu trang.
* **Lỗi mất mạng / tắt server:** Hiển thị hộp cảnh báo đỏ `Không kết nối được tới máy chủ FastAPI` và đổi huy hiệu góc phải thành `Mất kết nối API`.

### 3.2. Báo cáo từ Event thật (`T2-22`)
* Toàn bộ số liệu trên `#dashboard`, `#reports` và `#child-report` được tính trực tiếp từ mảng sự kiện thật của `GET /events`.
* Hỗ trợ lọc bảng sự kiện theo **Thiết bị** và **Loại sự kiện** (9 loại theo đề), xuất file `.csv` và `.json` từ dữ liệu thật.

---

## 4. T3-21 & T3-22: Lịch tuần, Yêu cầu, Offline, Nhật ký & Xóa dữ liệu

1. **Lịch tuần (`#schedule`):** Kéo/chọn trên lưới 7 ngày × 48 ô (mỗi ô 30 phút) và bấm **Lưu lịch tuần** → gửi `PUT /policy` lưu `schedule` vào cột `schedule_json` trong SQLite và tăng `policy_version`.
2. **Yêu cầu thêm giờ (`#child` ↔ `#requests`):**
   * Con vào `#child` bấm **Xin thêm giờ** → gửi `POST /events` (`type: "unlock_request"`).
   * Bố mẹ vào `#requests` bấm **Cho +15 phút** → gửi `POST /events` (`type: "override_granted"`, `duration_sec: 900`).
   * `serverBonus()` cộng tổng `override_granted` trong ngày vào `quota()`, còn `used()` loại trừ `override_granted` nên thời gian còn lại (`remaining()`) tăng đúng `+15 phút`.
3. **Trạng thái Online/Offline (`#profiles`):** `GET /devices` kiểm tra `now - last_seen <= 90` giây từ `POST /heartbeat`. Có nút **`Gửi nhịp tim (POST /heartbeat)`** trên thẻ thiết bị để kiểm thử chuyển từ `Ngoại tuyến` sang `Trực tuyến`.
4. **Xóa dữ liệu 2 bước (`#privacy`):** Bắt buộc gõ `XAC NHAN` trước khi gọi `DELETE /events` (xóa sự kiện, giữ chính sách, ghi `events_deleted` vào `audit_log`) hoặc `DELETE /me` (xóa toàn bộ tài khoản).

---

## 5. T4-21 & T4-22: Thử điện thoại, Video 5–7 phút, Cài máy sạch & Vấn đáp

### 5.1. Kiểm tra trên trình duyệt điện thoại (`T4-21`)
`dist/styles.css` có sẵn các mốc responsive `@media (max-width: 950px)`, `@media (max-width: 760px)` và `@media (max-width: 480px)`:
* Ở kích thước điện thoại (`390×844`), sidebar tự ẩn sang bên trái và mở bằng nút menu hamburger (`data-action="menu"`).
* Lưới lịch tuần `7×48` nằm trong `.schedule-scroll` và bảng sự kiện nằm trong `.table-wrap` có cuộn ngang riêng, không làm tràn màn hình.

### 5.2. Kịch bản quay Video Demo 5–7 phút (`T4-21`)
* **Phút 0:00 – 1:00:** Mở `#home`, giới thiệu mục tiêu minh bạch cùng con của BeDuyAI, bấm sang `#login` → Đăng ký tài khoản mới.
* **Phút 1:00 – 2:15:** Vào `#profiles` gán thiết bị `may-cua-an`, thử gán trùng để chiếu lỗi `409`, sau đó bấm **Gửi nhịp tim (`POST /heartbeat`)** để thấy thiết bị chuyển từ `Ngoại tuyến` sang `Trực tuyến`.
* **Phút 2:15 – 3:30:** Vào `#schedule`, bấm **Thử lỗi 422 (5000p)** để chiếu lỗi `422`, rồi lưu hạn mức `90 phút` + sửa lưới lịch tuần (`policy_version` tăng). Vào `#web` chặn `games.example.net`.
* **Phút 3:30 – 5:00:** Sang **Góc của con (`#child`)**, xem đồng hồ mặt trời và quy tắc đang áp dụng, bấm **Xin thêm giờ** gửi lời nhắn. Quay lại **Góc bố mẹ (`#requests`)**, duyệt **Cho +15 phút** và chỉ ra hạn mức tăng từ `90` lên `105 phút`.
* **Phút 5:00 – 6:30:** Vào `#reports` bấm **Gửi nhanh 5 sự kiện mẫu**, xem biểu đồ, xuất CSV. Vào `#audit` & `#child-audit` đối chiếu nhật ký kiểm toán, cuối cùng vào `#privacy` demo xóa lịch sử sự kiện 2 bước (`XAC NHAN`) và bật chế độ màn hình điện thoại (`F12`).

### 5.3. Quy trình cài thử trên máy sạch (`T4-22`)
```powershell
git clone https://github.com/Katero135/beduyai.git
cd beduyai
git checkout duy/web-dashboard
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pytest -v
uvicorn main:app --reload
```
Sau đó mở `http://127.0.0.1:8000` trên trình duyệt.

### 5.4. Câu hỏi & trả lời luyện vấn đáp cho Duy (`T4-22`)
1. **Hỏi: Giao diện gửi cookie phiên lên FastAPI bằng cách nào? Vì sao không lưu token trong `localStorage`?**  
   *Trả lời:* Khi `POST /login` thành công, server đặt cookie `session` có cờ `HttpOnly` và `SameSite=Lax`. Trong `dist/app.js`, hàm `api()` gọi `fetch(path, { credentials: 'same-origin' })` nên trình duyệt tự đính kèm cookie. Nhờ `HttpOnly`, JavaScript không đọc được token, chống đánh cắp phiên nếu có lỗi XSS.
2. **Hỏi: Giao diện chống lỗi XSS khi hiển thị tên thiết bị hay lời nhắn của trẻ như thế nào?**  
   *Trả lời:* Mọi dữ liệu động ghép vào chuỗi HTML đều đi qua hàm `esc()` (`dist/app.js` dòng 46) để mã hóa `& < > " '` trước khi gán vào `innerHTML`.
3. **Hỏi: Khi cha mẹ duyệt +15 phút, giao diện tính toán lại thời gian còn lại ra sao?**  
   *Trả lời:* Khi bấm duyệt, web gửi sự kiện `override_granted` (`duration_sec: 900`) lên `POST /events`. Hàm `serverBonus()` cộng các sự kiện `override_granted` trong ngày để tăng `quota()`, đồng thời hàm `used()` loại trừ `e.type !== 'override_granted'` để không cộng nhầm thời gian thưởng vào thời gian đã dùng.
4. **Hỏi: Làm sao giao diện phân biệt được lỗi nhập liệu 422 của FastAPI với lỗi mất mạng?**  
   *Trả lời:* Nếu `fetch()` ném ngoại lệ mạng (server tắt), khối `catch` bắt lỗi và đặt `server.healthOk = false`. Nếu server phản hồi mã lỗi HTTP, hàm `parseApiError(status, data)` kiểm tra `Array.isArray(data.detail)` (định dạng chuẩn của FastAPI/Pydantic khi lỗi `422`) để ghép tên trường và thông báo lỗi cụ thể hiển thị vào phần tử `.error[role="alert"]`.
