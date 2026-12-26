"""Giả lập một agent (máy trẻ) để thử server BeDuyAI chạy trọn luồng.

Cách dùng (server đang chạy ở cửa sổ Terminal khác):
    uvicorn main:app --app-dir server --port 8000
    python scripts/gia_lap_agent.py
    python scripts/gia_lap_agent.py http://192.168.1.10:8000   (server ở máy khác)

Script đóng cả hai vai:
  - Bố mẹ: đăng nhập, tạo mã ghép đôi, bấm lệnh khẩn.
  - Agent: ghép đôi, lấy luật và kiểm chữ ký, gửi sự kiện, nối WebSocket nhận lệnh.
Khóa BEDUYAI_POLICY_KEY đọc từ biến môi trường hoặc file .env, không bao giờ in ra.
"""

import hashlib
import hmac
import json
import os
import secrets
import sys
import time
import ssl
from datetime import datetime, timezone
from pathlib import Path

import httpx
from websockets.sync.client import connect

SERVER = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")
WS_SERVER = SERVER.replace("http://", "ws://", 1).replace("https://", "wss://", 1)
PARENT_EMAIL = "giaLap@beduyai.local"
PARENT_PASSWORD = "matkhau-gia-lap-123"
DEVICE_ID = "may-gia-lap-" + secrets.token_hex(3)
CA_FILE = os.environ.get("BEDUYAI_CA_FILE")  # ví dụ certs/ca.crt khi chạy https
SSL_CTX = ssl.create_default_context(cafile=CA_FILE) if SERVER.startswith("https") else None
VERIFY = SSL_CTX if SSL_CTX is not None else True

passed = 0


def ok(msg):
    global passed
    passed += 1
    print(f"  [OK]  {msg}")


def fail(msg):
    print(f"  [LỖI] {msg}")
    sys.exit(1)


def step(title):
    print(f"\n== {title}")


def load_key() -> bytes:
    key = os.environ.get("BEDUYAI_POLICY_KEY")
    if not key:
        for env_file in (Path.cwd() / ".env", Path(__file__).resolve().parent.parent / ".env"):
            if env_file.exists():
                for line in env_file.read_text(encoding="utf-8").splitlines():
                    name, sep, value = line.strip().partition("=")
                    if sep and name.strip() == "BEDUYAI_POLICY_KEY":
                        key = value.strip().strip('"').strip("'")
                break
    if not key:
        fail("Không tìm thấy BEDUYAI_POLICY_KEY (biến môi trường hoặc file .env)")
    return key.encode("utf-8")


KEY = load_key()


def signature_ok(obj, signature) -> bool:
    body = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    expected = hmac.new(KEY, body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


print(f"Server: {SERVER}")
print(f"Máy giả lập: {DEVICE_ID}")

# ---------------------------------------------------------------- bố mẹ
step("1. Bố mẹ đăng nhập và tạo mã ghép đôi")
parent = httpx.Client(base_url=SERVER, timeout=10, verify=VERIFY)
try:
    parent.get("/health")
except httpx.ConnectError as e:
    fail(f"Không nối được {SERVER}: {e}\n"
         "        Server đã chạy chưa? Nếu là https thì đã đặt BEDUYAI_CA_FILE=certs/ca.crt chưa?")
parent.post("/register", json={"email": PARENT_EMAIL, "password": PARENT_PASSWORD})
r = parent.post("/login", json={"email": PARENT_EMAIL, "password": PARENT_PASSWORD})
if r.status_code != 200:
    fail(f"Đăng nhập thất bại: {r.status_code} {r.text}")
ok("Đăng nhập được")
parent.headers["X-CSRF-Token"] = parent.cookies.get("csrf_token", "")
r = parent.post("/pairing-codes")
if r.status_code != 200:
    fail(f"Tạo mã thất bại: {r.status_code} {r.text}")
code = r.json()["code"]
ok(f"Có mã ghép đôi 8 ký tự, hạn {r.json()['expires_in_sec']} giây")

# ---------------------------------------------------------------- agent
step("2. Agent ghép đôi bằng mã")
agent = httpx.Client(base_url=SERVER, timeout=10, verify=VERIFY)
r = agent.post("/enroll", json={"code": code, "device_id": DEVICE_ID})
if r.status_code != 200:
    fail(f"Ghép đôi thất bại: {r.status_code} {r.text}")
tokens = r.json()
auth = {"Authorization": "Bearer " + tokens["access_token"]}
ok("Nhận được access token và refresh token")
r = agent.post("/enroll", json={"code": code, "device_id": DEVICE_ID + "-2"})
if r.status_code == 400:
    ok("Dùng lại mã lần hai bị từ chối (mã chỉ dùng một lần)")
else:
    fail(f"Mã dùng lại vẫn được chấp nhận: {r.status_code}")

step("3. Agent lấy luật và kiểm chữ ký HMAC")
r = agent.get("/agent/policy", params={"device_id": DEVICE_ID}, headers=auth)
if r.status_code != 200:
    fail(f"Lấy luật thất bại: {r.status_code} {r.text}")
body = r.json()
policy = body["policy"]
if not signature_ok(policy, body["signature"]):
    fail("Chữ ký luật không khớp (khóa trên máy này khác khóa của server?)")
ok("Chữ ký luật đúng")
tampered = dict(policy, quota_minutes={"weekday": 999, "weekend": 999})
if not signature_ok(tampered, body["signature"]):
    ok("Luật bị sửa thì chữ ký không còn khớp")
else:
    fail("Luật bị sửa mà chữ ký vẫn khớp")
version = policy.get("version", policy.get("policy_version", 0))
print(f"        quota: {policy.get('quota_minutes')}, phiên bản luật: {version}")

step("4. Agent gửi sự kiện theo lô (gửi hai lần để thử chống trùng)")
batch = {
    "device_id": DEVICE_ID,
    "events": [
        {
            "event_id": f"{DEVICE_ID}-{i}",
            "ts": now_iso(),
            "device_id": DEVICE_ID,
            "type": etype,
            "subject": subject,
            "duration_sec": 0,
            "policy_id": str(version),
        }
        for i, (etype, subject) in enumerate(
            [("app_start", "notepad.exe"), ("domain_query", "example.com"), ("blocked_domain", "trochoi-thu.test")]
        )
    ],
}
r1 = agent.post("/agent/events", json=batch, headers=auth)
r2 = agent.post("/agent/events", json=batch, headers=auth)
if r1.status_code != 200 or r2.status_code != 200:
    fail(f"Gửi sự kiện thất bại: {r1.status_code} {r1.text} / {r2.status_code} {r2.text}")
if r1.json()["stored"] == 3 and r2.json()["stored"] == 0 and r2.json()["duplicate"] == 3:
    ok("Lần 1 lưu 3 sự kiện, lần 2 không lưu trùng")
else:
    fail(f"Kết quả chống trùng không đúng: {r1.json()} / {r2.json()}")

# ---------------------------------------------------------------- lệnh khẩn
step("5. Lệnh khẩn qua WebSocket: bố mẹ bấm 'khóa ngay'")
with connect(f"{WS_SERVER}/ws/agent?device_id={DEVICE_ID}", additional_headers=auth, ssl=SSL_CTX) as ws:
    time.sleep(0.3)  # chờ server ghi nhận đường dây
    t0 = time.perf_counter()
    r = parent.post(f"/devices/{DEVICE_ID}/commands", json={"type": "lock_now"})
    if r.status_code != 200 or r.json()["status"] != "sent":
        fail(f"Bố mẹ gửi lệnh thất bại: {r.status_code} {r.text}")
    msg = json.loads(ws.recv(timeout=5))
    latency_ms = (time.perf_counter() - t0) * 1000
    cmd = msg["command"]
    if cmd["type"] != "lock_now" or not signature_ok(cmd, msg["signature"]):
        fail(f"Lệnh nhận được sai hoặc chữ ký không khớp: {msg}")
    ok(f"Agent nhận lệnh lock_now có chữ ký đúng sau {latency_ms:.0f} ms (đề yêu cầu < 5000 ms)")
    ws.send(json.dumps({"command_id": cmd["command_id"], "status": "processing"}))
    ws.send(json.dumps({"command_id": cmd["command_id"], "status": "applied", "detail": "gia lap da khoa"}))
    time.sleep(0.3)
    lock_id = cmd["command_id"]

step("6. Máy mất mạng: lệnh 'cộng 15 phút' nằm chờ, nối lại thì nhận bù")
time.sleep(0.3)
r = parent.post(f"/devices/{DEVICE_ID}/commands", json={"type": "add_time", "minutes": 15})
if r.status_code != 200 or r.json()["status"] != "pending":
    fail(f"Lệnh lúc máy tắt phải nằm chờ: {r.status_code} {r.text}")
ok("Máy không nối: lệnh ở trạng thái pending")
with connect(f"{WS_SERVER}/ws/agent?device_id={DEVICE_ID}", additional_headers=auth, ssl=SSL_CTX) as ws:
    msg = json.loads(ws.recv(timeout=5))
    cmd = msg["command"]
    if cmd["command_id"] == lock_id:
        fail("Lệnh khóa đã báo applied mà vẫn bị gửi lại")
    if cmd["type"] != "add_time" or cmd.get("minutes") != 15 or not signature_ok(cmd, msg["signature"]):
        fail(f"Lệnh bù sai: {msg}")
    ok("Nối lại nhận đúng lệnh add_time 15 phút, chữ ký đúng, không lặp lệnh cũ")
    ws.send(json.dumps({"command_id": cmd["command_id"], "status": "applied", "detail": "gia lap +15"}))
    time.sleep(0.3)

step("7. Bố mẹ xem lại trên server")
r = parent.get("/devices")
mine = [d for d in r.json() if d.get("device_id") == DEVICE_ID] if r.status_code == 200 else []
if mine and mine[0].get("online"):
    ok("Danh sách thiết bị hiện máy giả lập đang online")
else:
    fail(f"Không thấy máy online trong /devices: {r.status_code} {r.text}")
r = parent.get("/audit")
text = r.text
if "command_created" in text and "command_applied" in text:
    ok("Nhật ký có ghi lệnh tạo ra và lệnh đã áp dụng")
else:
    fail(f"Nhật ký thiếu dòng về lệnh: {text[:300]}")

print(f"\nTẤT CẢ ĐỀU ĐÚNG: {passed} kiểm tra qua. Server chạy trọn luồng ghép đôi -> luật -> sự kiện -> lệnh khẩn.")
print(f"(Muốn dọn: bố mẹ gỡ thiết bị {DEVICE_ID} trên dashboard.)")
