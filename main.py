### Tạo máy chủ
from fastapi import FastAPI

app = FastAPI()

### Store SQLite
import sqlite3
import hashlib
import json
from fastapi import HTTPException
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
import secrets
import time
from fastapi import Request, Response
import os

DB_PATH = os.environ.get("BEDUYAI_DB", "beduyai.db")

ph = PasswordHasher()

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

with db() as conn:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_hash TEXT UNIQUE,
            ts TEXT, device_id TEXT, child_id TEXT, type TEXT,
            subject TEXT, duration_sec INTEGER, policy_id TEXT
        )
    """) # Cập nhật thêm unique để tránh lặp lại 1 event

### Register và login, lưu thông tin
with db() as conn:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE,
            password_hash TEXT
        )
    """)

### Register và login - End

### Login cookie

with db() as conn:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY,
            user_id INTEGER,
            expires_at REAL
        )
    """)

### Login cookie - End

with db() as conn:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS devices (
            device_id TEXT PRIMARY KEY,
            owner_id INTEGER
        )
    """)

with db() as conn:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS policies (
            owner_id INTEGER PRIMARY KEY,
            version INTEGER,
            daily_limit_minutes INTEGER,
            blocked_domains TEXT
        )
    """)

with db() as conn:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT,
            user_id INTEGER,
            action TEXT,
            detail TEXT
        )
    """)

### Store SQLite - End

@app.get("/health")
def health():
    return {"status": "ok"}

### Tạo máy chủ - End

### Gửi dữ liệu với POST
from pydantic import BaseModel, Field

class Heartbeat(BaseModel):
    device_id: str
    agent_version: str

@app.post("/heartbeat")
def heartbeat(hb: Heartbeat):
    return {"received": True, "device_id": hb.device_id}

### Gửi dữ liệu với POST - End

class PolicyIn(BaseModel):
    daily_limit_minutes: int = Field(ge=0, le=1440)
    blocked_domains: list[str]


def load_policy(conn, owner_id):
    row = conn.execute(
        "SELECT * FROM policies WHERE owner_id = ?", (owner_id,)
    ).fetchone()
    if row is None:
        return {"policy_version": 0, "daily_limit_minutes": 120, "blocked_domains": []}
    return {
        "policy_version": row["version"],
        "daily_limit_minutes": row["daily_limit_minutes"],
        "blocked_domains": json.loads(row["blocked_domains"]),
    }


@app.get("/policy")
def get_policy(request: Request):
    user = current_user(request)
    with db() as conn:
        return load_policy(conn, user["id"])


@app.put("/policy")
def put_policy(p: PolicyIn, request: Request):
    user = current_user(request)
    with db() as conn:
        conn.execute(
            "INSERT INTO policies (owner_id, version, daily_limit_minutes, blocked_domains) "
            "VALUES (?, 1, ?, ?) "
            "ON CONFLICT(owner_id) DO UPDATE SET "
            "version = version + 1, "
            "daily_limit_minutes = excluded.daily_limit_minutes, "
            "blocked_domains = excluded.blocked_domains",
            (user["id"], p.daily_limit_minutes, json.dumps(p.blocked_domains)),
        )
        audit(conn, user["id"], "policy_updated",
            f"limit={p.daily_limit_minutes}, blocked={len(p.blocked_domains)}")
        return load_policy(conn, user["id"])

### Viết hợp đồng (Literal: chỉ nhận giá trị gì)
from typing import Literal

class Event(BaseModel):
    ts: str
    device_id: str
    child_id: str
    type: Literal[
        "app_start", "app_stop", "domain_query", "blocked_app",
        "blocked_domain", "quota_warning", "locked",
        "unlock_request", "override_granted",
    ]
    subject: str
    duration_sec: int
    policy_id: str

@app.post("/events")
def receive_event(ev: Event, request: Request):
    user = current_user(request)
    with db() as conn:
        own = conn.execute(
            "SELECT 1 FROM devices WHERE device_id = ? AND owner_id = ?",
            (ev.device_id, user["id"]),
        ).fetchone()
    if own is None:
        raise HTTPException(status_code=403, detail="Thiết bị này không thuộc về bạn")

    fingerprint = hashlib.sha256(
        json.dumps(ev.model_dump(), sort_keys=True).encode()
    ).hexdigest()
    with db() as conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO events "
            "(event_hash, ts, device_id, child_id, type, subject, duration_sec, policy_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (fingerprint, ev.ts, ev.device_id, ev.child_id, ev.type,
             ev.subject, ev.duration_sec, ev.policy_id),
        )
    return {"stored": cur.rowcount == 1, "duplicate": cur.rowcount == 0}

@app.get("/events")
def list_events(request: Request):
    user = current_user(request)
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM events WHERE device_id IN "
            "(SELECT device_id FROM devices WHERE owner_id = ?) "
            "ORDER BY id DESC LIMIT 20",
            (user["id"],),
        ).fetchall()
    return [dict(r) for r in rows]

### Viết hợp đồng - End

class Credentials(BaseModel):
    email: str
    password: str

@app.post("/register")
def register(c: Credentials):
    try:
        with db() as conn:
            conn.execute(
                "INSERT INTO users (email, password_hash) VALUES (?, ?)",
                (c.email, ph.hash(c.password)),
            )
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Email đã tồn tại")
    return {"registered": True}

@app.post("/login")
def login(c: Credentials, response: Response):
    with db() as conn:
        row = conn.execute(
            "SELECT id, password_hash FROM users WHERE email = ?", (c.email,)
        ).fetchone()
    try:
        if row is None:
            raise VerifyMismatchError()
        ph.verify(row["password_hash"], c.password)
    except VerifyMismatchError:
        raise HTTPException(status_code=401, detail="Sai email hoặc mật khẩu")

    token = secrets.token_urlsafe(32)
    with db() as conn:
        conn.execute(
            "INSERT INTO sessions (token, user_id, expires_at) VALUES (?, ?, ?)",
            (token, row["id"], time.time() + 12 * 3600),
        )
        audit(conn, row["id"], "login")
    response.set_cookie("session", token, httponly=True, samesite="lax", max_age=12 * 3600)
    return {"logged_in": True}

def current_user(request: Request):
    token = request.cookies.get("session")
    if not token:
        raise HTTPException(status_code=401, detail="Chưa đăng nhập")
    with db() as conn:
        row = conn.execute(
            "SELECT users.id, users.email FROM sessions "
            "JOIN users ON users.id = sessions.user_id "
            "WHERE sessions.token = ? AND sessions.expires_at > ?",
            (token, time.time()),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="Phiên không hợp lệ hoặc đã hết hạn")
    return row

@app.get("/me")
def me(request: Request):
    user = current_user(request)
    return {"email": user["email"]}

@app.post("/logout")
def logout(request: Request, response: Response):
    token = request.cookies.get("session")
    if token:
        with db() as conn:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
    response.delete_cookie("session")
    return {"logged_out": True}

class DeviceIn(BaseModel):
    device_id: str

@app.post("/devices")
def add_device(d: DeviceIn, request: Request):
    user = current_user(request)
    try:
        with db() as conn:
            conn.execute(
                "INSERT INTO devices (device_id, owner_id) VALUES (?, ?)",
                (d.device_id, user["id"]),
            )
            audit(conn, user["id"], "device_added", d.device_id)
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Thiết bị đã được đăng ký")
    return {"device_id": d.device_id}

def audit(conn, user_id, action, detail=""):
    conn.execute(
        "INSERT INTO audit_log (ts, user_id, action, detail) VALUES (?, ?, ?, ?)",
        (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), user_id, action, detail),
    )


@app.get("/audit")
def list_audit(request: Request):
    user = current_user(request)
    with db() as conn:
        rows = conn.execute(
            "SELECT ts, action, detail FROM audit_log "
            "WHERE user_id = ? ORDER BY id DESC LIMIT 50",
            (user["id"],),
        ).fetchall()
    return [dict(r) for r in rows]