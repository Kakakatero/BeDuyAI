"""Đo độ trễ áp quy tắc mới (phụ lục M4): từ lúc bố mẹ lưu quy tắc tới lúc agent báo đã áp bản mới.

Chạy trên máy server (Mac), ở thư mục beduyai, trong lúc server và agent thật đang chạy:
    BEDUYAI_CA_FILE=certs/ca.crt python scripts/do_do_tre_quy_tac.py https://127.0.0.1:8443 <device_id> <email> <mat_khau>

Mặc định lấy 30 mẫu, mất khoảng 30 phút. Mỗi mẫu đổi hạn mức cuối tuần qua lại 1 phút, các luật khác giữ nguyên.
Trước mỗi mẫu script chờ ngẫu nhiên 5 đến 60 giây để không trùng pha với nhịp tim 60 giây của agent.
Đo xong (kể cả khi bấm Ctrl+C) script trả hạn mức về như cũ.
Mốc cuối là lúc bảng devices có applied_version mới, theo đồng hồ của máy server. Kết quả ghi vào do-tre-quy-tac.csv.
"""

import csv
import os
import random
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
GAP_MIN, GAP_MAX = float(os.environ.get("GAP_MIN", "5")), float(os.environ.get("GAP_MAX", "60"))
TIMEOUT = float(os.environ.get("TIMEOUT", "130"))
DB_PATH = os.environ.get("BEDUYAI_DB", "beduyai.db")
CA_FILE = os.environ.get("BEDUYAI_CA_FILE")
VERIFY = ssl.create_default_context(cafile=CA_FILE) if SERVER.startswith("https") else True

client = httpx.Client(base_url=SERVER, timeout=10, verify=VERIFY)
FIELDS = ("daily_limit_minutes", "blocked_domains", "weekend_limit_minutes")


def login():
    r = client.post("/login", json={"email": EMAIL, "password": PASSWORD})
    if r.status_code != 200:
        sys.exit(f"Đăng nhập thất bại: {r.status_code} {r.text}")
    client.headers["X-CSRF-Token"] = client.cookies.get("csrf_token", "")


def save(weekend):
    """Đọc luật hiện tại rồi chỉ đổi hạn mức cuối tuần, để không ghi đè thứ bố mẹ vừa sửa trên web."""
    now = client.get("/policy").json()
    r = client.put("/policy", json={**{k: now[k] for k in FIELDS}, "weekend_limit_minutes": weekend})
    if r.status_code != 200:
        sys.exit(f"Lưu quy tắc thất bại: {r.status_code} {r.text}")
    return r.json()["policy_version"]


def applied():
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute("SELECT applied_version FROM devices WHERE device_id = ?", (DEVICE_ID,)).fetchone()
    return (row[0] or 0) if row else None


login()
if applied() is None:
    sys.exit(f"Không thấy máy {DEVICE_ID} trong {DB_PATH}.")
old = client.get("/policy").json()["weekend_limit_minutes"]
other = old + 1 if old < 1440 else old - 1
rows = []
print(f"Đo {SAMPLES} mẫu trên {DEVICE_ID}, khoảng {SAMPLES} phút. Đừng để máy nào ngủ.")
try:
    for i in range(1, SAMPLES + 1):
        time.sleep(random.uniform(GAP_MIN, GAP_MAX))
        start = time.monotonic()
        version = save(other if i % 2 else old)
        while time.monotonic() - start < TIMEOUT and applied() < version:
            time.sleep(0.1)
        sec = time.monotonic() - start
        ok = applied() >= version
        rows.append((i, version, "applied" if ok else "qua-gio", round(sec, 2) if ok else ""))
        print(f"  {i:2d}. {sec:6.2f} giây" if ok else f"  {i:2d}. quá {TIMEOUT:.0f} giây chưa áp", flush=True)
except KeyboardInterrupt:
    print("\nDừng giữa chừng.")
finally:
    save(old)
    print(f"Đã trả hạn mức cuối tuần về {old} phút.")
    with open("do-tre-quy-tac.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["lan", "policy_version", "trang_thai", "do_tre_giay"])
        w.writerows(rows)

values = sorted(r[3] for r in rows if r[2] == "applied")
if len(values) < 2:
    sys.exit("Quá ít mẫu thành công để tính thống kê.")
q = statistics.quantiles(values, n=100, method="inclusive")
print(f"Thành công: {len(values)}/{len(rows)}")
print(f"p50 = {statistics.median(values):.2f} giây | p95 = {q[94]:.2f} giây | "
      f"nhỏ nhất = {values[0]:.2f} | lớn nhất = {values[-1]:.2f}")
print("Đề yêu cầu trong 60 giây. Đã ghi chi tiết vào do-tre-quy-tac.csv")
