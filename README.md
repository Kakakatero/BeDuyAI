<div align="center">

# BeDuyAI

**Giúp cha mẹ cùng con đặt giờ dùng máy tính một cách minh bạch.**

![Python](https://img.shields.io/badge/Python-3.11-4d587d?style=flat-square)
![FastAPI](https://img.shields.io/badge/FastAPI-server-4d587d?style=flat-square)
![SQLite](https://img.shields.io/badge/SQLite-database-4d587d?style=flat-square)
![Tests](https://img.shields.io/badge/pytest-107%20passed-2e9d6a?style=flat-square)

</div>

Đồ án môn Mạng máy tính của nhóm Trình, Duy, Trí. Công cụ đồng hành, không phải phần mềm theo dõi lén: trẻ luôn thấy biểu tượng của chương trình và được xem cha mẹ đã thay đổi gì.

Hướng dẫn riêng cho phần chạy trên máy Windows của trẻ: [agent/README.md](agent/README.md).

## Tài khoản demo

Tạo bằng `python server/seed_demo.py` (xem mục Cài đặt, bước 5).

| Vai trò | Email | Mật khẩu | Thấy gì |
|---|---|---|---|
| Phụ huynh | `demo@beduyai.local` | `demo-phuhuynh-2026` | Luật 90 phút ngày thường, 150 phút cuối tuần; máy mẫu `may-demo-cua-an` với 7 ngày sự kiện |
| Trẻ (chỉ xem) | `be-an@beduyai.local` | `demo-be-an-2026` | "Hôm nay em đã dùng gì" và nhật ký thay đổi của cha mẹ |

Các tài khoản này chỉ dùng để thử trên máy của bạn. Máy mẫu không có agent thật nối vào nên luôn hiện ngoại tuyến.

## Kiến trúc

![Sơ đồ kiến trúc BeDuyAI](docs/hinh/h2_1_kien_truc.png)

Ba vai, mỗi vai một việc:

- **Dashboard** (trình duyệt của cha mẹ): đặt luật, ra lệnh, xem báo cáo.
- **Máy chủ**: lưu luật và sự kiện, **ký** luật và lệnh, ghi nhật ký kiểm toán. Máy chủ không bao giờ tự gọi vào máy trẻ.
- **Agent** (Windows Service trên máy trẻ): chủ động gọi ra máy chủ lấy luật mỗi 60 giây, giữ một đường WebSocket mở để nhận lệnh khẩn, kiểm chữ ký rồi mới thực thi.

![Luồng kết nối giữa phụ huynh, máy chủ và agent](docs/so-do-ket-noi.png)

Các loại "mã" dễ nhầm với nhau:

| Thứ | Dùng để | Ai giữ |
|---|---|---|
| Cookie phiên + mã CSRF | Chứng minh cha mẹ đã đăng nhập, và yêu cầu đến từ chính trang BeDuyAI | Trình duyệt |
| Mã ghép đôi (8 ký tự, 10 phút, một lần) | Gắn máy trẻ với tài khoản cha mẹ mà agent không cần biết mật khẩu | Cha mẹ đọc cho agent |
| Token thiết bị (access 15 phút, refresh 30 ngày) | Chứng minh "tôi là máy đã ghép đôi" | Agent |
| Chữ ký HMAC-SHA256 | Chứng minh luật và lệnh đúng của máy chủ, chưa bị sửa | Máy chủ ký, agent kiểm |
| Chứng chỉ TLS của nhóm | Mã hóa đường truyền, agent chỉ tin máy chủ của nhóm | Máy chủ đưa ra, agent ghim `ca.crt` |

Chi tiết giao thức cho người viết agent: [docs/GIAO-TIEP-AGENT.md](docs/GIAO-TIEP-AGENT.md).

## Đã có trong máy chủ

| Nhóm | Chức năng |
|---|---|
| Tài khoản | Mật khẩu ≥10 ký tự, băm Argon2id; khóa 15 phút sau 5 lần sai; giới hạn số lần sai theo IP |
| Phiên | Cookie `HttpOnly`, `SameSite=Lax`, `Secure` khi chạy https, hạn 12 giờ; đăng xuất hủy phiên phía máy chủ; mã CSRF cho mọi thao tác ghi |
| Vai trò | Phụ huynh tạo tài khoản chỉ-xem cho con; tài khoản trẻ bị từ chối ở mọi đường của phụ huynh |
| Phân quyền | Kiểm chủ sở hữu ngay trong câu truy vấn (chống IDOR): máy của nhà khác trả `404` |
| Ghép đôi | Mã 8 ký tự, 10 phút, dùng một lần, lưu dạng băm; tiêu thụ mã trong một giao dịch |
| Token thiết bị | Access 15 phút, refresh 30 ngày xoay vòng; gỡ máy là thu hồi token và cắt WebSocket |
| Chính sách | Giờ ngày thường/cuối tuần, lịch 7×48, chặn tên miền, ứng dụng (tên + SHA-256), ngân sách giờ theo nhóm ứng dụng, 6 nhóm phân loại, SafeSearch; có phiên bản và chữ ký HMAC |
| Lệnh khẩn | WebSocket `/ws/agent`: `lock_now`, `add_time`, `wipe_data`, có chữ ký; máy mất mạng thì lệnh nằm chờ, nối lại gửi bù |
| Sự kiện | Đúng 7 trường theo đề; gửi theo lô tối đa 100, chống trùng bằng `event_id` |
| Báo cáo | Theo ngày/tuần (giờ Việt Nam), top 10 ứng dụng và tên miền, số lần chặn, yêu cầu của trẻ; xuất CSV có chặn chèn công thức |
| Dữ liệu | Tự xóa sau 90 ngày; nút "xóa dữ liệu của con" xóa trên máy chủ và ra lệnh agent xóa bộ đệm |
| Kiểm toán | Ai, lúc nào, IP nào, giá trị cũ và mới; trẻ được xem phần thay đổi của cha mẹ |
| Kênh truyền | Chạy được bằng https/wss, TLS 1.2 trở lên, CA tự ký cho phòng lab |

## Cài đặt (khoảng 15 phút)

Cần Python 3.11 và Git.

**1. Lấy mã nguồn**

```bash
git clone https://github.com/Kakakatero/BeDuyAI.git
cd BeDuyAI
```

**2. Môi trường ảo và thư viện**

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r server/requirements.txt
```

**3. Tạo khóa bí mật**

```bash
python server/tao_khoa.py
```

Lệnh này tạo file `.env` với hai khóa: `BEDUYAI_POLICY_KEY` (ký luật và lệnh) và `BEDUYAI_DATA_KEY` (mã hóa nhật ký). Khóa đã có thì giữ nguyên, và khóa không bao giờ in ra màn hình. Agent phải đặt **cùng giá trị** `BEDUYAI_POLICY_KEY` trong biến môi trường; `BEDUYAI_DATA_KEY` chỉ máy chủ cần. File `.env` nằm trong `.gitignore`, không bao giờ đưa lên Git.

**4. Kiểm thử**

```bash
pytest -q
```

Phải ra `107 passed, 1 skipped` (102 kiểm thử máy chủ, 5 kịch bản tích hợp chạy máy chủ thật; tệp bị bỏ qua cần Windows và thư viện của agent). Kiểm thử dùng cơ sở dữ liệu tạm và khóa thử riêng, không đụng `beduyai.db` hay `.env`.

**5. Tạo tài khoản demo**

```bash
python server/seed_demo.py
```

**6. Chạy máy chủ**

```bash
uvicorn main:app --app-dir server --port 8000
```

Mở <http://127.0.0.1:8000>, đăng nhập bằng tài khoản demo. Trang thử API ở <http://127.0.0.1:8000/docs>.

**7. Thử trọn luồng không cần máy Windows**

Để máy chủ chạy, mở cửa sổ khác:

```bash
python scripts/gia_lap_agent.py
```

Script đóng vai cả cha mẹ lẫn agent: ghép đôi, lấy luật và kiểm chữ ký, gửi sự kiện, nhận lệnh khóa qua WebSocket. Kết quả mong đợi: `TẤT CẢ ĐỀU ĐÚNG: 12 kiểm tra qua`.

## Chạy bằng https (cho agent trên máy khác)

Đề cho phép CA tự ký trong phòng lab. Tạo CA của nhóm một lần:

```bash
mkdir -p certs && cd certs
openssl req -x509 -newkey rsa:2048 -nodes -days 365 -keyout ca.key -out ca.crt \
  -subj "/CN=BeDuyAI Lab CA" \
  -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign"
openssl req -newkey rsa:2048 -nodes -keyout server.key -out server.csr -subj "/CN=beduyai-server"
cd ..
```

Ký chứng chỉ máy chủ cho IP hiện tại (chạy lại mỗi khi đổi mạng; trên Linux/Windows truyền IP vào):

```bash
bash scripts/lam_lai_chung_chi.sh             # macOS tự lấy IP Wi-Fi
bash scripts/lam_lai_chung_chi.sh 192.168.1.10
```

Chạy máy chủ cho máy khác trong mạng gọi vào:

```bash
BEDUYAI_COOKIE_SECURE=1 uvicorn main:app --app-dir server --host 0.0.0.0 --port 8443 \
  --ssl-keyfile certs/server.key --ssl-certfile certs/server.crt
```

Chỉ gửi `certs/ca.crt` cho agent (file công khai). `ca.key` và `server.key` là khóa bí mật: thư mục `certs/` nằm trong `.gitignore`. Thử xong nhớ tắt máy chủ, vì `--host 0.0.0.0` mở nó ra cả mạng.

Script giả lập cũng chạy được qua https:

```bash
BEDUYAI_CA_FILE=certs/ca.crt python scripts/gia_lap_agent.py https://127.0.0.1:8443
```

## Thử nhanh bằng `curl`

Thao tác ghi cần header `X-CSRF-Token` lấy từ cookie `csrf_token` (đã lưu trong `cookies.txt` sau khi đăng nhập).

```bash
# Đăng nhập, lưu cookie
curl -c cookies.txt -X POST http://127.0.0.1:8000/login -H "Content-Type: application/json" \
  -d '{"email":"demo@beduyai.local","password":"demo-phuhuynh-2026"}'
CSRF=$(awk '$6=="csrf_token"{print $7}' cookies.txt)

# Tạo mã ghép đôi
curl -b cookies.txt -X POST http://127.0.0.1:8000/pairing-codes -H "X-CSRF-Token: $CSRF"

# Xem báo cáo 7 ngày
curl -b cookies.txt "http://127.0.0.1:8000/reports/summary?days=7"
```

`cookies.txt` chứa mã phiên đăng nhập, không đưa lên Git.

## Các đường dẫn

**Cha mẹ (cookie; thao tác ghi cần `X-CSRF-Token`):**

| Phương thức | Đường dẫn | Việc làm |
|---|---|---|
| POST | `/register`, `/login`, `/logout` | Đăng ký, đăng nhập, đăng xuất |
| GET, DELETE | `/me` | Xem mình là ai (kèm `role`); xóa tài khoản và toàn bộ dữ liệu |
| GET, PUT | `/policy` | Xem và sửa chính sách |
| POST | `/pairing-codes` | Tạo mã ghép đôi |
| GET | `/devices` | Thiết bị, trạng thái trực tuyến, phiên bản luật đang áp |
| PUT | `/devices/{device_id}/child` | Gắn máy với một bé, hoặc để dùng chung |
| POST | `/agent/uninstall` | Gỡ cài đặt trên máy của con: kiểm mật khẩu phụ huynh, thu hồi token (Bearer) |
| DELETE | `/devices/{device_id}` | Gỡ thiết bị: xóa sự kiện, thu hồi token, cắt WebSocket |
| POST | `/devices/{device_id}/commands` | Lệnh khẩn `lock_now` hoặc `add_time` (1–240 phút) |
| GET | `/events` | Sự kiện gần đây |
| DELETE | `/events` | Xóa toàn bộ dữ liệu của con, kèm lệnh `wipe_data` cho agent |
| GET | `/reports/summary?days=7` | Báo cáo theo ngày, tuần, top 10, số lần chặn, yêu cầu của trẻ |
| GET | `/reports/export.csv?days=7` | Xuất sự kiện ra CSV |
| GET, POST | `/child-accounts` | Xem, tạo tài khoản chỉ-xem cho con |
| DELETE | `/child-accounts/{id}` | Xóa tài khoản của con |
| GET | `/audit` | Nhật ký kiểm toán |

**Quản trị viên** (tạo bằng `python server/tao_admin.py <email>`): `GET /admin/overview`, chỉ có số tổng, không có dữ liệu của gia đình nào.

**Trẻ (tài khoản chỉ-xem):**

| Phương thức | Đường dẫn | Việc làm |
|---|---|---|
| GET | `/child/today` | Hôm nay em đã dùng gì: giới hạn, ứng dụng, số lần bị chặn, số lần xin thêm giờ |
| GET | `/child/audit` | Cha mẹ đã thay đổi gì, lúc nào |

**Agent trên máy trẻ (token thiết bị):**

| Phương thức | Đường dẫn | Xác thực | Việc làm |
|---|---|---|---|
| POST | `/enroll` | mã ghép đôi | Ghép đôi, nhận cặp token |
| POST | `/token/refresh` | refresh token | Đổi cặp token mới |
| GET | `/agent/policy` | Bearer | Lấy chính sách có chữ ký (cũng là nhịp tim) |
| POST | `/agent/events` | Bearer | Gửi sự kiện theo lô |
| WebSocket | `/ws/agent?device_id=…` | Bearer | Nhận lệnh khẩn có chữ ký, báo `processing` / `applied` / `failed` |

Chung: `GET /health` kiểm tra máy chủ còn sống.

## Cấu trúc thư mục

```
beduyai/
├── agent/          # chạy trên máy Windows của trẻ (có README riêng)
├── server/         # máy chủ FastAPI: main.py, seed_demo.py, tao_khoa.py, tao_admin.py
├── dashboard/      # giao diện web của cha mẹ và của con
├── tests/          # test_server.py (102), test_tich_hop.py (5 kịch bản), test_agent_voi_server.py (4, chỉ Windows)
├── scripts/        # giả lập agent, đo độ trễ, ký lại chứng chỉ
├── docs/           # báo cáo, giao thức, quyền riêng tư, số đo
├── demo/           # video demo
└── README.md
```

Không có trong Git: `.env`, `certs/`, `beduyai.db`, `cookies.txt`.

## Giới hạn hiện tại

- Luật đặt chung cho cả tài khoản phụ huynh, chưa tách theo từng bé. Máy thì đã gắn được với từng bé.
- "Mở khóa" gửi lệnh cộng 1 phút, vì agent mở khóa khi được cộng giờ.
- Khóa HMAC dùng chung nằm trên máy của trẻ; bản sau nên đổi sang chữ ký khóa công khai (Ed25519).

## Nhóm

| Thành viên | Phụ trách |
|---|---|
| Trình | Máy chủ, mô hình dữ liệu, API, bảo mật, lệnh khẩn, báo cáo |
| Duy | Giao diện web, nối API, giao diện cho trẻ |
| Trí | Agent Windows, DNS, chặn ứng dụng, đo hiệu năng |