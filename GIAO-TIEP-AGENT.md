# Giao tiếp giữa agent và máy chủ (bản tuần 2)

Trạng thái: **đề xuất, cần Trí xác nhận**. Mục "Cần Trí quyết" ở cuối.

Máy chủ chạy ở `http://127.0.0.1:8000` (lab, chưa TLS). Mọi nội dung gửi và nhận là JSON.
Trang thử API có sẵn: `http://127.0.0.1:8000/docs`.

## 1. Luồng cơ bản của agent

1. Đăng nhập để lấy cookie phiên: `POST /login`.
2. Lấy chính sách: `GET /policy`, đọc `policy_version` và `daily_limit_minutes`.
3. Khi có việc xảy ra trên máy (mở app, bị chặn, sắp hết giờ...), gửi sự kiện: `POST /events`.
4. Định kỳ hỏi lại `GET /policy`. Nếu `policy_version` lớn hơn bản đang giữ thì áp bản mới.

## 2. Xác thực (tạm thời cho tuần 2)

Agent đăng nhập bằng tài khoản phụ huynh của máy đó và giữ cookie `session` (hạn 12 giờ).
Cách này **chỉ để chạy thử trong lab**. Tuần 3 sẽ thay bằng ghép đôi bằng mã 8 ký tự
và token thiết bị (access 15 phút, refresh dài hạn), khi đó agent không cần mật khẩu phụ huynh.

Trước khi gửi sự kiện, thiết bị phải được gán cho phụ huynh: `POST /devices` với `{"device_id": "..."}`.
Gửi sự kiện cho thiết bị chưa gán hoặc của người khác sẽ nhận **403**.

## 3. Các đường dẫn

| Phương thức | Đường dẫn | Gửi | Nhận khi thành công |
|---|---|---|---|
| POST | `/login` | `{"email","password"}` | `200` + header `Set-Cookie: session=...` |
| POST | `/devices` | `{"device_id"}` | `200` `{"device_id"}` |
| GET | `/policy` | (kèm cookie) | `{"policy_version","daily_limit_minutes","blocked_domains"}` |
| POST | `/events` | 7 trường ở mục 4 | `{"stored": true/false, "duplicate": true/false}` |
| POST | `/heartbeat` | `{"device_id","agent_version"}` | `{"received": true}` |

Lưu ý hiện tại: `/heartbeat` **chưa lưu và chưa yêu cầu đăng nhập**. Sẽ đổi ở tuần 3.
Chính sách hiện áp theo **phụ huynh**, chưa theo từng bé; mọi thiết bị của một phụ huynh dùng chung một bản.

## 4. Sự kiện (đúng 7 trường theo đề)

```json
{
  "ts": "2026-11-12T03:15:00Z",
  "device_id": "may-cua-an",
  "child_id": "an",
  "type": "app_start",
  "subject": "chrome.exe",
  "duration_sec": 0,
  "policy_id": "3"
}
```

- `ts`: giờ UTC, định dạng ISO 8601 có chữ `Z` ở cuối.
- `type`: chỉ một trong 9 giá trị: `app_start`, `app_stop`, `domain_query`, `blocked_app`,
  `blocked_domain`, `quota_warning`, `locked`, `unlock_request`, `override_granted`.
- `subject`: tên ứng dụng hoặc tên miền cấp hai (ví dụ `example.com`), **không** gửi URL đầy đủ.
- `duration_sec`: số nguyên, 0 nếu sự kiện không có thời lượng.
- `policy_id`: chuỗi. Đề xuất: bằng `policy_version` của bản chính sách đang áp, dạng chuỗi (`"3"`).

Máy chủ từ chối trường thiếu, thừa kiểu, hoặc `type` sai bằng mã **422**.

## 5. Gửi lại và chống trùng

Máy chủ tính dấu vân tay từ cả 7 trường. Gửi lại **đúng sự kiện đó** thì nhận
`200 {"stored": false, "duplicate": true}` và không bị đếm hai lần.
Vì vậy khi mất mạng, agent cứ đệm sự kiện rồi gửi lại theo thứ tự; gửi lặp là an toàn.

Hiện chưa có đường gửi theo lô; mỗi sự kiện là một `POST /events`.
Hai sự kiện giống hệt nhau trong cùng một giây sẽ bị coi là một, nên `ts` nên có độ chính xác đến giây trở lên.

## 6. Agent xử lý mã trả về thế nào

| Mã | Ý nghĩa | Agent làm gì |
|---|---|---|
| 200 | Thành công | Xóa sự kiện khỏi hàng đợi |
| 401 | Chưa đăng nhập hoặc phiên hết hạn | `POST /login` lại, rồi gửi lại |
| 403 | Thiết bị không thuộc phụ huynh này | Dừng, báo lỗi cấu hình, không thử lại |
| 409 | Trùng (ví dụ đăng ký thiết bị lần hai) | Bỏ qua nếu thiết bị đã được gán |
| 422 | Dữ liệu sai hình dạng | Lỗi của agent, **không thử lại**, ghi log |
| 5xx hoặc mất mạng | Máy chủ hoặc mạng lỗi | Giữ trong hàng đợi, thử lại sau (tăng dần khoảng chờ) |

## 7. Thử nhanh bằng Python (cho script T1-32 của Trí)

```python
import requests

BASE = "http://127.0.0.1:8000"
s = requests.Session()          # giữ cookie giữa các lần gọi

r = s.post(f"{BASE}/login", json={"email": "me@test.com", "password": "matkhau123"})
print(r.status_code)

print(s.get(f"{BASE}/policy").json())

ev = {
    "ts": "2026-11-12T03:15:00Z", "device_id": "may-cua-an", "child_id": "an",
    "type": "app_start", "subject": "chrome.exe", "duration_sec": 0, "policy_id": "1",
}
r = s.post(f"{BASE}/events", json=ev)
print(r.status_code, r.json())
```

Cần cài thư viện: `pip install requests`. Nhớ gán thiết bị trước bằng `POST /devices`
(tài khoản `me@test.com` và `may-cua-an` ở trên chỉ là ví dụ trong máy của Trình, mỗi người tự tạo của mình bằng `POST /register`).

## 8. Cần Trí quyết (đề xuất của Trình, chưa chốt)

1. `policy_id` = `policy_version` dạng chuỗi có ổn không?
2. Agent hỏi `GET /policy` bao lâu một lần (đề xuất 30 đến 60 giây, cùng nhịp với heartbeat)?
3. Đếm `duration_sec` theo cách nào khi app chạy qua nhiều phiên (một `app_stop` mang tổng thời lượng, hay gửi từng khoảng)?
4. Agent có cần nhận lệnh khóa khẩn dưới 5 giây không? Nếu có, tuần 3 làm WebSocket; tuần 2 chưa có.

## 9. Chưa làm (sẽ có ở tuần 3)

Ghép đôi bằng mã 8 ký tự, token thiết bị, lưu nhịp tim, WebSocket, chữ ký (HMAC) cho chính sách, TLS.
