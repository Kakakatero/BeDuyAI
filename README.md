<div align="center">

# BeDuyAI

**Giúp cha mẹ cùng con đặt giờ dùng máy tính một cách minh bạch.**

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)
![Tests](https://img.shields.io/badge/pytest-14%20passed-2e9d6a)

</div>

Đồ án môn Mạng máy tính của nhóm Trình, Duy, Trí.
Repo này là **máy chủ** (FastAPI + SQLite): nhận sự kiện từ máy của trẻ, lưu chính sách do cha mẹ đặt, và ghi nhật ký kiểm toán.

## Kiến trúc

![Sơ đồ kiến trúc BeDuyAI](docs/so-do-kien-truc.png)

Máy trẻ chạy một Windows Service (đếm giờ, chặn ứng dụng, DNS proxy) cùng giao diện nhỏ cho con.
Máy chủ giữ chính sách và dữ liệu. Cha mẹ cấu hình và xem báo cáo trên Dashboard web.

## Đã có trong máy chủ

| | Chức năng |
|---|---|
| Tài khoản | Đăng ký, đăng nhập; mật khẩu **băm bằng Argon2id** (có salt) |
| Phiên đăng nhập | Cookie `HttpOnly`, `SameSite=Lax`, hạn 12 giờ; đăng xuất hủy phiên phía máy chủ |
| Phân quyền | Mỗi phụ huynh chỉ thấy và gửi sự kiện cho thiết bị của mình (sai thì `403`) |
| Sự kiện | Đúng 7 trường theo đề, 9 loại `type`; dữ liệu sai bị từ chối (`422`) |
| Chống trùng | Gửi lại cùng một sự kiện không bị đếm hai lần |
| Chính sách | Lưu thật, `policy_version` tăng sau mỗi lần sửa |
| Kiểm toán | Ghi đăng nhập, thêm thiết bị, sửa chính sách |

## Chạy thử

```bash
git clone https://github.com/Katero135/beduyai.git
cd beduyai
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
```

Máy chủ chạy ở <http://127.0.0.1:8000>. Trang thử API có sẵn: <http://127.0.0.1:8000/docs>

### Thử nhanh bằng `curl`

```bash
# 1. Đăng ký và đăng nhập (-c lưu cookie vào cookies.txt)
curl -X POST http://127.0.0.1:8000/register -H "Content-Type: application/json" \
  -d '{"email":"me@test.com","password":"matkhau123"}'
curl -c cookies.txt -X POST http://127.0.0.1:8000/login -H "Content-Type: application/json" \
  -d '{"email":"me@test.com","password":"matkhau123"}'

# 2. Gán một thiết bị cho tài khoản này
curl -b cookies.txt -X POST http://127.0.0.1:8000/devices -H "Content-Type: application/json" \
  -d '{"device_id":"may-cua-an"}'

# 3. Gửi một sự kiện rồi xem lại
curl -b cookies.txt -X POST http://127.0.0.1:8000/events -H "Content-Type: application/json" \
  -d '{"ts":"2026-11-12T03:15:00Z","device_id":"may-cua-an","child_id":"an","type":"app_start","subject":"chrome.exe","duration_sec":0,"policy_id":"1"}'
curl -b cookies.txt http://127.0.0.1:8000/events
```

Mật khẩu trong ví dụ chỉ để thử. File `cookies.txt` chứa mã phiên đăng nhập, không đưa lên Git (đã có trong `.gitignore`).

## Kiểm thử

```bash
pytest -v
```

Kiểm thử dùng một file cơ sở dữ liệu tạm, không đụng vào `beduyai.db` của bạn.

## Các đường dẫn

| Phương thức | Đường dẫn | Việc làm |
|---|---|---|
| GET | `/health` | Kiểm tra máy chủ còn sống |
| POST | `/register`, `/login`, `/logout` | Đăng ký, đăng nhập, đăng xuất phụ huynh |
| GET | `/me` | Xem mình đang đăng nhập là ai |
| POST | `/devices` | Gán thiết bị cho phụ huynh (tạm thời, sẽ thay bằng mã ghép đôi) |
| GET, PUT | `/policy` | Xem và sửa chính sách; mỗi lần sửa `policy_version` tăng 1 |
| POST, GET | `/events` | Gửi và xem sự kiện (chỉ thiết bị của mình) |
| GET | `/audit` | Xem nhật ký của chính mình |
| POST | `/heartbeat` | Nhận nhịp tim từ agent (chưa lưu) |

Cách agent gọi các đường dẫn này nằm trong [docs/GIAO-TIEP-AGENT.md](docs/GIAO-TIEP-AGENT.md).

## Cấu trúc thư mục

```
beduyai/
├── main.py              # máy chủ FastAPI
├── test_basic.py        # kiểm thử tự động
├── requirements.txt
├── docs/
│   ├── so-do-kien-truc.png
│   └── GIAO-TIEP-AGENT.md
└── README.md
```

## Tài khoản demo

Chưa có tài khoản dựng sẵn. Tự tạo bằng `POST /register` như ở phần thử nhanh.

## Việc tiếp theo

- [ ] Ghép đôi thiết bị bằng mã 8 ký tự, hạn 10 phút
- [ ] Token thiết bị (access 15 phút, refresh dài hạn) cho agent
- [ ] Lưu nhịp tim, biết máy nào đang trực tuyến
- [ ] WebSocket cho lệnh gấp (dưới 5 giây)
- [ ] Chữ ký (HMAC) cho chính sách
- [ ] TLS 1.2+, chống CSRF, mã hóa trường nhạy cảm (AES-GCM)
- [ ] Báo cáo tổng hợp từ sự kiện

## Nhóm

| Thành viên | Phụ trách |
|---|---|
| Trình | Máy chủ, mô hình dữ liệu, API, chính sách, tổng hợp báo cáo |
| Duy | Giao diện web, nối API, báo cáo hiển thị |
| Trí | Agent Windows, DNS, ứng dụng, đo hiệu năng |
