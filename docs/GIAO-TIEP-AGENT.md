# Giao tiếp giữa agent và máy chủ (bản cuối)

Người viết: Trình. Người đọc: Trí (agent Windows), Duy (web). Việc Checklist: T2-12, T3-11, T3-12.
Trạng thái: đã chạy thật giữa máy Mac và máy Windows ngày 26/12 và 28/12, có test tự động. Giới hạn ghi ở mục 11.

Mọi nội dung gửi và nhận là JSON. Trang thử API có sẵn ở `/docs` của server.

## 1. Chạy server để agent gọi tới

Trên máy Trình (macOS), chạy cho các máy khác trong cùng mạng gọi được:

```
BEDUYAI_COOKIE_SECURE=1 uvicorn main:app --app-dir server --host 0.0.0.0 --port 8443 \
  --ssl-keyfile certs/server.key --ssl-certfile certs/server.crt
```

`server_url` trong `config.json` của agent là `https://<IP máy Trình>:8443`, `server_ca_file` trỏ tới `ca.crt` của nhóm.
Xem IP: `ipconfig getifaddr en0` trên Mac. Hai máy phải cùng mạng Wi-Fi/LAN.
Cách tạo chứng chỉ ở mục "Chạy bằng https" trong `README.md`. Chạy thử trên cùng một máy thì dùng `http://127.0.0.1:8000` cũng được.

**Khóa ký chính sách:** hai bên phải có cùng giá trị biến môi trường `BEDUYAI_POLICY_KEY`
(Trình gửi riêng cho Trí, không đưa lên Git). Trên Windows: `setx BEDUYAI_POLICY_KEY "chuỗi"` rồi mở lại terminal.

## 2. Luồng của agent

1. **Lần đầu (ghép đôi):** phụ huynh bấm "Thêm thiết bị" trên web, nhận mã 8 ký tự (sống 10 phút, dùng một lần).
   Agent gửi mã lên `POST /enroll`, nhận về cặp token. **Lưu cặp token vào file/cache của agent** (không chỉ trong biến môi trường, vì access token chỉ sống 15 phút).
2. **Mỗi 60 giây:** `GET /agent/policy` kèm `Authorization: Bearer <access token>`. Đây chính là nhịp tim.
   Nếu `policy_version` trong gói lớn hơn bản đang áp thì kiểm tra chữ ký rồi áp bản mới.
3. **Khi có sự kiện:** gom vào hàng đợi, gửi theo lô bằng `POST /agent/events`. Gửi lặp là an toàn.
4. **Khi nhận 401:** access token hết hạn, gọi `POST /token/refresh` để lấy cặp mới rồi thử lại.
   Nếu `/token/refresh` cũng trả 401 thì phải ghép đôi lại (phụ huynh tạo mã mới).

## 3. Các đường dẫn

| Phương thức | Đường dẫn | Xác thực | Gửi | Nhận khi thành công |
|---|---|---|---|---|
| POST | `/enroll` | không (mã ghép đôi là giấy phép) | `{"code","device_id"}` | `{"paired":true,"device_id","access_token","refresh_token","token_type":"Bearer","access_expires_in_sec":900}` |
| POST | `/token/refresh` | không (refresh token) | `{"refresh_token"}` | cặp token mới, cùng dạng như trên |
| GET | `/agent/policy?device_id=...&applied_version=N&used_sec=S&usage_day=YYYY-MM-DD` | Bearer | | `{"policy":{...},"signature":"<hex>"}` |
| POST | `/agent/events` | Bearer | `{"device_id","events":[...]}` | `{"received","stored","duplicate"}` |
| POST | `/heartbeat` | Bearer | `{"device_id","agent_version"}` | `{"received":true}` (không bắt buộc dùng, `GET /agent/policy` đã tính là nhịp tim) |

Lưu ý: đường cũ `GET /policy` và `POST /events` là của web (dùng cookie phụ huynh). **Agent không dùng hai đường đó**, hãy đổi sang `/agent/policy` và `/agent/events`.

## 4. Token

| | Access token | Refresh token |
|---|---|---|
| Sống | 15 phút | 30 ngày |
| Dùng cho | mọi yêu cầu `/agent/...` (header Bearer) | chỉ để gọi `/token/refresh` |
| Sau khi dùng | dùng nhiều lần đến hết hạn | **dùng một lần**, đổi xong bị hủy, server phát cặp mới |

Mỗi lần refresh, agent phải **lưu lại cả hai token mới** (kể cả refresh token mới), nếu không lần sau sẽ mất khả năng làm mới.
Token chỉ cho đọc luật và gửi sự kiện của đúng thiết bị đó. Không sửa được luật.

## 5. Chính sách và chữ ký

Phản hồi của `GET /agent/policy`:

```json
{
  "policy": {
    "policy_version": 3,
    "child_id": null,
    "quota_minutes": {"weekday": 60, "weekend": 120},
    "schedule": ["1111...", "...", "..."],
    "blocked_categories": ["social", "game", "adult", "gambling", "shopping", "streaming"],
    "extra_blocked_domains": ["tiktok.com"],
    "allowed_domains": [],
    "safesearch": true,
    "blocked_apps": [],
    "allowed_apps": []
  },
  "signature": "9f2a41..."
}
```

- `schedule`: 7 chuỗi (thứ 2 đến chủ nhật), mỗi chuỗi 48 ký tự `1`/`0` (mỗi ô 30 phút, `1` là được dùng). `null` nghĩa là luôn được dùng.
- `policy_version` bằng 0: phụ huynh chưa đặt luật, server trả giá trị mặc định (120 phút) có chữ ký và agent áp theo.
- Đổi được từ web: `quota_minutes`, `schedule`, `extra_blocked_domains`, `blocked_categories`, `blocked_apps`, `safesearch`, `app_budgets` (ngân sách giờ theo nhóm ứng dụng, xem `agent/README.md`).
- `child_id` hiện luôn là `null` (chưa gắn bé với thiết bị).

**Kiểm tra chữ ký (đúng với `verify_hmac` trong `agent_service.py`):**
chữ ký là `HMAC-SHA256(BEDUYAI_POLICY_KEY, canonical_json(policy))` dạng hex, trong đó
`canonical_json` = `json.dumps(policy, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")`.
Chữ ký tính trên **đối tượng `policy`** (không gồm trường `signature`). Lệch một ký tự là sai, nên đừng tự viết lại JSON theo kiểu khác.

## 6. Sự kiện

Mỗi sự kiện đúng 7 trường theo đề, cộng `event_id` chỉ dùng để chống trùng:

```json
{
  "event_id": "b0c1d2e3-...",
  "ts": "2026-11-22T07:00:00+00:00",
  "device_id": "win-01",
  "child_id": null,
  "type": "app_start",
  "subject": "chrome.exe",
  "duration_sec": 0,
  "policy_id": "3"
}
```

- `type` chỉ nhận 9 giá trị: `app_start`, `app_stop`, `domain_query`, `blocked_app`, `blocked_domain`, `quota_warning`, `locked`, `unlock_request`, `override_granted`. Giá trị khác bị `422`.
- `device_id` trong từng sự kiện phải **trùng với thiết bị của token**, nếu không cả lô bị `403` và không lưu gì.
- `child_id` được phép là `null`. `ts` là chuỗi ISO 8601 (có `Z` hoặc `+00:00` đều nhận).
- `duration_sec` là số nguyên không âm. `policy_id` là chuỗi (`policy_version` dạng chuỗi, đã chốt).
- Một lô tối đa **100** sự kiện. Cả lô là một giao dịch: lưu hết hoặc không lưu gì.
- **Chống trùng:** server nhớ `event_id` theo từng thiết bị. Gửi lại cả lô thì nhận `{"received":3,"stored":0,"duplicate":3}`.
  Hai sự kiện cùng nội dung nhưng khác `event_id` đều được lưu (ví dụ hai lần hỏi cùng một tên miền trong một giây).

## 7. Agent xử lý mã trả về thế nào

| Mã | Ở đâu | Ý nghĩa | Agent làm gì |
|---|---|---|---|
| 200 | mọi nơi | Thành công | Xóa sự kiện khỏi hàng đợi (với `/agent/events`) |
| 400 | `/enroll` | Mã sai, hết hạn hoặc đã dùng | Báo phụ huynh tạo mã mới |
| 401 | `/agent/*` | Access token thiếu, sai hoặc hết hạn | Gọi `/token/refresh`, rồi thử lại |
| 401 | `/token/refresh` | Refresh token hết hạn, đã dùng hoặc máy bị gỡ | Ghép đôi lại từ đầu |
| 403 | `/agent/*` | `device_id` không khớp với token | Lỗi cấu hình, dừng, ghi log, không thử lại |
| 409 | `/enroll` | `device_id` đã được đăng ký | Đổi `device_id` hoặc nhờ phụ huynh gỡ máy cũ trên web |
| 422 | mọi nơi | Dữ liệu sai hình dạng (ví dụ `type` sai) | Lỗi của agent, ghi log, **không thử lại** lô đó |
| 5xx hoặc mất mạng | mọi nơi | Server hoặc mạng lỗi | Giữ trong hàng đợi, thử lại sau (tăng dần khoảng chờ) |

## 8. Thử nhanh bằng Python

```python
import hashlib, hmac, json, os, requests

BASE = "http://127.0.0.1:8000"   # qua https thì thêm verify="certs/ca.crt" vào mỗi lệnh gọi
KEY = os.environ["BEDUYAI_POLICY_KEY"].encode()


def canonical_json(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


# 1. Ghép đôi (mã lấy từ web phụ huynh, còn hạn 10 phút)
r = requests.post(f"{BASE}/enroll", json={"code": "K7M2QX4P", "device_id": "win-01"})
tokens = r.json()
headers = {"Authorization": "Bearer " + tokens["access_token"]}

# 2. Lấy luật và kiểm tra chữ ký
r = requests.get(f"{BASE}/agent/policy",
                 params={"device_id": "win-01", "applied_version": 0}, headers=headers)
body = r.json()
expected = hmac.new(KEY, canonical_json(body["policy"]), hashlib.sha256).hexdigest()
assert hmac.compare_digest(expected, body["signature"]), "chữ ký sai"

# 3. Gửi một lô sự kiện
event = {"event_id": "demo-1", "ts": "2026-11-22T07:00:00+00:00", "device_id": "win-01",
         "child_id": None, "type": "app_start", "subject": "chrome.exe",
         "duration_sec": 0, "policy_id": str(body["policy"]["policy_version"])}
r = requests.post(f"{BASE}/agent/events",
                  json={"device_id": "win-01", "events": [event]}, headers=headers)
print(r.status_code, r.json())

# 4. Khi access token hết hạn (401): đổi cặp mới, nhớ LƯU CẢ HAI token mới
r = requests.post(f"{BASE}/token/refresh", json={"refresh_token": tokens["refresh_token"]})
tokens = r.json()
```

Trên máy Trình, muốn thử khi chưa có web: tạo mã ghép đôi bằng `curl`
(đăng nhập tài khoản phụ huynh trước, `-c cookies.txt`, rồi `curl -b cookies.txt -X POST http://127.0.0.1:8000/pairing-codes`).

## 9. Lệnh khẩn qua WebSocket

Agent mở `/ws/agent?device_id=...` với header `Authorization: Bearer <access token>` và giữ kết nối. Máy chủ đẩy lệnh xuống:

```json
{"command": {"command_id": "c-17", "type": "add_time", "minutes": 15}, "signature": "<hex>"}
```

- `type` là `lock_now`, `add_time` (kèm `minutes`, 1 đến 240) hoặc `wipe_data`.
- Chữ ký tính trên đối tượng `command`, cách tính giống mục 5.
- Agent báo lại `processing`, rồi `applied` hoặc `failed`.
- Máy đang tắt thì lệnh nằm ở trạng thái `pending`, nối lại thì máy chủ gửi bù. Một lệnh có thể tới hai lần, agent nhận ra nhờ `command_id` và không làm lại.

Ví dụ lược bớt trường. Dạng đầy đủ ở mục WebSocket trong `agent/README.md`.

## 10. Gỡ cài đặt

`POST /agent/uninstall`, Bearer access token, thân `{"password": "<mật khẩu phụ huynh>"}`. Trả 200 và thu hồi mọi token của máy; 403 nếu sai mật khẩu; 429 nếu sai quá nhiều lần. Cả hai trường hợp đúng và sai đều ghi nhật ký.

## 11. Giới hạn

- Quy tắc đặt chung cho cả tài khoản phụ huynh, chưa tách theo từng bé. Máy đã gắn được với bé; `child_id` của sự kiện do máy chủ ghi theo máy.
- Khóa HMAC dùng chung nên phải nằm trên máy của trẻ.
- Token chỉ được kiểm lúc mở WebSocket.
