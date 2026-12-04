"""Đo độ trễ lệnh khẩn (phụ lục M4): từ lúc bố mẹ gửi lệnh tới lúc agent báo 'applied'.

Chạy trên máy server (Mac), ở thư mục beduyai, trong lúc server và agent thật đang chạy:
    BEDUYAI_CA_FILE=certs/ca.crt python scripts/do_do_tre.py https://127.0.0.1:8443 <device_id> <email> <mat_khau>

Mặc định gửi 30 lệnh add_time 1 phút, cách nhau 3 giây (mỗi lệnh cộng 1 phút vào máy trẻ).
Độ trễ lấy từ bảng commands: updated_at (agent báo applied) - created_at (server nhận lệnh),
cả hai theo đồng hồ server nên không bị lệch giờ giữa hai máy.
Kết quả in ra màn hình và ghi vào do-tre-lenh-khan.csv.
"""

import csv
import os
import sqlite3
import ssl
import statistics
import sys
import time

import httpx

if len(sys.argv) < 5:
    print(__doc__)
    sys.exit(1)

SERVER, DEVICE_ID, EMAIL, PASSWORD = sys.argv[1].rstrip("/"), sys.argv[2], sys.argv[3], sys.argv[4]
SAMPLES = int(os.environ.get("SAMPLES", "30"))
GAP_SEC = float(os.environ.get("GAP_SEC", "3"))
DB_PATH = os.environ.get("BEDUYAI_DB", "beduyai.db")
CA_FILE = os.environ.get("BEDUYAI_CA_FILE")
VERIFY = ssl.create_default_context(cafile=CA_FILE) if SERVER.startswith("https") else True

client = httpx.Client(base_url=SERVER, timeout=10, verify=VERIFY)
r = client.post("/login", json={"email": EMAIL, "password": PASSWORD})
if r.status_code != 200:
    sys.exit(f"Đăng nhập thất bại: {r.status_code} {r.text}")
client.headers["X-CSRF-Token"] = client.cookies.get("csrf_token", "")


def status_of(command_id):
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT status, created_at, updated_at FROM commands WHERE command_id = ?",
            (command_id,),
        ).fetchone()
    return row


rows = []
print(f"Gửi {SAMPLES} lệnh add_time 1 phút tới {DEVICE_ID}, cách nhau {GAP_SEC} giây...")
for i in range(1, SAMPLES + 1):
    r = client.post(f"/devices/{DEVICE_ID}/commands", json={"type": "add_time", "minutes": 1})
    if r.status_code != 200:
        sys.exit(f"Gửi lệnh {i} thất bại: {r.status_code} {r.text}")
    body = r.json()
    if not body.get("online"):
        sys.exit(f"Lệnh {i}: agent không nối WebSocket (status={body.get('status')}). Dừng đo.")
    cid = body["command_id"]

    deadline = time.time() + 10
    row = None
    while time.time() < deadline:
        row = status_of(cid)
        if row and row[0] in ("applied", "failed"):
            break
        time.sleep(0.05)

    if row and row[0] == "applied":
        ms = (row[2] - row[1]) * 1000
        rows.append((i, cid, "applied", round(ms, 1)))
        print(f"  {i:2d}. {ms:7.1f} ms")
    else:
        state = row[0] if row else "khong-thay"
        rows.append((i, cid, state, ""))
        print(f"  {i:2d}. không xong trong 10 s (trạng thái: {state})")
    time.sleep(GAP_SEC)

with open("do-tre-lenh-khan.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["lan", "command_id", "trang_thai", "do_tre_ms"])
    w.writerows(rows)

values = sorted(r[3] for r in rows if r[2] == "applied")
print()
if len(values) < 2:
    sys.exit("Quá ít mẫu thành công để tính thống kê.")
q = statistics.quantiles(values, n=100, method="inclusive")
print(f"Thành công: {len(values)}/{SAMPLES}")
print(f"p50 = {statistics.median(values):.1f} ms | p95 = {q[94]:.1f} ms | "
      f"nhỏ nhất = {values[0]:.1f} ms | lớn nhất = {values[-1]:.1f} ms")
print("Đề yêu cầu lệnh khẩn < 5000 ms. Đã ghi chi tiết vào do-tre-lenh-khan.csv")
