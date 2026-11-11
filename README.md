# BeDuyAI: máy chủ (bản khung)

Máy chủ cho đồ án quản lý thời gian dùng máy tính của trẻ.
Viết bằng Python 3.11, FastAPI, SQLite.

## Cách chạy

```bash
git clone https://github.com/Katero135/beduyai.git
cd beduyai
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
```

Máy chủ chạy ở http://127.0.0.1:8000. Trang thử API: http://127.0.0.1:8000/docs

## Chạy kiểm thử

```bash
pytest -v
```

## Các đường dẫn hiện có

| Phương thức | Đường dẫn | Việc làm |
|---|---|---|
| GET | /health | Kiểm tra máy chủ còn sống |
| GET | /policy | Bộ quy tắc mẫu (có `policy_version`) |
| POST | /register, /login, /logout | Đăng ký, đăng nhập, đăng xuất phụ huynh |
| GET | /me | Xem mình đang đăng nhập là ai |
| POST | /devices | Gán thiết bị cho phụ huynh (tạm thời) |
| POST, GET | /events | Gửi và xem sự kiện (chỉ thiết bị của mình) |

## Tài khoản demo

Chưa có. Tự tạo bằng `POST /register`.

## Còn thiếu so với đề

Mã ghép đôi 8 ký tự, token thiết bị, chữ ký chính sách (HMAC), WebSocket,
TLS, CSRF, nhật ký kiểm toán, mã hóa trường nhạy cảm.