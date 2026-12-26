"""Tạo tài khoản demo và dữ liệu mẫu cho BeDuyAI (README ghi sẵn tài khoản này).

Chạy ở thư mục beduyai (cần file .env có BEDUYAI_POLICY_KEY, giống lúc chạy server):
    python server/seed_demo.py

Script gọi chính các đường API của server (đăng ký, đăng nhập, tạo mã ghép đôi, ghép đôi,
đặt luật, gửi sự kiện) ngay trong tiến trình, không cần bật uvicorn. Dữ liệu ghi vào
CSDL mà server dùng (beduyai.db, hoặc đường dẫn trong biến BEDUYAI_DB).
Chạy lại nhiều lần không sao: thứ gì đã có thì bỏ qua.

Tên miền mẫu chỉ gồm miền giáo dục, báo chí và miền thử nghiệm trung tính (.test), theo quy định của đề.
"""

import os
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # để import được main.py

from fastapi.testclient import TestClient  # noqa: E402

from main import app  # noqa: E402

PARENT = {"email": "demo@beduyai.local", "password": "demo-phuhuynh-2026"}
CHILD = {"email": "be-an@beduyai.local", "password": "demo-be-an-2026"}
DEVICE_ID = "may-demo-cua-an"
DAYS = 7

APPS = [("chrome.exe", 1500), ("winword.exe", 900), ("scratch.exe", 1200), ("minecraft.exe", 1800)]
ALLOWED_DOMAINS = ["wikipedia.org", "khanacademy.org", "hcmus.edu.vn", "vnexpress.net", "example.com"]
BLOCKED_DOMAINS = ["trochoi-thu.test", "mangxahoi-thu.test"]


def check(r, *ok):
    if r.status_code not in (200, *ok):
        raise SystemExit(f"[LỖI] {r.request.method} {r.request.url.path}: {r.status_code} {r.text}")
    return r


def make_events(rng):
    """Sự kiện của 7 ngày gần nhất, giờ Việt Nam, rải từ 15:00 tới 20:00 mỗi ngày."""
    vn = timezone(timedelta(hours=7))
    today = datetime.now(vn).replace(hour=15, minute=0, second=0, microsecond=0)
    events, n = [], 0

    def add(ts, etype, subject, dur=0):
        nonlocal n
        n += 1
        events.append({
            "event_id": f"demo-{n}", "ts": ts.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "device_id": DEVICE_ID, "child_id": None, "type": etype, "subject": subject,
            "duration_sec": dur, "policy_id": "1",
        })

    for back in range(DAYS - 1, -1, -1):
        day = today - timedelta(days=back)
        t = day
        for app_name, base in APPS:
            dur = int(base * rng.uniform(0.5, 1.3))
            add(t, "app_start", app_name)
            add(t + timedelta(seconds=dur), "app_stop", app_name, dur)
            t += timedelta(minutes=rng.randint(10, 30))
        for domain in ALLOWED_DOMAINS:
            for _ in range(rng.randint(1, 4)):
                add(day + timedelta(minutes=rng.randint(0, 300)), "domain_query", domain)
        for domain in BLOCKED_DOMAINS:
            for _ in range(rng.randint(0, 3)):
                add(day + timedelta(minutes=rng.randint(0, 300)), "blocked_domain", domain)
        if back % 2 == 0:
            add(day + timedelta(minutes=200), "blocked_app", "game-bi-chan.exe")
        if back in (0, 3):
            add(day + timedelta(minutes=280), "quota_warning", "còn 10 phút")
            add(day + timedelta(minutes=290), "unlock_request", "Xin thêm 15 phút để làm xong bài")

    # Chỉ gửi sự kiện đã xảy ra (hôm nay sau 15:00 có thể chưa tới giờ)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return [e for e in events if e["ts"] <= now]


def seed():
    parent = TestClient(app)
    check(parent.post("/register", json=PARENT), 409)
    check(parent.post("/login", json=PARENT))
    parent.headers["X-CSRF-Token"] = parent.cookies.get("csrf_token", "")

    check(parent.put("/policy", json={
        "daily_limit_minutes": 90, "weekend_limit_minutes": 150,
        "blocked_domains": BLOCKED_DOMAINS,
        "blocked_apps": [{"name": "game-bi-chan.exe", "label": "Game bị chặn (mẫu)"}],
    }))
    child_new = check(parent.post("/child-accounts", json=CHILD), 409).status_code == 200

    devices = check(parent.get("/devices")).json()
    sent = 0
    if any(d.get("device_id") == DEVICE_ID for d in devices):
        print(f"Máy {DEVICE_ID} đã có, không gửi lại sự kiện mẫu.")
    else:
        code = check(parent.post("/pairing-codes")).json()["code"]
        tokens = check(TestClient(app).post("/enroll", json={"code": code, "device_id": DEVICE_ID})).json()
        auth = {"Authorization": "Bearer " + tokens["access_token"]}
        agent = TestClient(app)
        events = make_events(random.Random(2026))
        for i in range(0, len(events), 100):  # mỗi lô tối đa 100 sự kiện
            r = check(agent.post("/agent/events", json={"device_id": DEVICE_ID, "events": events[i:i + 100]},
                                 headers=auth))
            sent += r.json()["stored"]
        # Số phút đã dùng mỗi ngày: agent thật gửi kèm nhịp tim, ở đây giả lập 7 nhịp tim của 7 ngày
        rng = random.Random(7)
        today = datetime.now(timezone(timedelta(hours=7))).date()
        for back in range(DAYS):
            check(agent.get("/agent/policy", headers=auth, params={
                "device_id": DEVICE_ID, "applied_version": 1,
                "used_sec": rng.randint(40, 88) * 60, "usage_day": (today - timedelta(days=back)).isoformat()}))
        # Máy này là của bé An
        child_id = check(parent.get("/child-accounts")).json()[0]["id"]
        check(parent.put(f"/devices/{DEVICE_ID}/child", json={"child_id": child_id}))

    return {"child_created": child_new, "events_stored": sent}


if __name__ == "__main__":
    result = seed()
    print(f"Đã lưu {result['events_stored']} sự kiện mẫu.")
    print()
    print("Tài khoản demo (ghi trong README):")
    print(f"  Phụ huynh: {PARENT['email']} / {PARENT['password']}")
    print(f"  Trẻ (chỉ xem): {CHILD['email']} / {CHILD['password']}")
    print(f"  Máy mẫu: {DEVICE_ID} (chỉ có dữ liệu, không có agent thật nối vào)")
    print(f"CSDL: {os.environ.get('BEDUYAI_DB', 'beduyai.db')}")
