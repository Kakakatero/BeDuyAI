import os
import tempfile
import time

os.environ["BEDUYAI_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["BEDUYAI_POLICY_KEY"] = "khoa-chi-dung-de-thu-nghiem"

from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_events_requires_login():
    r = client.get("/events")
    assert r.status_code == 401


def test_register_twice_conflict():
    body = {"email": "t@test.com", "password": "matkhau123"}
    assert client.post("/register", json=body).status_code == 200
    assert client.post("/register", json=body).status_code == 409

EVENT = {
    "ts": "2026-11-11T12:00:00Z", "device_id": "d-a", "child_id": "an",
    "type": "app_start", "subject": "chrome.exe",
    "duration_sec": 0, "policy_id": "1",
}


def make_client(email, password="matkhau123"):
    c = TestClient(app)
    c.post("/register", json={"email": email, "password": password})
    r = c.post("/login", json={"email": email, "password": password})
    assert r.status_code == 200
    c.headers["X-CSRF-Token"] = c.cookies.get("csrf_token", "")
    return c


def test_login_wrong_password():
    client.post("/register", json={"email": "w@test.com", "password": "matkhau123"})
    r = client.post("/login", json={"email": "w@test.com", "password": "sai"})
    assert r.status_code == 401


def test_event_invalid_type_rejected():
    a = make_client("a1@test.com")
    a.post("/devices", json={"device_id": "d-a1"})
    bad = {**EVENT, "device_id": "d-a1", "type": "hello"}
    assert a.post("/events", json=bad).status_code == 422


def test_duplicate_event_ignored():
    a = make_client("a2@test.com")
    a.post("/devices", json={"device_id": "d-a2"})
    ev = {**EVENT, "device_id": "d-a2"}
    assert a.post("/events", json=ev).json()["stored"] is True
    assert a.post("/events", json=ev).json()["duplicate"] is True
    assert len(a.get("/events").json()) == 1


def test_other_parent_cannot_use_device():
    a = make_client("a3@test.com")
    b = make_client("b3@test.com")
    a.post("/devices", json={"device_id": "d-a3"})
    ev = {**EVENT, "device_id": "d-a3"}
    assert b.post("/events", json=ev).status_code == 403
    assert b.get("/events").json() == []


def test_logout_invalidates_session_on_server():
    a = make_client("a4@test.com")
    old_token = a.cookies.get("session")
    assert a.get("/me").status_code == 200
    a.post("/logout")
    r = a.get("/me", cookies={"session": old_token})
    assert r.status_code == 401

def test_policy_requires_login():
    assert client.get("/policy").status_code == 401


def test_policy_version_increases():
    a = make_client("p1@test.com")
    assert a.get("/policy").json()["policy_version"] == 0
    body = {"daily_limit_minutes": 90, "blocked_domains": ["games.example.net"]}
    assert a.put("/policy", json=body).json()["policy_version"] == 1
    assert a.put("/policy", json=body).json()["policy_version"] == 2


def test_policy_rejects_bad_limit():
    a = make_client("p2@test.com")
    bad = {"daily_limit_minutes": 5000, "blocked_domains": []}
    assert a.put("/policy", json=bad).status_code == 422

def test_audit_requires_login():
    assert client.get("/audit").status_code == 401


def test_audit_records_actions():
    a = make_client("au1@test.com")
    a.put("/policy", json={"daily_limit_minutes": 60, "blocked_domains": []})
    actions = [x["action"] for x in a.get("/audit").json()]
    assert "login" in actions
    assert "policy_updated" in actions


def test_audit_only_own_entries():
    a = make_client("au2@test.com")
    b = make_client("au3@test.com")
    a.post("/devices", json={"device_id": "d-au2"})
    assert all(x["detail"] != "d-au2" for x in b.get("/audit").json())

# ---- Chính sách cho agent (chữ ký HMAC) ----
import hashlib
import hmac
import json


def agent_check_signature(body):
    """Làm giống agent của Trí: tự tính lại chữ ký rồi so với chữ ký server gửi."""
    raw = json.dumps(body["policy"], sort_keys=True, separators=(",", ":"),
                     ensure_ascii=False).encode("utf-8")
    key = os.environ["BEDUYAI_POLICY_KEY"].encode("utf-8")
    return hmac.new(key, raw, hashlib.sha256).hexdigest() == body["signature"]

# ---- Mã ghép đôi ----
def test_pairing_code_requires_login():
    assert TestClient(app).post("/pairing-codes").status_code == 401


def test_pairing_code_format():
    c = make_client("pc1@test.com")
    r = c.post("/pairing-codes")
    assert r.status_code == 200
    code = r.json()["code"]
    assert len(code) == 8
    assert set(code) <= set("ABCDEFGHJKLMNPQRSTUVWXYZ23456789")
    assert r.json()["expires_in_sec"] == 600


def test_pairing_codes_are_different():
    c = make_client("pc2@test.com")
    a = c.post("/pairing-codes").json()["code"]
    b = c.post("/pairing-codes").json()["code"]
    assert a != b

# ---- Ghép đôi bằng mã ----
def test_enroll_code_is_single_use():
    parent = make_client("en2@test.com")
    code = parent.post("/pairing-codes").json()["code"]
    agent = TestClient(app)
    assert agent.post("/enroll", json={"code": code, "device_id": "en-dev2"}).status_code == 200
    assert agent.post("/enroll", json={"code": code, "device_id": "en-dev3"}).status_code == 400


def test_enroll_wrong_code():
    r = TestClient(app).post("/enroll", json={"code": "AAAAAAAA", "device_id": "en-dev4"})
    assert r.status_code == 400


def test_enroll_expired_code():
    import main
    parent = make_client("en3@test.com")
    code = parent.post("/pairing-codes").json()["code"]
    with main.db() as conn:
        conn.execute("UPDATE pairing_codes SET expires_at = 0 WHERE code_hash = ?",
                     (main.hash_code(code),))
    r = TestClient(app).post("/enroll", json={"code": code, "device_id": "en-dev5"})
    assert r.status_code == 400

# ---- Token thiết bị ----
def enroll_new_device(email, device_id):
    parent = make_client(email)
    code = parent.post("/pairing-codes").json()["code"]
    r = TestClient(app).post("/enroll", json={"code": code, "device_id": device_id})
    assert r.status_code == 200
    return r.json()


def test_enroll_returns_tokens():
    body = enroll_new_device("tk1@test.com", "tk-dev1")
    assert body["access_token"] and body["refresh_token"]
    assert body["access_token"] != body["refresh_token"]
    assert body["access_expires_in_sec"] == 900


def test_refresh_gives_new_tokens():
    old = enroll_new_device("tk2@test.com", "tk-dev2")
    r = TestClient(app).post("/token/refresh", json={"refresh_token": old["refresh_token"]})
    assert r.status_code == 200
    new = r.json()
    assert new["access_token"] != old["access_token"]
    assert new["refresh_token"] != old["refresh_token"]


def test_refresh_token_is_single_use():
    old = enroll_new_device("tk3@test.com", "tk-dev3")
    agent = TestClient(app)
    assert agent.post("/token/refresh", json={"refresh_token": old["refresh_token"]}).status_code == 200
    assert agent.post("/token/refresh", json={"refresh_token": old["refresh_token"]}).status_code == 401


def test_refresh_with_garbage_rejected():
    r = TestClient(app).post("/token/refresh", json={"refresh_token": "khong-phai-token-that"})
    assert r.status_code == 401

# ---- /agent/policy dùng token thiết bị ----
def enroll_with_parent(email, device_id):
    parent = make_client(email)
    code = parent.post("/pairing-codes").json()["code"]
    r = TestClient(app).post("/enroll", json={"code": code, "device_id": device_id})
    assert r.status_code == 200
    return parent, r.json()


def bearer(body):
    return {"Authorization": "Bearer " + body["access_token"]}


def get_policy(device_id, headers=None):
    return TestClient(app).get("/agent/policy", params={"device_id": device_id}, headers=headers or {})


def test_enroll_pairs_device_to_parent():
    parent, tok = enroll_with_parent("en1@test.com", "en-dev1")
    assert get_policy("en-dev1", bearer(tok)).status_code == 200


def test_agent_policy_requires_token():
    assert get_policy("x").status_code == 401


def test_agent_policy_rejects_garbage_token():
    r = get_policy("x", {"Authorization": "Bearer khong-phai-token"})
    assert r.status_code == 401


def test_agent_policy_rejects_expired_access_token():
    import main
    parent, tok = enroll_with_parent("ap0@test.com", "ap-dev0")
    with main.db() as conn:
        conn.execute("UPDATE device_tokens SET expires_at = 0 WHERE token_hash = ?",
                     (main.hash_code(tok["access_token"]),))
    assert get_policy("ap-dev0", bearer(tok)).status_code == 401


def test_agent_policy_signature_is_valid():
    parent, tok = enroll_with_parent("ap1@test.com", "ap-dev1")
    parent.put("/policy", json={"daily_limit_minutes": 90, "blocked_domains": ["tiktok.com"]})
    r = get_policy("ap-dev1", bearer(tok))
    assert r.status_code == 200
    body = r.json()
    assert body["policy"]["quota_minutes"]["weekday"] == 90
    assert "tiktok.com" in body["policy"]["extra_blocked_domains"]
    assert agent_check_signature(body)


def test_agent_policy_tampering_is_detected():
    parent, tok = enroll_with_parent("ap2@test.com", "ap-dev2")
    body = get_policy("ap-dev2", bearer(tok)).json()
    body["policy"]["quota_minutes"]["weekday"] = 999  # kẻ xấu sửa giữa đường
    assert not agent_check_signature(body)


def test_agent_policy_token_cannot_read_other_device():
    a_parent, tok_a = enroll_with_parent("ap3a@test.com", "ap-dev3a")
    b_parent, tok_b = enroll_with_parent("ap3b@test.com", "ap-dev3b")
    assert get_policy("ap-dev3b", bearer(tok_a)).status_code == 403


def test_agent_policy_each_parent_gets_own_policy():
    a_parent, tok_a = enroll_with_parent("ap4a@test.com", "ap-dev4a")
    b_parent, tok_b = enroll_with_parent("ap4b@test.com", "ap-dev4b")
    a_parent.put("/policy", json={"daily_limit_minutes": 30, "blocked_domains": []})
    b_parent.put("/policy", json={"daily_limit_minutes": 200, "blocked_domains": []})
    assert get_policy("ap-dev4a", bearer(tok_a)).json()["policy"]["quota_minutes"]["weekday"] == 30
    assert get_policy("ap-dev4b", bearer(tok_b)).json()["policy"]["quota_minutes"]["weekday"] == 200


def test_agent_policy_schedule_becomes_strings():
    parent, tok = enroll_with_parent("ap5@test.com", "ap-dev5")
    schedule = [[True] * 48 for _ in range(7)]
    schedule[0][0] = False
    parent.put("/policy", json={"daily_limit_minutes": 60, "blocked_domains": [], "schedule": schedule})
    s = get_policy("ap-dev5", bearer(tok)).json()["policy"]["schedule"]
    assert len(s) == 7 and all(len(day) == 48 for day in s)
    assert s[0][0] == "0" and s[0][1] == "1"

# ---- Sự kiện theo lô từ agent ----
def make_events(device_id, n, prefix="e"):
    return [{
        "event_id": f"{prefix}-{i}", "ts": "2026-11-22T07:00:00+00:00",
        "device_id": device_id, "child_id": None, "type": "app_start",
        "subject": f"app{i}.exe", "duration_sec": 0, "policy_id": "1",
    } for i in range(n)]


def post_batch(tok, device_id, events, headers=True):
    return TestClient(app).post(
        "/agent/events", json={"device_id": device_id, "events": events},
        headers=bearer(tok) if headers else {},
    )


def stored_for(parent, device_id):
    return [e for e in parent.get("/events").json() if e["device_id"] == device_id]


def test_agent_events_requires_token():
    parent, tok = enroll_with_parent("ev0@test.com", "ev-dev0")
    assert post_batch(tok, "ev-dev0", make_events("ev-dev0", 1), headers=False).status_code == 401


def test_agent_events_batch_is_stored():
    parent, tok = enroll_with_parent("ev1@test.com", "ev-dev1")
    r = post_batch(tok, "ev-dev1", make_events("ev-dev1", 3))
    assert r.status_code == 200
    assert r.json() == {"received": 3, "stored": 3, "duplicate": 0, "dropped": 0}
    assert len(stored_for(parent, "ev-dev1")) == 3


def test_agent_events_resend_is_not_counted_twice():
    parent, tok = enroll_with_parent("ev2@test.com", "ev-dev2")
    batch = make_events("ev-dev2", 3)
    post_batch(tok, "ev-dev2", batch)
    r = post_batch(tok, "ev-dev2", batch)  # mất mạng nên gửi lại cả lô
    assert r.json() == {"received": 3, "stored": 0, "duplicate": 3, "dropped": 0}
    assert len(stored_for(parent, "ev-dev2")) == 3


def test_agent_events_identical_content_different_id_both_stored():
    parent, tok = enroll_with_parent("ev3@test.com", "ev-dev3")
    a, b = make_events("ev-dev3", 1, "x"), make_events("ev-dev3", 1, "y")  # cùng nội dung, khác event_id
    r = post_batch(tok, "ev-dev3", a + b)
    assert r.json()["stored"] == 2


def test_agent_events_cannot_write_for_other_device():
    parent, tok = enroll_with_parent("ev4@test.com", "ev-dev4")
    bad = make_events("ev-dev4", 1) + make_events("may-nguoi-khac", 1, "z")
    assert post_batch(tok, "ev-dev4", bad).status_code == 403
    assert len(stored_for(parent, "ev-dev4")) == 0  # không lưu gì cả


def test_agent_events_invalid_type_rejected():
    parent, tok = enroll_with_parent("ev5@test.com", "ev-dev5")
    bad = make_events("ev-dev5", 1)
    bad[0]["type"] = "khong_co_trong_de"
    assert post_batch(tok, "ev-dev5", bad).status_code == 422


def test_agent_events_accepts_null_child_id():
    parent, tok = enroll_with_parent("ev6@test.com", "ev-dev6")
    events = make_events("ev-dev6", 1)
    assert events[0]["child_id"] is None
    assert post_batch(tok, "ev-dev6", events).status_code == 200

# ---- Nhịp tim: biết máy nào đang trực tuyến ----
def device_row(parent, device_id):
    return next(d for d in parent.get("/devices").json() if d["device_id"] == device_id)


def test_device_is_offline_until_it_calls():
    parent, tok = enroll_with_parent("hb1@test.com", "hb-dev1")
    assert device_row(parent, "hb-dev1")["online"] is False
    get_policy("hb-dev1", bearer(tok))
    assert device_row(parent, "hb-dev1")["online"] is True


def test_policy_call_records_applied_version():
    parent, tok = enroll_with_parent("hb2@test.com", "hb-dev2")
    TestClient(app).get("/agent/policy", params={"device_id": "hb-dev2", "applied_version": 7},
                        headers=bearer(tok))
    assert device_row(parent, "hb-dev2")["applied_version"] == 7


def test_events_call_marks_device_online():
    parent, tok = enroll_with_parent("hb3@test.com", "hb-dev3")
    post_batch(tok, "hb-dev3", make_events("hb-dev3", 1))
    assert device_row(parent, "hb-dev3")["online"] is True


def test_heartbeat_requires_device_token():
    parent, tok = enroll_with_parent("hb4@test.com", "hb-dev4")
    body = {"device_id": "hb-dev4", "agent_version": "0.1"}
    assert TestClient(app).post("/heartbeat", json=body).status_code == 401
    wrong = {"device_id": "may-khac", "agent_version": "0.1"}
    assert TestClient(app).post("/heartbeat", json=wrong, headers=bearer(tok)).status_code == 403
    assert TestClient(app).post("/heartbeat", json=body, headers=bearer(tok)).status_code == 200
    assert device_row(parent, "hb-dev4")["online"] is True


def test_device_goes_offline_after_90_seconds():
    import main
    parent, tok = enroll_with_parent("hb5@test.com", "hb-dev5")
    get_policy("hb-dev5", bearer(tok))
    with main.db() as conn:
        conn.execute("UPDATE devices SET last_seen = ? WHERE device_id = ?",
                     (time.time() - 200, "hb-dev5"))
    assert device_row(parent, "hb-dev5")["online"] is False

# ---------- WebSocket: lệnh khẩn ----------
import pytest
from starlette.websockets import WebSocketDisconnect
from main import connections, db


def ws_url(device_id):
    return f"/ws/agent?device_id={device_id}"


def command_signature_ok(msg):
    """Làm như agent: tính lại HMAC trên nội dung lệnh rồi so với chữ ký nhận được."""
    key = os.environ["BEDUYAI_POLICY_KEY"].encode("utf-8")
    body = json.dumps(
        msg["command"], sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    expected = hmac.new(key, body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, msg["signature"])


def wait_until(check, seconds=3):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        time.sleep(0.02)
    return False


def wait_connected(device_id):
    assert wait_until(lambda: connections.get(device_id) is not None), "agent chưa nối xong"


def wait_disconnected(device_id):
    assert wait_until(lambda: connections.get(device_id) is None), "agent chưa ngắt xong"


def command_status(command_id):
    with db() as conn:
        row = conn.execute(
            "SELECT status FROM commands WHERE command_id = ?", (command_id,)
        ).fetchone()
    return row["status"] if row else None


def send_cmd(parent, device_id, **body):
    return parent.post(f"/devices/{device_id}/commands", json=body)


def test_ws_rejects_missing_token():
    with pytest.raises(WebSocketDisconnect):
        with TestClient(app).websocket_connect(ws_url("ws-none")):
            pass


def test_ws_rejects_garbage_token():
    with pytest.raises(WebSocketDisconnect):
        with TestClient(app).websocket_connect(
            ws_url("ws-none"), headers={"Authorization": "Bearer khong-phai-token"}
        ):
            pass


def test_ws_rejects_token_of_another_device():
    parent, tok = enroll_with_parent("ws3@test.com", "ws-dev3")
    with pytest.raises(WebSocketDisconnect):
        with TestClient(app).websocket_connect(ws_url("may-khac"), headers=bearer(tok)):
            pass


def test_ws_live_lock_now_reaches_agent():
    parent, tok = enroll_with_parent("ws4@test.com", "ws-dev4")
    with TestClient(app).websocket_connect(ws_url("ws-dev4"), headers=bearer(tok)) as ws:
        wait_connected("ws-dev4")
        r = send_cmd(parent, "ws-dev4", type="lock_now")
        assert r.status_code == 200
        assert r.json()["status"] == "sent"
        assert r.json()["online"] is True
        msg = ws.receive_json()
    assert msg["command"]["type"] == "lock_now"
    assert "minutes" not in msg["command"]
    assert msg["command"]["command_id"] == r.json()["command_id"]
    assert command_signature_ok(msg)


def test_ws_add_time_has_minutes_and_tampering_is_detected():
    parent, tok = enroll_with_parent("ws5@test.com", "ws-dev5")
    with TestClient(app).websocket_connect(ws_url("ws-dev5"), headers=bearer(tok)) as ws:
        wait_connected("ws-dev5")
        send_cmd(parent, "ws-dev5", type="add_time", minutes=15)
        msg = ws.receive_json()
    assert msg["command"]["type"] == "add_time"
    assert msg["command"]["minutes"] == 15
    assert command_signature_ok(msg)
    msg["command"]["minutes"] = 240  # kẻ xấu sửa số phút giữa đường
    assert not command_signature_ok(msg)


def test_ws_offline_command_waits_and_is_redelivered_until_applied():
    parent, tok = enroll_with_parent("ws6@test.com", "ws-dev6")
    agent = TestClient(app)

    # Máy chưa nối: lệnh nằm chờ
    r1 = send_cmd(parent, "ws-dev6", type="lock_now")
    assert r1.json()["status"] == "pending"
    assert r1.json()["online"] is False
    id1 = r1.json()["command_id"]

    # Nối vào: nhận lệnh nằm chờ, chữ ký đúng
    with agent.websocket_connect(ws_url("ws-dev6"), headers=bearer(tok)) as ws:
        msg = ws.receive_json()
        assert msg["command"]["command_id"] == id1
        assert command_signature_ok(msg)
    wait_disconnected("ws-dev6")
    assert wait_until(lambda: command_status(id1) == "sent")

    # Chưa báo 'applied' thì nối lại vẫn được gửi lại (agent tự bỏ qua lệnh trùng)
    with agent.websocket_connect(ws_url("ws-dev6"), headers=bearer(tok)) as ws:
        assert ws.receive_json()["command"]["command_id"] == id1
        ws.send_json({"command_id": id1, "status": "applied", "detail": "da khoa"})
        assert wait_until(lambda: command_status(id1) == "applied")
    wait_disconnected("ws-dev6")

    # Đã xong thì không gửi lại: lệnh đầu tiên nhận được là lệnh mới
    r2 = send_cmd(parent, "ws-dev6", type="add_time", minutes=10)
    id2 = r2.json()["command_id"]
    with agent.websocket_connect(ws_url("ws-dev6"), headers=bearer(tok)) as ws:
        assert ws.receive_json()["command"]["command_id"] == id2


def test_ws_applied_is_recorded_and_cannot_be_rolled_back():
    parent, tok = enroll_with_parent("ws7@test.com", "ws-dev7")
    with TestClient(app).websocket_connect(ws_url("ws-dev7"), headers=bearer(tok)) as ws:
        wait_connected("ws-dev7")
        cid = send_cmd(parent, "ws-dev7", type="lock_now").json()["command_id"]
        ws.receive_json()
        ws.send_json({"command_id": cid, "status": "processing"})
        ws.send_json({"command_id": cid, "status": "applied", "detail": "ok"})
        assert wait_until(lambda: command_status(cid) == "applied")
        ws.send_json({"command_id": cid, "status": "processing"})  # tin đến trễ
        time.sleep(0.3)
        assert command_status(cid) == "applied"
    with db() as conn:
        n = conn.execute(
            "SELECT COUNT(*) AS n FROM audit_log "
            "WHERE action = 'command_applied' AND detail LIKE ?",
            (cid + "%",),
        ).fetchone()["n"]
    assert n == 1


def test_command_only_for_own_device():
    enroll_with_parent("ws8a@test.com", "ws-dev8")
    parent_b = make_client("ws8b@test.com")
    assert send_cmd(parent_b, "ws-dev8", type="lock_now").status_code == 404
    assert send_cmd(parent_b, "khong-ton-tai", type="lock_now").status_code == 404
    # chưa đăng nhập
    assert send_cmd(TestClient(app), "ws-dev8", type="lock_now").status_code == 401


def test_command_validation():
    parent, tok = enroll_with_parent("ws9@test.com", "ws-dev9")
    assert send_cmd(parent, "ws-dev9", type="add_time").status_code == 422
    assert send_cmd(parent, "ws-dev9", type="add_time", minutes=0).status_code == 422
    assert send_cmd(parent, "ws-dev9", type="add_time", minutes=241).status_code == 422
    assert send_cmd(parent, "ws-dev9", type="format_disk").status_code == 422

# ---------- Bảo mật đăng nhập và nhật ký ----------
import main


@pytest.fixture
def clean_ip():
    """Dọn bộ đếm lần sai theo IP trước và sau test, để test khác không bị chặn lây."""
    with db() as conn:
        conn.execute("DELETE FROM login_attempts")
    yield
    with db() as conn:
        conn.execute("DELETE FROM login_attempts")


def login_as(email, password):
    return TestClient(app).post("/login", json={"email": email, "password": password})


def test_register_rejects_short_password():
    r = TestClient(app).post("/register", json={"email": "ngan@test.com", "password": "123456789"})
    assert r.status_code == 422
    r = TestClient(app).post("/register", json={"email": "du10@test.com", "password": "1234567890"})
    assert r.status_code == 200


def test_account_locked_after_5_failures(clean_ip):
    TestClient(app).post("/register", json={"email": "lock@test.com", "password": "matkhau123"})
    for _ in range(5):
        assert login_as("lock@test.com", "sai-mat-khau").status_code == 401
    # Đã khóa: nhập đúng cũng bị từ chối
    r = login_as("lock@test.com", "matkhau123")
    assert r.status_code == 429
    # Viết hoa email cũng không lách được
    assert login_as("LOCK@test.com", "matkhau123").status_code == 429


def test_lock_expires_after_15_minutes(clean_ip):
    TestClient(app).post("/register", json={"email": "lock2@test.com", "password": "matkhau123"})
    for _ in range(5):
        login_as("lock2@test.com", "sai-mat-khau")
    assert login_as("lock2@test.com", "matkhau123").status_code == 429
    with db() as conn:  # giả như đã qua 15 phút
        conn.execute(
            "UPDATE login_failures SET locked_until = ? WHERE email = ?",
            (time.time() - 1, "lock2@test.com"),
        )
    assert login_as("lock2@test.com", "matkhau123").status_code == 200


def test_successful_login_resets_failure_count(clean_ip):
    TestClient(app).post("/register", json={"email": "reset@test.com", "password": "matkhau123"})
    for _ in range(4):
        login_as("reset@test.com", "sai-mat-khau")
    assert login_as("reset@test.com", "matkhau123").status_code == 200
    for _ in range(4):
        assert login_as("reset@test.com", "sai-mat-khau").status_code == 401
    assert login_as("reset@test.com", "matkhau123").status_code == 200


def test_ip_rate_limit(clean_ip, monkeypatch):
    monkeypatch.setattr(main, "IP_FAIL_LIMIT", 3)
    TestClient(app).post("/register", json={"email": "ip@test.com", "password": "matkhau123"})
    # Đoán 3 email khác nhau: không email nào bị khóa, nhưng IP thì bị chặn
    for i in range(3):
        assert login_as(f"khong-co-{i}@test.com", "doan-bua-1").status_code == 401
    assert login_as("ip@test.com", "matkhau123").status_code == 429


def test_audit_has_ip_and_old_new_values(clean_ip):
    parent = make_client("auditip@test.com")
    login_as("auditip@test.com", "sai-mat-khau")
    r = parent.put("/policy", json={"daily_limit_minutes": 45, "blocked_domains": ["vidu.test"]})
    assert r.status_code == 200
    rows = parent.get("/audit").json()

    changed = [x for x in rows if x["action"] == "policy_updated"][0]
    assert changed["ip"] == "testclient"
    old = json.loads(changed["old_value"])
    new = json.loads(changed["new_value"])
    assert old["daily_limit_minutes"] != 45
    assert new["daily_limit_minutes"] == 45
    assert new["blocked_domains"] == ["vidu.test"]

    actions = [x["action"] for x in rows]
    assert "login_failed" in actions
    assert "login" in actions


def test_every_audit_entry_has_ip(clean_ip):
    """Đề F4: nhật ký ghi mọi thay đổi kèm địa chỉ IP, kể cả ghép máy và lệnh khẩn."""
    parent = make_client("ipdu@test.com")
    parent.post("/devices", json={"device_id": "ip-may-1"})
    code = parent.post("/pairing-codes").json()["code"]
    tok = TestClient(app).post("/enroll", json={"code": code, "device_id": "ip-may-2"}).json()
    kid = parent.post("/child-accounts", json={"email": "ip-be@test.com", "password": "matkhau123"}).json()["id"]
    assert parent.put("/devices/ip-may-2/child", json={"child_id": kid}).status_code == 200
    with TestClient(app).websocket_connect(ws_url("ip-may-2"), headers=bearer(tok)) as ws:
        wait_connected("ip-may-2")
        parent.post("/devices/ip-may-2/commands", json={"type": "lock_now"})
        ws.send_json({"command_id": ws.receive_json()["command"]["command_id"], "status": "applied"})
        for _ in range(50):
            rows = parent.get("/audit").json()
            if any(x["action"] == "command_applied" for x in rows):
                break
            time.sleep(0.05)
    assert parent.delete("/devices/ip-may-1").status_code == 200
    rows = parent.get("/audit").json()
    actions = {x["action"] for x in rows}
    assert {"device_added", "pairing_code_created", "device_paired", "device_child_set",
            "command_created", "command_applied", "device_removed"} <= actions
    assert [x["action"] for x in rows if not x["ip"]] == []

    moved = [x for x in rows if x["action"] == "device_child_set"][0]
    assert json.loads(moved["old_value"]) == {"child": "dùng chung"}
    assert json.loads(moved["new_value"]) == {"child": "ip-be@test.com"}


# ---------- Hạn lưu 90 ngày và xóa dữ liệu của con ----------

def iso(ts):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


def insert_event(device_id, ts, key):
    with db() as conn:
        conn.execute(
            "INSERT INTO events (event_hash, ts, device_id, child_id, type, subject, duration_sec, policy_id) "
            "VALUES (?, ?, ?, NULL, 'app_start', 'notepad.exe', 0, '1')",
            (key, ts, device_id),
        )


def count_events(device_id):
    with db() as conn:
        return conn.execute(
            "SELECT COUNT(*) AS n FROM events WHERE device_id = ?", (device_id,)
        ).fetchone()["n"]


def test_purge_removes_only_data_older_than_90_days():
    parent, tok = enroll_with_parent("ret1@test.com", "ret-dev1")
    now = time.time()
    insert_event("ret-dev1", iso(now - 91 * 86400), "ret-old")
    insert_event("ret-dev1", iso(now - 89 * 86400), "ret-new")
    with db() as conn:
        counts = main.purge_old_data(conn, now=now)
    assert counts["events"] >= 1
    with db() as conn:
        left = {r["event_hash"] for r in conn.execute(
            "SELECT event_hash FROM events WHERE device_id = ?", ("ret-dev1",))}
    assert left == {"ret-new"}
    assert get_policy("ret-dev1", bearer(tok)).status_code == 200  # máy vẫn dùng bình thường


def test_delete_child_data_wipes_server_and_tells_agent():
    parent, tok = enroll_with_parent("wipe1@test.com", "wipe-dev1")
    insert_event("wipe-dev1", iso(time.time()), "wipe-e1")
    with TestClient(app).websocket_connect(ws_url("wipe-dev1"), headers=bearer(tok)) as ws:
        wait_connected("wipe-dev1")
        r = parent.delete("/events")
        assert r.status_code == 200
        assert r.json()["deleted"] == 1
        assert r.json()["agents_notified"] == ["wipe-dev1"]
        msg = ws.receive_json()
    assert msg["command"]["type"] == "wipe_data"
    assert command_signature_ok(msg)
    assert count_events("wipe-dev1") == 0


def test_delete_child_data_offline_agent_gets_wipe_later():
    parent, tok = enroll_with_parent("wipe2@test.com", "wipe-dev2")
    r = parent.delete("/events")
    assert r.json()["agents_pending"] == ["wipe-dev2"]
    with TestClient(app).websocket_connect(ws_url("wipe-dev2"), headers=bearer(tok)) as ws:
        assert ws.receive_json()["command"]["type"] == "wipe_data"


def test_delete_child_data_only_touches_own_devices():
    enroll_with_parent("wipe3a@test.com", "wipe-dev3a")
    parent_b, _ = enroll_with_parent("wipe3b@test.com", "wipe-dev3b")
    insert_event("wipe-dev3a", iso(time.time()), "w3a")
    insert_event("wipe-dev3b", iso(time.time()), "w3b")
    parent_b.delete("/events")
    assert count_events("wipe-dev3a") == 1
    assert count_events("wipe-dev3b") == 0


def test_remove_device_closes_websocket_and_kills_tokens():
    parent, tok = enroll_with_parent("rm1@test.com", "rm-dev1")
    with TestClient(app).websocket_connect(ws_url("rm-dev1"), headers=bearer(tok)) as ws:
        wait_connected("rm-dev1")
        assert parent.delete("/devices/rm-dev1").status_code == 200
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()
    assert get_policy("rm-dev1", bearer(tok)).status_code == 401
    with db() as conn:
        n = conn.execute(
            "SELECT COUNT(*) AS n FROM device_tokens WHERE device_id = ?", ("rm-dev1",)
        ).fetchone()["n"]
    assert n == 0

# ---------- Báo cáo ----------
import secrets


def ev(device_id, type, subject, dur=0, ago_sec=0):
    with db() as conn:
        conn.execute(
            "INSERT INTO events (event_hash, ts, device_id, child_id, type, subject, duration_sec, policy_id) "
            "VALUES (?, ?, ?, NULL, ?, ?, ?, '1')",
            (secrets.token_hex(8), iso(time.time() - ago_sec), device_id, type, subject, dur),
        )


def test_report_summary_numbers():
    parent, _ = enroll_with_parent("rp1@test.com", "rp-dev1")
    ev("rp-dev1", "app_stop", "game.exe", 600)
    ev("rp-dev1", "app_stop", "game.exe", 300)
    ev("rp-dev1", "app_stop", "notepad.exe", 120)
    ev("rp-dev1", "app_stop", "game.exe", 9999, ago_sec=10 * 86400)  # ngoài 7 ngày
    for _ in range(3):
        ev("rp-dev1", "domain_query", "example.com")
    ev("rp-dev1", "domain_query", "vidu.vn")
    ev("rp-dev1", "blocked_domain", "trochoi.test")
    ev("rp-dev1", "blocked_domain", "trochoi.test")
    ev("rp-dev1", "blocked_app", "game2.exe")
    ev("rp-dev1", "unlock_request", "xin them 15 phut")

    r = parent.get("/reports/summary", params={"days": 7})
    assert r.status_code == 200
    body = r.json()
    assert len(body["days"]) == 7
    assert body["days"][-1]["minutes"] == 17.0          # (600 + 300 + 120) / 60
    assert sum(d["minutes"] for d in body["days"]) == 17.0
    assert sum(w["minutes"] for w in body["weeks"]) == 17.0
    assert body["top_apps"][0] == {"subject": "game.exe", "minutes": 15.0}
    assert body["top_apps"][1]["subject"] == "notepad.exe"
    assert body["top_domains"][0] == {"subject": "example.com", "count": 3, "group": "Chưa phân loại"}
    assert body["blocked"] == {"apps": 1, "domains": 2, "total": 3}
    assert [x["subject"] for x in body["requests"]] == ["xin them 15 phut"]


def test_report_only_own_devices():
    enroll_with_parent("rp2a@test.com", "rp-dev2a")
    parent_b, _ = enroll_with_parent("rp2b@test.com", "rp-dev2b")
    ev("rp-dev2a", "app_stop", "bimat.exe", 600)
    body = parent_b.get("/reports/summary").json()
    assert all(a["subject"] != "bimat.exe" for a in body["top_apps"])
    assert parent_b.get("/reports/summary", params={"device_id": "rp-dev2a"}).status_code == 404
    assert TestClient(app).get("/reports/summary").status_code == 401


def test_report_days_must_be_1_to_90():
    parent, _ = enroll_with_parent("rp3@test.com", "rp-dev3")
    assert parent.get("/reports/summary", params={"days": 0}).status_code == 422
    assert parent.get("/reports/summary", params={"days": 91}).status_code == 422
    assert parent.get("/reports/summary", params={"days": 90}).status_code == 200


def test_report_csv_export():
    parent, _ = enroll_with_parent("rp4@test.com", "rp-dev4")
    ev("rp-dev4", "app_stop", "game.exe", 600)
    ev("rp-dev4", "app_stop", "=HYPERLINK(\"http://x\")", 60)  # tên ứng dụng cố tình chứa công thức
    r = parent.get("/reports/export.csv", params={"days": 7})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    text = r.text
    assert "ts,device_id,child_id,type,subject,duration_sec,policy_id" in text
    assert "game.exe" in text
    assert "'=HYPERLINK" in text      # đã vô hiệu hóa công thức

# ---------- CSRF và cờ cookie ----------

def login_cookies(email, password="matkhau123"):
    c = TestClient(app)
    c.post("/register", json={"email": email, "password": password})
    r = c.post("/login", json={"email": email, "password": password})
    lines = r.headers.get_list("set-cookie")
    return {line.split("=", 1)[0]: line.lower() for line in lines}


def test_write_needs_csrf_header():
    parent = make_client("csrf1@test.com")
    token = parent.headers.pop("X-CSRF-Token")
    assert parent.post("/pairing-codes").status_code == 403
    assert parent.post("/pairing-codes", headers={"X-CSRF-Token": "sai"}).status_code == 403
    assert parent.post("/pairing-codes", headers={"X-CSRF-Token": token}).status_code == 200
    assert parent.get("/devices").status_code == 200  # chỉ đọc thì không cần mã


def test_session_cookie_hidden_from_js_csrf_cookie_readable():
    cookies = login_cookies("csrf2@test.com")
    assert "httponly" in cookies["session"]
    assert "samesite=lax" in cookies["session"]
    assert "httponly" not in cookies["csrf_token"]
    assert "secure" not in cookies["session"]  # chưa bật https


def test_cookies_secure_when_https_enabled(monkeypatch):
    monkeypatch.setenv("BEDUYAI_COOKIE_SECURE", "1")
    cookies = login_cookies("csrf3@test.com")
    assert "secure" in cookies["session"]
    assert "secure" in cookies["csrf_token"]

# ---------- Sự kiện cũ không "sống lại" sau khi xóa ----------

def agent_batch(tok, device_id, items):
    events = [
        {"event_id": eid, "ts": ts, "device_id": device_id, "type": "app_start",
         "subject": "notepad.exe", "duration_sec": 0, "policy_id": "1"}
        for eid, ts in items
    ]
    return TestClient(app).post(
        "/agent/events", json={"device_id": device_id, "events": events}, headers=bearer(tok)
    )


def test_old_events_dropped_until_agent_confirms_wipe():
    parent, tok = enroll_with_parent("wd1@test.com", "wd-dev1")
    before = iso(time.time() - 60)  # sự kiện nằm trong hàng đợi từ trước khi xóa
    assert parent.delete("/events").json()["agents_pending"] == ["wd-dev1"]
    after = iso(time.time() + 60)   # sự kiện mới, sau khi xóa

    r = agent_batch(tok, "wd-dev1", [("cu-1", before), ("moi-1", after)])
    assert r.json() == {"received": 2, "stored": 1, "duplicate": 0, "dropped": 1}
    assert count_events("wd-dev1") == 1

    # Agent nhận lệnh xóa và báo đã xóa xong bộ đệm
    with TestClient(app).websocket_connect(ws_url("wd-dev1"), headers=bearer(tok)) as ws:
        cid = ws.receive_json()["command"]["command_id"]
        ws.send_json({"command_id": cid, "status": "applied"})
        assert wait_until(lambda: command_status(cid) == "applied")

    # Từ giờ không lọc nữa: lùi đồng hồ không giấu được sự kiện
    r = agent_batch(tok, "wd-dev1", [("cu-2", before)])
    assert r.json()["stored"] == 1
    assert r.json()["dropped"] == 0

# ---------- Tài khoản của trẻ (child-view) ----------

def child_client(parent, email, password="matkhau-cua-be"):
    r = parent.post("/child-accounts", json={"email": email, "password": password})
    assert r.status_code == 200
    c = TestClient(app)
    assert c.post("/login", json={"email": email, "password": password}).status_code == 200
    c.headers["X-CSRF-Token"] = c.cookies.get("csrf_token", "")
    return c


def test_child_account_cannot_change_anything():
    parent, _ = enroll_with_parent("cv1@test.com", "cv-dev1")
    child = child_client(parent, "be1@test.com")
    assert child.get("/me").json() == {"email": "be1@test.com", "role": "child"}
    assert child.put("/policy", json={"daily_limit_minutes": 999, "blocked_domains": []}).status_code == 403
    assert child.post("/pairing-codes").status_code == 403
    assert child.delete("/events").status_code == 403
    assert child.post("/devices/cv-dev1/commands", json={"type": "add_time", "minutes": 60}).status_code == 403
    assert child.get("/devices").status_code == 403
    assert child.get("/reports/summary").status_code == 403
    assert parent.get("/devices").status_code == 200  # bố mẹ vẫn dùng bình thường


def test_child_password_needs_10_chars():
    parent = make_client("cv2@test.com")
    r = parent.post("/child-accounts", json={"email": "be2@test.com", "password": "123"})
    assert r.status_code == 422


def test_child_today_shows_own_family_only():
    from datetime import datetime, timedelta, timezone
    parent, _ = enroll_with_parent("cv3@test.com", "cv-dev3")
    enroll_with_parent("cv3x@test.com", "cv-dev3x")
    parent.put("/policy", json={"daily_limit_minutes": 90, "blocked_domains": [],
                                "weekend_limit_minutes": 150})
    ev("cv-dev3", "app_stop", "game.exe", 600)
    ev("cv-dev3", "app_stop", "notepad.exe", 120)
    ev("cv-dev3", "blocked_domain", "trochoi.test")
    ev("cv-dev3", "blocked_domain", "trochoi.test")
    ev("cv-dev3", "unlock_request", "xin them 15 phut")
    ev("cv-dev3x", "app_stop", "bimat.exe", 900)  # máy của nhà khác
    child = child_client(parent, "be3@test.com")
    body = child.get("/child/today").json()
    weekend = datetime.now(timezone(timedelta(hours=7))).weekday() >= 5
    assert body["limit_minutes"] == (150 if weekend else 90)
    assert body["apps"][0]["name"] == "game.exe" and body["apps"][0]["minutes"] == 10.0
    assert all(a["subject"] != "bimat.exe" for a in body["apps"])
    assert body["blocked_count"] == 2
    assert len(body["requests"]) == 1
    

def test_child_sees_parent_changes_but_not_parent_logins():
    parent = make_client("cv4@test.com")
    parent.put("/policy", json={"daily_limit_minutes": 45, "blocked_domains": []})
    child = child_client(parent, "be4@test.com")
    actions = [x["action"] for x in child.get("/child/audit").json()]
    assert "policy_updated" in actions
    assert "child_account_created" in actions
    assert "login" not in actions


def test_child_endpoints_reject_parent_and_anonymous():
    parent = make_client("cv5@test.com")
    assert parent.get("/child/today").status_code == 403
    assert TestClient(app).get("/child/audit").status_code == 401


def test_parent_manages_only_own_child_accounts(clean_ip):
    parent_a = make_client("cv6a@test.com")
    parent_b = make_client("cv6b@test.com")
    child_id = parent_a.post("/child-accounts", json={"email": "be6@test.com",
                                                      "password": "matkhau-cua-be"}).json()["id"]
    assert parent_b.delete(f"/child-accounts/{child_id}").status_code == 404
    assert [c["email"] for c in parent_a.get("/child-accounts").json()] == ["be6@test.com"]
    assert parent_b.get("/child-accounts").json() == []
    assert parent_a.delete(f"/child-accounts/{child_id}").status_code == 200
    assert login_as("be6@test.com", "matkhau-cua-be").status_code == 401

# ---------- Dữ liệu mẫu (seed) ----------

def test_seed_demo_creates_usable_demo_data():
    import importlib
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent.parent / "server"))
    seed_demo = importlib.import_module("seed_demo")

    first = seed_demo.seed()
    assert first["child_created"] is True
    assert first["events_stored"] > 50
    again = seed_demo.seed()  # chạy lại không nhân đôi dữ liệu
    assert again == {"child_created": False, "events_stored": 0}

    parent = make_client(seed_demo.PARENT["email"], seed_demo.PARENT["password"])
    body = parent.get("/reports/summary", params={"days": 7}).json()
    assert body["top_apps"] and body["top_domains"]
    assert body["blocked"]["total"] > 0
    assert body["requests"]

    child = TestClient(app)
    assert child.post("/login", json=seed_demo.CHILD).status_code == 200
    assert child.get("/child/today").status_code == 200

# ---------- used_sec: số phút đã dùng lấy từ bộ đếm của agent ----------

def heartbeat_usage(tok, device_id, used_sec, day):
    return TestClient(app).get("/agent/policy", headers=bearer(tok), params={
        "device_id": device_id, "used_sec": used_sec, "usage_day": day})


def vn_today():
    return main.report_days(1)[0]


def test_used_sec_drives_report_and_child_screen():
    parent, tok = enroll_with_parent("us1@test.com", "us-dev1")
    ev("us-dev1", "app_stop", "game.exe", 6000)  # cộng app_stop sẽ ra số sai (nhiều app mở cùng lúc)
    assert heartbeat_usage(tok, "us-dev1", 1800, vn_today()).status_code == 200
    body = parent.get("/reports/summary").json()
    assert body["usage_source"] == "used_sec"
    assert body["days"][-1]["minutes"] == 30.0
    child = child_client(parent, "us1-be@test.com")
    assert child.get("/child/today").json()["used_minutes"] == 30.0


def test_used_sec_never_goes_down_and_bad_values_rejected():
    parent, tok = enroll_with_parent("us2@test.com", "us-dev2")
    heartbeat_usage(tok, "us-dev2", 1200, vn_today())
    heartbeat_usage(tok, "us-dev2", 60, vn_today())  # số nhỏ hơn: bỏ qua
    assert parent.get("/reports/summary").json()["days"][-1]["minutes"] == 20.0
    assert heartbeat_usage(tok, "us-dev2", -5, vn_today()).status_code == 422
    assert heartbeat_usage(tok, "us-dev2", 90000, vn_today()).status_code == 422
    assert heartbeat_usage(tok, "us-dev2", 10, "hom nay").status_code == 422


def test_old_agent_without_used_sec_still_works():
    parent, tok = enroll_with_parent("us3@test.com", "us-dev3")
    assert get_policy("us-dev3", bearer(tok)).status_code == 200
    ev("us-dev3", "app_stop", "game.exe", 600)
    body = parent.get("/reports/summary").json()
    assert body["usage_source"] == "app_stop"
    assert body["days"][-1]["minutes"] == 10.0


# ---------- 1 phụ huynh : n trẻ : m thiết bị ----------

def test_two_children_each_see_only_their_own_device():
    parent, tok_an = enroll_with_parent("ch1@test.com", "may-an")
    code = parent.post("/pairing-codes").json()["code"]
    tok_minh = TestClient(app).post("/enroll", json={"code": code, "device_id": "may-minh"}).json()
    an = child_client(parent, "an-ch1@test.com")
    minh = child_client(parent, "minh-ch1@test.com")
    ids = {c["email"]: c["id"] for c in parent.get("/child-accounts").json()}
    assert parent.put("/devices/may-an/child", json={"child_id": ids["an-ch1@test.com"]}).status_code == 200
    assert parent.put("/devices/may-minh/child", json={"child_id": ids["minh-ch1@test.com"]}).status_code == 200

    heartbeat_usage(tok_an, "may-an", 600, vn_today())
    heartbeat_usage(tok_minh, "may-minh", 1200, vn_today())
    ev("may-minh", "app_stop", "bimat-cua-minh.exe", 300)
    today_an = an.get("/child/today").json()
    assert today_an["used_minutes"] == 10.0
    assert today_an["apps"] == []
    assert minh.get("/child/today").json()["used_minutes"] == 20.0

    # Server tự ghi child_id vào sự kiện theo máy, không tin giá trị agent gửi
    agent_batch(tok_an, "may-an", [("e1", iso(time.time()))])
    row = [e for e in parent.get("/events").json() if e["device_id"] == "may-an"][0]
    assert row["child_id"] == str(ids["an-ch1@test.com"])


def test_cannot_assign_device_or_child_of_another_family():
    parent_a, _ = enroll_with_parent("ch2a@test.com", "may-2a")
    parent_b = make_client("ch2b@test.com")
    child_client(parent_b, "be-2b@test.com")
    child_b = parent_b.get("/child-accounts").json()[0]["id"]
    assert parent_a.put("/devices/may-2a/child", json={"child_id": child_b}).status_code == 404
    assert parent_b.put("/devices/may-2a/child", json={"child_id": child_b}).status_code == 404


def test_deleting_child_account_unlinks_device():
    parent, _ = enroll_with_parent("ch3@test.com", "may-3")
    child_client(parent, "be-3@test.com")
    cid = parent.get("/child-accounts").json()[0]["id"]
    parent.put("/devices/may-3/child", json={"child_id": cid})
    assert parent.get("/devices").json()[0]["child_email"] == "be-3@test.com"
    parent.delete(f"/child-accounts/{cid}")
    assert parent.get("/devices").json()[0]["child_id"] is None


# ---------- Chính sách: ứng dụng, nhóm nội dung, SafeSearch ----------

def test_blocked_apps_and_categories_reach_agent_signed():
    parent, tok = enroll_with_parent("pa1@test.com", "pa-dev1")
    sha = "ab" * 32
    r = parent.put("/policy", json={
        "daily_limit_minutes": 90, "blocked_domains": [],
        "blocked_apps": [{"name": "game.exe", "sha256": sha, "label": "Game"}],
        "blocked_categories": ["adult", "gambling"], "safesearch": False})
    assert r.status_code == 200
    body = get_policy("pa-dev1", bearer(tok)).json()
    assert agent_check_signature(body)
    assert body["policy"]["blocked_apps"] == [{"name": "game.exe", "sha256": sha, "label": "Game"}]
    assert body["policy"]["blocked_categories"] == ["adult", "gambling"]
    assert body["policy"]["safesearch"] is False


def test_saving_quota_keeps_apps_and_categories():
    parent = make_client("pa2@test.com")
    parent.put("/policy", json={"daily_limit_minutes": 90, "blocked_domains": [],
                                "blocked_apps": [{"name": "game.exe"}], "blocked_categories": ["adult"]})
    p = parent.put("/policy", json={"daily_limit_minutes": 60, "blocked_domains": []}).json()
    assert [a["name"] for a in p["blocked_apps"]] == ["game.exe"]
    assert p["blocked_categories"] == ["adult"]


def test_policy_defaults_block_all_six_groups():
    p = make_client("pa3@test.com").get("/policy").json()
    assert len(p["blocked_categories"]) == 6
    assert p["safesearch"] is True


def test_bad_policy_values_rejected():
    parent = make_client("pa4@test.com")
    base = {"daily_limit_minutes": 90, "blocked_domains": []}
    assert parent.put("/policy", json={**base, "blocked_apps": [{"name": "a.exe", "sha256": "xyz"}]}).status_code == 422
    assert parent.put("/policy", json={**base, "blocked_categories": ["la"]}).status_code == 422
    assert parent.put("/policy", json={**base, "schedule": [[True] * 48] * 6}).status_code == 422
    assert parent.put("/policy", json={**base, "schedule": [[True] * 47] * 7}).status_code == 422


# ---------- Mã hóa AES-GCM ----------

def test_audit_secrets_encrypted_in_database_but_readable_by_owner(monkeypatch):
    monkeypatch.setenv("BEDUYAI_DATA_KEY", "11" * 32)
    parent = make_client("aes1@test.com")
    parent.put("/policy", json={"daily_limit_minutes": 45, "blocked_domains": ["bimat.test"]})
    with db() as conn:
        raw = conn.execute("SELECT ip, new_value FROM audit_log WHERE action = 'policy_updated' "
                           "ORDER BY id DESC LIMIT 1").fetchone()
    assert raw["ip"].startswith("enc1:") and "testclient" not in raw["ip"]
    assert "bimat.test" not in raw["new_value"]  # mở thẳng file CSDL cũng không đọc được
    row = [x for x in parent.get("/audit").json() if x["action"] == "policy_updated"][0]
    assert row["ip"] == "testclient"
    assert json.loads(row["new_value"])["blocked_domains"] == ["bimat.test"]


def test_encrypted_value_tampered_or_moved_is_detected(monkeypatch):
    monkeypatch.setenv("BEDUYAI_DATA_KEY", "22" * 32)
    secret = main.encrypt_field("192.0.2.1", "ip")
    assert main.encrypt_field("192.0.2.1", "ip") != secret  # nonce khác nhau mỗi lần
    assert main.decrypt_field(secret, "ip") == "192.0.2.1"
    assert "sai khóa" in main.decrypt_field(secret, "new_value")  # chép sang cột khác
    monkeypatch.setenv("BEDUYAI_DATA_KEY", "33" * 32)
    assert "sai khóa" in main.decrypt_field(secret, "ip")
    assert main.decrypt_field("chu thuong cu", "ip") == "chu thuong cu"


# ---------- Đoán mã ghép đôi, admin, phân trang, tạo khóa ----------

def test_guessing_pairing_codes_is_rate_limited(clean_ip, monkeypatch):
    monkeypatch.setattr(main, "IP_FAIL_LIMIT", 3)
    parent = make_client("rl1@test.com")
    code = parent.post("/pairing-codes").json()["code"]
    for _ in range(3):
        assert TestClient(app).post("/enroll", json={"code": "SAISAISA", "device_id": "rl"}).status_code == 400
    assert TestClient(app).post("/enroll", json={"code": code, "device_id": "rl"}).status_code == 429
    assert login_as("rl1@test.com", "matkhau123").status_code == 200  # đoán mã không khóa việc đăng nhập


def test_admin_sees_only_totals():
    from tao_admin import create_admin
    create_admin("admin1@test.com", "mat-khau-admin")
    admin = TestClient(app)
    assert admin.post("/login", json={"email": "admin1@test.com", "password": "mat-khau-admin"}).status_code == 200
    assert admin.get("/me").json()["role"] == "admin"
    body = admin.get("/admin/overview").json()
    assert body["parents"] > 0 and body["devices"] > 0
    assert all(isinstance(v, int) for v in body.values())  # chỉ có số, không có tên hay nội dung
    for path in ("/events", "/devices", "/audit", "/reports/summary", "/child/today"):
        assert admin.get(path).status_code == 403
    assert make_client("notadmin@test.com").get("/admin/overview").status_code == 403


def test_events_pagination():
    parent, _ = enroll_with_parent("pg1@test.com", "pg-dev1")
    for i in range(5):
        ev("pg-dev1", "domain_query", f"trang{i}.test")
    page1 = parent.get("/events", params={"limit": 2}).json()
    page2 = parent.get("/events", params={"limit": 2, "offset": 2}).json()
    assert [e["subject"] for e in page1 + page2] == ["trang4.test", "trang3.test", "trang2.test", "trang1.test"]
    assert parent.get("/events", params={"limit": 201}).status_code == 422


def test_key_script_adds_missing_keys_without_touching_old_ones(tmp_path):
    from tao_khoa import main as make_keys
    env = tmp_path / ".env"
    env.write_text("BEDUYAI_POLICY_KEY=khoa-cu", encoding="utf-8")  # không có ký tự xuống dòng ở cuối
    assert make_keys(env) == ["BEDUYAI_DATA_KEY"]
    lines = env.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "BEDUYAI_POLICY_KEY=khoa-cu"
    assert len(lines[1].split("=")[1]) == 64
    assert make_keys(env) == []


# ---------- Ngân sách giờ theo nhóm ứng dụng, 6 nhóm phân loại, gỡ cài đặt ----------

BUDGETS = [{"group": "study", "minutes": None, "apps": [{"name": "winword.exe"}]},
           {"group": "game", "minutes": 45, "apps": [{"name": "game.exe", "sha256": "ab" * 32, "label": "Game"}]}]


def test_app_budgets_reach_agent_signed_and_survive_other_saves():
    parent, tok = enroll_with_parent("bg1@test.com", "bg-dev1")
    base = {"daily_limit_minutes": 90, "blocked_domains": []}
    assert parent.put("/policy", json={**base, "app_budgets": BUDGETS}).status_code == 200
    parent.put("/policy", json={**base, "daily_limit_minutes": 60})  # lưu mục khác không làm mất ngân sách
    body = get_policy("bg-dev1", bearer(tok)).json()
    assert agent_check_signature(body)
    assert [(b["group"], b["minutes"], b["apps"][0]["name"]) for b in body["policy"]["app_budgets"]] == [
        ("study", None, "winword.exe"), ("game", 45, "game.exe")]


def test_app_budgets_reject_duplicates_and_unknown_group():
    parent = make_client("bg2@test.com")
    app_ = [{"name": "game.exe"}]
    for bad in ([{"group": "game", "minutes": 1, "apps": app_}, {"group": "game", "minutes": 2, "apps": []}],
                [{"group": "game", "minutes": 1, "apps": app_}, {"group": "fun", "minutes": 2, "apps": app_}],
                [{"group": "khac", "minutes": 1, "apps": app_}], [{"group": "game", "minutes": -1, "apps": app_}]):
        r = parent.put("/policy", json={"daily_limit_minutes": 90, "blocked_domains": [], "app_budgets": bad})
        assert r.status_code == 422


def test_domains_are_sorted_into_the_six_groups():
    from phan_loai import TABLE, group_label
    import json
    groups = json.loads(TABLE.read_text("utf-8"))["groups"]
    assert [g["label"] for g in groups] == ["Giáo dục", "Giải trí", "Mạng xã hội", "Trò chơi",
                                            "Không phù hợp lứa tuổi", "Chưa phân loại"]
    assert {d: group_label(d) for d in ("hcmus.edu.vn", "m.youtube.com", "facebook.com", "roblox.com",
                                        "nguoi-lon01.example", "trang-la.test")} == {
        "hcmus.edu.vn": "Giáo dục", "m.youtube.com": "Giải trí", "facebook.com": "Mạng xã hội",
        "roblox.com": "Trò chơi", "nguoi-lon01.example": "Không phù hợp lứa tuổi", "trang-la.test": "Chưa phân loại"}


def test_uninstall_needs_parent_password_and_is_logged():
    parent, tok = enroll_with_parent("un1@test.com", "un-dev1")
    assert client.post("/agent/uninstall", json={"password": "matkhau123"}).status_code == 401  # không có token
    assert client.post("/agent/uninstall", json={"password": "sai"}, headers=bearer(tok)).status_code == 403
    assert get_policy("un-dev1", bearer(tok)).status_code == 200  # sai mật khẩu: máy vẫn hoạt động
    assert client.post("/agent/uninstall", json={"password": "matkhau123"}, headers=bearer(tok)).status_code == 200
    assert get_policy("un-dev1", bearer(tok)).status_code == 401  # token đã bị thu hồi
    assert client.post("/token/refresh", json={"refresh_token": tok["refresh_token"]}).status_code == 401
    log = [(a["action"], a["detail"]) for a in parent.get("/audit").json()]
    assert ("agent_uninstalled", "un-dev1") in log and ("uninstall_denied", "un-dev1") in log


def test_uninstall_password_cannot_be_guessed():
    _, tok = enroll_with_parent("un2@test.com", "un-dev2")
    for _ in range(5):
        client.post("/agent/uninstall", json={"password": "sai"}, headers=bearer(tok))
    r = client.post("/agent/uninstall", json={"password": "matkhau123"}, headers=bearer(tok))
    assert r.status_code == 429
