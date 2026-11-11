import os
import tempfile

os.environ["BEDUYAI_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")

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