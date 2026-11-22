<div align="center">

# BeDuyAI

**Giúp cha mẹ cùng con đặt giờ dùng máy tính một cách minh bạch.**

![Python](https://img.shields.io/badge/Python-3.11-4d587d?style=flat-square)
![FastAPI](https://img.shields.io/badge/FastAPI-server-4d587d?style=flat-square)
![SQLite](https://img.shields.io/badge/SQLite-database-4d587d?style=flat-square)
![Tests](https://img.shields.io/badge/pytest-45%20passed-2e9d6a?style=flat-square)

</div>

Đồ án môn Mạng máy tính của nhóm Trình, Duy, Trí.
Repo này là **máy chủ** (FastAPI + SQLite) và **giao diện web của cha mẹ**: máy chủ nhận sự kiện từ máy của trẻ, giữ chính sách do cha mẹ đặt, ký chính sách trước khi gửi xuống, và ghi nhật ký kiểm toán.

## Kiến trúc

![Sơ đồ kiến trúc BeDuyAI](docs/so-do-kien-truc.png)

Máy trẻ chạy một Windows Service (đếm giờ, chặn ứng dụng, DNS proxy) cùng giao diện nhỏ cho con.
Máy chủ giữ chính sách và dữ liệu. Cha mẹ cấu hình và xem báo cáo trên Dashboard web.

### Các máy nói chuyện với nhau thế nào

![Luồng kết nối giữa phụ huynh, máy chủ và agent](docs/so-do-ket-noi.png)

Ba thứ dễ nhầm với nhau:

- **Mã ghép đôi** (8 ký tự, sống 10 phút, dùng một lần): cho máy chủ biết máy trẻ thuộc nhà nào, để agent không cần biết mật khẩu cha mẹ.
- **Token thiết bị** (access 15 phút, refresh 30 ngày, refresh dùng một lần): chứng minh "tôi là máy đã ghép đôi" mỗi lần agent gọi.
- **Chữ ký HMAC-SHA256**: chứng minh chính sách đúng là của máy chủ và chưa bị sửa giữa đường.

Chi tiết cho người viết agent nằm trong [docs/GIAO-TIEP-AGENT.md](docs/GIAO-TIEP-AGENT.md).

## Đã có trong máy chủ

| | Chức năng |
|---|---|
| Tài khoản | Đăng ký, đăng nhập; mật khẩu **băm bằng Argon2id** (có salt) |
| Phiên đăng nhập | Cookie `HttpOnly`, `SameSite=Lax`, hạn 12 giờ; đăng xuất hủy phiên phía máy chủ |
| Phân quyền | Mỗi phụ huynh chỉ thấy dữ liệu của thiết bị mình (sai thì `403`) |
| Ghép đôi thiết bị | Mã 8 ký tự, hạn 10 phút, dùng một lần, lưu dạng băm |
| Token thiết bị | Access 15 phút, refresh 30 ngày xoay vòng (mỗi refresh dùng một lần) |
| Chính sách | Giờ ngày thường/cuối tuần, lịch 7×48, chặn tên miền; `policy_version` tăng sau mỗi lần sửa |
| Chữ ký chính sách | HMAC-SHA256 trên JSON chuẩn hóa; agent tự kiểm tra, sửa một ký tự là lệch |
| Sự kiện | Đúng 7 trường theo đề, 9 loại `type`; gửi theo lô tối đa 100, chống trùng bằng `event_id` |
| Nhịp tim | Mỗi lần agent hỏi chính sách ghi lại giờ vừa thấy và phiên bản đang áp; quá 90 giây là ngoại tuyến |
| Kiểm toán | Ghi đăng nhập, thêm thiết bị, sửa chính sách, tạo mã ghép đôi, ghép đôi |
| Giao diện | Dashboard cha mẹ và góc của con, phục vụ ngay tại `/` |

## Chạy thử

```bash
git clone https://github.com/Katero135/beduyai.git
cd beduyai
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # rồi điền khóa ký chính sách, xem bên dưới
uvicorn main:app --reload
```

Máy chủ chạy ở <http://127.0.0.1:8000>. Giao diện cha mẹ ở trang chủ, trang thử API ở <http://127.0.0.1:8000/docs>.

**Khóa ký chính sách.** Tạo một chuỗi ngẫu nhiên và dán vào `.env`:

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

```
BEDUYAI_POLICY_KEY=<chuỗi vừa tạo>
```

Agent phải đặt **cùng giá trị** này trong biến môi trường `BEDUYAI_POLICY_KEY`. File `.env` đã nằm trong `.gitignore`, không đưa lên Git. Thiếu khóa thì máy chủ vẫn chạy nhưng `GET /agent/policy` trả `500`.

Cho máy khác trong cùng mạng (máy Windows của trẻ) gọi tới được:

```bash
uvicorn main:app --host 0.0.0.0 --port 8000
```

### Thử nhanh bằng `curl`

```bash
# 1. Đăng ký và đăng nhập (-c lưu cookie vào cookies.txt)
curl -X POST http://127.0.0.1:8000/register -H "Content-Type: application/json" \
  -d '{"email":"me@test.com","password":"matkhau123"}'
curl -c cookies.txt -X POST http://127.0.0.1:8000/login -H "Content-Type: application/json" \
  -d '{"email":"me@test.com","password":"matkhau123"}'

# 2. Cha mẹ tạo mã ghép đôi (trả về mã 8 ký tự, sống 10 phút)
curl -b cookies.txt -X POST http://127.0.0.1:8000/pairing-codes

# 3. "Máy của trẻ" dùng mã để ghép đôi (thay K7M2QX4P bằng mã ở bước 2), nhận về token
curl -X POST http://127.0.0.1:8000/enroll -H "Content-Type: application/json" \
  -d '{"code":"K7M2QX4P","device_id":"may-cua-an"}'

# 4. Dùng access token (thay <TOKEN>) để lấy chính sách có chữ ký
curl "http://127.0.0.1:8000/agent/policy?device_id=may-cua-an" -H "Authorization: Bearer <TOKEN>"
```

Mật khẩu trong ví dụ chỉ để thử. `cookies.txt` chứa mã phiên đăng nhập, không đưa lên Git (đã có trong `.gitignore`).

## Kiểm thử

```bash
pytest -v
```

Kiểm thử dùng một file cơ sở dữ liệu tạm và một khóa thử riêng, không đụng vào `beduyai.db` hay `.env` của bạn.

## Các đường dẫn

**Cha mẹ (trình duyệt, dùng cookie):**

| Phương thức | Đường dẫn | Việc làm |
|---|---|---|
| POST | `/register`, `/login`, `/logout` | Đăng ký, đăng nhập, đăng xuất |
| GET, DELETE | `/me` | Xem mình là ai; xóa tài khoản |
| GET, PUT | `/policy` | Xem và sửa chính sách; mỗi lần sửa `policy_version` tăng 1 |
| POST | `/pairing-codes` | Tạo mã ghép đôi 8 ký tự, hạn 10 phút |
| GET, POST | `/devices` | Xem thiết bị (có trạng thái trực tuyến); gán thủ công để thử |
| DELETE | `/devices/{device_id}` | Gỡ thiết bị và sự kiện của nó |
| GET, DELETE | `/events` | Xem sự kiện gần đây; xóa toàn bộ sự kiện |
| GET | `/audit` | Xem nhật ký của chính mình |

**Agent trên máy trẻ (dùng token thiết bị):**

| Phương thức | Đường dẫn | Xác thực | Việc làm |
|---|---|---|---|
| POST | `/enroll` | mã ghép đôi | Ghép đôi, nhận cặp token |
| POST | `/token/refresh` | refresh token | Đổi cặp token mới |
| GET | `/agent/policy` | Bearer | Lấy chính sách + chữ ký (cũng là nhịp tim) |
| POST | `/agent/events` | Bearer | Gửi sự kiện theo lô |
| POST | `/heartbeat` | Bearer | Báo còn sống (không bắt buộc) |

Chung: `GET /health` kiểm tra máy chủ còn sống.

## Cấu trúc thư mục

```
beduyai/
├── main.py              # máy chủ FastAPI
├── test_basic.py        # kiểm thử tự động
├── pytest.ini
├── requirements.txt
├── .env.example         # mẫu cấu hình (khóa ký chính sách)
├── dist/                # giao diện web cha mẹ và góc của con
├── docs/
│   ├── so-do-kien-truc.png
│   ├── so-do-ket-noi.png
│   └── GIAO-TIEP-AGENT.md
└── README.md
```

## Tài khoản demo

Chưa có tài khoản dựng sẵn. Tự tạo bằng `POST /register` như ở phần thử nhanh.

## Việc tiếp theo

- [ ] WebSocket cho lệnh gấp (khóa ngay, cộng giờ, dưới 5 giây)
- [ ] TLS 1.2+ và ghim chứng chỉ
- [ ] Chống CSRF cho thao tác ghi, hạn chế số lần đoán mã ghép đôi
- [ ] Mã hóa trường nhạy cảm (AES-GCM)
- [ ] Tự xóa dữ liệu sau 90 ngày
- [ ] Báo cáo tổng hợp từ sự kiện
- [ ] Gắn bé (`child_id`) với thiết bị, chính sách theo từng bé
- [ ] Tài khoản demo dựng sẵn (seed)

## Nhóm

| Thành viên | Phụ trách |
|---|---|
| Trình | Máy chủ, mô hình dữ liệu, API, chính sách, tổng hợp báo cáo |
| Duy | Giao diện web, nối API, báo cáo hiển thị |
| Trí | Agent Windows, DNS, ứng dụng, đo hiệu năng |
