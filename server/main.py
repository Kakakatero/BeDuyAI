### Đọc khóa bí mật từ file .env (không đưa lên Git)
import os
from pathlib import Path

def load_env():
    # Tìm .env ở server/ trước, rồi tới thư mục gốc của dự án
    here = Path(__file__).resolve().parent
    for f in (here / ".env", here.parent / ".env"):
        if not f.exists():
            continue
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())

load_env()
POLICY_KEY = os.environ.get("BEDUYAI_POLICY_KEY", "").encode("utf-8")
### Đọc khóa - End

### Tạo máy chủ
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path

app = FastAPI()

### Giao diện Dashboard cha mẹ & góc của con (thư mục dashboard/)
DIST_DIR = Path(__file__).resolve().parent.parent / "dashboard"
if (DIST_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=DIST_DIR / "assets"), name="assets")

@app.get("/", include_in_schema=False)
def dashboard():
    return FileResponse(DIST_DIR / "index.html")

@app.get("/styles.css", include_in_schema=False)
def dashboard_css():
    return FileResponse(DIST_DIR / "styles.css", media_type="text/css")

@app.get("/data.js", include_in_schema=False)
def dashboard_data_js():
    return FileResponse(DIST_DIR / "data.js", media_type="application/javascript")

@app.get("/app.js", include_in_schema=False)
def dashboard_app_js():
    return FileResponse(DIST_DIR / "app.js", media_type="application/javascript")
### Giao diện Dashboard - End

### Store SQLite
import sqlite3
import hashlib
import json
from fastapi import HTTPException
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
import secrets
import time
from fastapi import Query, Request, Response
import os

DB_PATH = os.environ.get("BEDUYAI_DB", "beduyai.db")

ph = PasswordHasher()

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

with db() as conn:
    conn.execute("PRAGMA journal_mode=WAL")  # đọc và ghi cùng lúc không chặn nhau (đề mục 4.2)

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
            owner_id INTEGER,
            last_seen REAL
        )
    """)
    try:
        conn.execute("ALTER TABLE devices ADD COLUMN last_seen REAL")
    except sqlite3.OperationalError:
        pass

with db() as conn:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS policies (
            owner_id INTEGER PRIMARY KEY,
            version INTEGER,
            daily_limit_minutes INTEGER,
            blocked_domains TEXT,
            weekend_limit_minutes INTEGER DEFAULT 120,
            schedule_json TEXT
        )
    """)
    for col_sql in [
        "ALTER TABLE policies ADD COLUMN weekend_limit_minutes INTEGER DEFAULT 120",
        "ALTER TABLE policies ADD COLUMN schedule_json TEXT",
        "ALTER TABLE policies ADD COLUMN blocked_apps TEXT",
        "ALTER TABLE policies ADD COLUMN blocked_categories TEXT",
        "ALTER TABLE policies ADD COLUMN safesearch INTEGER DEFAULT 1",
        "ALTER TABLE policies ADD COLUMN app_budgets TEXT",
    ]:
        try:
            conn.execute(col_sql)
        except sqlite3.OperationalError:
            pass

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
from typing import Literal
from pydantic import BaseModel, Field, field_validator

class Heartbeat(BaseModel):
    device_id: str
    agent_version: str

@app.post("/heartbeat")
def heartbeat(hb: Heartbeat, request: Request):
    token_device, owner_id = device_auth(request)
    if hb.device_id != token_device:
        raise HTTPException(status_code=403, detail="Token không thuộc thiết bị này")
    with db() as conn:
        touch_device(conn, token_device)
    return {"received": True, "device_id": hb.device_id}

### Gửi dữ liệu với POST - End

### Chính sách: giờ, lịch, tên miền, ứng dụng, nhóm nội dung
# Đúng 6 danh sách chặn trong agent/blocked_domains.json. Mặc định cho trẻ 6-11 tuổi: chặn cả 6.
# Sáu nhóm phân loại của đề (giáo dục, giải trí...) nằm ở server/phan_loai.py.
CATEGORIES = ("social", "game", "adult", "gambling", "shopping", "streaming")


class BlockedApp(BaseModel):
    name: str = Field(min_length=1, max_length=120)                             # vd "game.exe"
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-fA-F]{64}$")      # nhận ra cả khi đổi tên
    label: str | None = Field(default=None, max_length=80)                      # tên hiện cho trẻ


class AppBudget(BaseModel):
    """Ngân sách mỗi ngày của một nhóm ứng dụng. minutes = None: chỉ đếm giờ, không giới hạn riêng."""
    group: Literal["study", "game", "fun"]
    minutes: int | None = Field(default=None, ge=0, le=1440)
    apps: list[BlockedApp] = Field(default=[], max_length=100)


class PolicyIn(BaseModel):
    """Trường nào không gửi (None) thì giữ nguyên giá trị đang có."""
    daily_limit_minutes: int = Field(ge=0, le=1440)
    blocked_domains: list[str]
    weekend_limit_minutes: int | None = Field(default=None, ge=0, le=1440)
    schedule: list[list[bool]] | None = None
    blocked_apps: list[BlockedApp] | None = Field(default=None, max_length=200)
    blocked_categories: list[Literal["social", "game", "adult", "gambling", "shopping", "streaming"]] | None = None
    safesearch: bool | None = None
    app_budgets: list[AppBudget] | None = Field(default=None, max_length=3)

    @field_validator("app_budgets")
    @classmethod
    def one_group_per_app(cls, v):
        groups = [b.group for b in v or []]
        names = [a.name.lower() for b in v or [] for a in b.apps]
        if len(set(groups)) != len(groups) or len(set(names)) != len(names):
            raise ValueError("Mỗi nhóm chỉ khai một lần, mỗi ứng dụng chỉ thuộc một nhóm")
        return v

    @field_validator("schedule")
    @classmethod
    def schedule_7x48(cls, v):
        if v is not None and (len(v) != 7 or any(len(day) != 48 for day in v)):
            raise ValueError("Lịch tuần phải có đúng 7 ngày, mỗi ngày 48 ô 30 phút")
        return v


def load_policy(conn, owner_id):
    row = conn.execute("SELECT * FROM policies WHERE owner_id = ?", (owner_id,)).fetchone()
    p = {
        "policy_version": 0,
        "daily_limit_minutes": 120,
        "weekend_limit_minutes": 120,
        "blocked_domains": [],
        "schedule": None,
        "blocked_apps": [],
        "blocked_categories": list(CATEGORIES),
        "safesearch": True,
        "app_budgets": [],
    }
    if row is None:
        return p
    p["policy_version"] = row["version"]
    p["daily_limit_minutes"] = row["daily_limit_minutes"]
    p["blocked_domains"] = json.loads(row["blocked_domains"])
    if row["weekend_limit_minutes"] is not None:
        p["weekend_limit_minutes"] = row["weekend_limit_minutes"]
    if row["schedule_json"]:
        p["schedule"] = json.loads(row["schedule_json"])
    if row["blocked_apps"]:
        p["blocked_apps"] = json.loads(row["blocked_apps"])
    if row["blocked_categories"]:
        p["blocked_categories"] = json.loads(row["blocked_categories"])
    if row["safesearch"] is not None:
        p["safesearch"] = bool(row["safesearch"])
    if row["app_budgets"]:
        p["app_budgets"] = json.loads(row["app_budgets"])
    return p


@app.get("/policy")
def get_policy(request: Request):
    user = current_user(request)
    with db() as conn:
        return load_policy(conn, user["id"])


@app.put("/policy")
def put_policy(p: PolicyIn, request: Request):
    user = current_user(request)
    with db() as conn:
        current = load_policy(conn, user["id"])
        merged = {**current, **p.model_dump(exclude_none=True)}  # trường không gửi thì giữ giá trị cũ
        if p.app_budgets is not None:  # exclude_none bỏ mất minutes = None ("không giới hạn"), nên ghi lại
            merged["app_budgets"] = [{"group": b.group, "minutes": b.minutes,
                                      "apps": [a.model_dump(exclude_none=True) for a in b.apps]} for b in p.app_budgets]
        conn.execute(
            "INSERT INTO policies (owner_id, version, daily_limit_minutes, blocked_domains, "
            "weekend_limit_minutes, schedule_json, blocked_apps, blocked_categories, safesearch, app_budgets) "
            "VALUES (?, 1, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(owner_id) DO UPDATE SET "
            "version = version + 1, "
            "daily_limit_minutes = excluded.daily_limit_minutes, "
            "blocked_domains = excluded.blocked_domains, "
            "weekend_limit_minutes = excluded.weekend_limit_minutes, "
            "schedule_json = excluded.schedule_json, "
            "blocked_apps = excluded.blocked_apps, "
            "blocked_categories = excluded.blocked_categories, "
            "safesearch = excluded.safesearch, "
            "app_budgets = excluded.app_budgets",
            (user["id"], merged["daily_limit_minutes"], json.dumps(merged["blocked_domains"]),
             merged["weekend_limit_minutes"],
             json.dumps(merged["schedule"]) if merged["schedule"] is not None else None,
             json.dumps(merged["blocked_apps"], ensure_ascii=False),
             json.dumps(merged["blocked_categories"]), int(merged["safesearch"]),
             json.dumps(merged["app_budgets"], ensure_ascii=False)),
        )
        new = load_policy(conn, user["id"])
        audit(conn, user["id"], "policy_updated",
              f"limit={new['daily_limit_minutes']}, weekend={new['weekend_limit_minutes']}, "
              f"domains={len(new['blocked_domains'])}, apps={len(new['blocked_apps'])}, "
              f"categories={len(new['blocked_categories'])}",
              ip=client_ip(request),
              old_value=json.dumps(current, ensure_ascii=False),
              new_value=json.dumps(new, ensure_ascii=False))
        return new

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
def list_events(request: Request, limit: int = Query(20, ge=1, le=200), offset: int = Query(0, ge=0)):
    """Sự kiện mới nhất trước, có phân trang (limit tối đa 200)."""
    user = current_user(request)
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM events WHERE device_id IN "
            "(SELECT device_id FROM devices WHERE owner_id = ?) "
            "ORDER BY id DESC LIMIT ? OFFSET ?",
            (user["id"], limit, offset),
        ).fetchall()
    return [dict(r) for r in rows]

### Viết hợp đồng - End

from pydantic import Field


class Credentials(BaseModel):
    email: str
    password: str


class RegisterIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=10, max_length=128)  # đề: tối thiểu 10 ký tự


@app.post("/register")
def register(c: RegisterIn, request: Request):
    try:
        with db() as conn:
            cur = conn.execute(
                "INSERT INTO users (email, password_hash) VALUES (?, ?)",
                (c.email, ph.hash(c.password)),
            )
            audit(conn, cur.lastrowid, "registered", ip=client_ip(request))
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Email đã tồn tại")
    return {"registered": True}


@app.post("/login")
def login(c: Credentials, request: Request, response: Response):
    ip = client_ip(request)
    key = c.email.strip().lower()  # đếm lần sai theo email, không phân biệt hoa thường
    with db() as conn:
        if ip_blocked(conn, ip):
            raise HTTPException(status_code=429, detail="Thử đăng nhập sai quá nhiều lần từ địa chỉ này, đợi 15 phút")
        wait = login_locked_for(conn, key)
        if wait > 0:
            raise HTTPException(status_code=429, detail=f"Tài khoản tạm khóa, thử lại sau {int(wait // 60) + 1} phút")

        row = conn.execute(
            "SELECT id, password_hash FROM users WHERE email = ?", (c.email,)
        ).fetchone()
        ok = False
        if row is not None:
            try:
                ok = ph.verify(row["password_hash"], c.password)
            except Exception:
                ok = False

        if ok:
            conn.execute("DELETE FROM login_failures WHERE email = ?", (key,))
            token = secrets.token_urlsafe(32)
            csrf = secrets.token_urlsafe(32)
            conn.execute(
                "INSERT INTO sessions (token, user_id, expires_at, csrf) VALUES (?, ?, ?, ?)",
                (token, row["id"], time.time() + 12 * 3600, csrf),
            )
            audit(conn, row["id"], "login", ip=ip)
        else:
            locked_now = record_login_failure(conn, key, ip)
            if row is not None:
                audit(conn, row["id"], "login_locked" if locked_now else "login_failed", ip=ip)

    # Báo lỗi SAU khi ra khỏi 'with' để lần sai vẫn được lưu lại
    if not ok:
        raise HTTPException(status_code=401, detail="Sai email hoặc mật khẩu")
    secure = os.environ.get("BEDUYAI_COOKIE_SECURE") == "1"  # bật khi chạy https
    response.set_cookie("session", token, httponly=True, samesite="lax",
                        secure=secure, max_age=12 * 3600)
    response.set_cookie("csrf_token", csrf, httponly=False, samesite="lax",
                        secure=secure, max_age=12 * 3600)
    return {"logged_in": True}

### Vai trò: parent (bố mẹ) và child (trẻ, chỉ xem)

for col in ("role TEXT NOT NULL DEFAULT 'parent'", "parent_id INTEGER"):
    try:
        with db() as conn:
            conn.execute(f"ALTER TABLE users ADD COLUMN {col}")
    except sqlite3.OperationalError:
        pass  # cột đã có từ lần chạy trước


def session_user(request: Request):
    """Ai đang đăng nhập (bố mẹ hay trẻ). Chưa kiểm vai trò."""
    token = request.cookies.get("session")
    if not token:
        raise HTTPException(status_code=401, detail="Chưa đăng nhập")
    with db() as conn:
        row = conn.execute(
            "SELECT users.id, users.email, users.role, users.parent_id FROM sessions "
            "JOIN users ON users.id = sessions.user_id "
            "WHERE sessions.token = ? AND sessions.expires_at > ?",
            (token, time.time()),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="Phiên không hợp lệ hoặc đã hết hạn")
    return row


def current_user(request: Request):
    """Chỉ bố mẹ. Mọi đường của bố mẹ đi qua hàm này, nên tài khoản trẻ bị chặn ở mọi chỗ."""
    row = session_user(request)
    if row["role"] != "parent":
        raise HTTPException(status_code=403, detail="Chỉ dành cho tài khoản phụ huynh")
    return row


def child_user(request: Request):
    """Chỉ tài khoản của trẻ."""
    row = session_user(request)
    if row["role"] != "child":
        raise HTTPException(status_code=403, detail="Chỉ dành cho tài khoản của trẻ")
    return row


def admin_user(request: Request):
    """Chỉ quản trị máy chủ. Tạo bằng lệnh: python server/tao_admin.py <email>."""
    row = session_user(request)
    if row["role"] != "admin":
        raise HTTPException(status_code=403, detail="Chỉ dành cho quản trị máy chủ")
    return row


@app.get("/me")
def me(request: Request):
    user = session_user(request)
    return {"email": user["email"], "role": user["role"]}

### Vai trò - End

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
            audit(conn, user["id"], "device_added", d.device_id, ip=client_ip(request))
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Thiết bị đã được đăng ký")
    return {"device_id": d.device_id}

@app.get("/devices")
def list_devices(request: Request):
    user = current_user(request)
    now = time.time()
    with db() as conn:
        rows = conn.execute(
            "SELECT d.device_id, d.last_seen, d.applied_version, d.child_id, u.email AS child_email "
            "FROM devices d LEFT JOIN users u ON u.id = d.child_id "
            "WHERE d.owner_id = ? ORDER BY d.device_id",
            (user["id"],),
        ).fetchall()
    return [
        {
            "device_id": r["device_id"],
            "last_seen": r["last_seen"],
            "applied_version": r["applied_version"],
            "online": bool(r["last_seen"] and (now - r["last_seen"] <= 90)),
            "child_id": r["child_id"],
            "child_email": r["child_email"],
        }
        for r in rows
    ]

### Gỡ máy, xóa dữ liệu của con, xóa tài khoản

async def close_agent(device_id):
    """Cắt đường WebSocket của một máy (khi gỡ máy hoặc xóa tài khoản)."""
    ws = connections.get(device_id)
    if ws is not None:
        connections.remove(device_id, ws)
        try:
            await ws.close(code=1008)
        except Exception:
            pass


def forget_device(conn, device_id):
    """Xóa mọi thứ gắn với một máy: sự kiện, token, lệnh."""
    conn.execute("DELETE FROM events WHERE device_id = ?", (device_id,))
    conn.execute("DELETE FROM device_tokens WHERE device_id = ?", (device_id,))
    conn.execute("DELETE FROM commands WHERE device_id = ?", (device_id,))
    conn.execute("DELETE FROM usage_daily WHERE device_id = ?", (device_id,))


@app.delete("/devices/{device_id}")
async def remove_device(device_id: str, request: Request):
    user = current_user(request)
    with db() as conn:
        cur = conn.execute(
            "DELETE FROM devices WHERE device_id = ? AND owner_id = ?",
            (device_id, user["id"]),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Không tìm thấy thiết bị")
        forget_device(conn, device_id)
        audit(conn, user["id"], "device_removed", device_id, ip=client_ip(request))
    await close_agent(device_id)
    return {"removed": device_id}


class UninstallIn(BaseModel):
    password: str = Field(min_length=1, max_length=128)


@app.post("/agent/uninstall")
async def agent_uninstall(u: UninstallIn, request: Request):
    """Gỡ BeDuyAI hợp pháp (đề F4): bố mẹ nhập mật khẩu ngay trên máy của con.

    Token cho biết máy nào, từ đó biết tài khoản bố mẹ. Đúng mật khẩu thì thu hồi token của máy và ghi nhật ký.
    Sai mật khẩu thì tính như đăng nhập sai: 5 lần là khóa 15 phút, nên con không thử mò được.
    Máy vẫn còn trong danh sách trên web để bố mẹ xem lại báo cáo cũ.
    """
    device_id, owner_id = device_auth(request)
    ip = client_ip(request)
    with db() as conn:
        row = conn.execute("SELECT email, password_hash FROM users WHERE id = ?", (owner_id,)).fetchone()
        key = row["email"].strip().lower()
        if ip_blocked(conn, ip) or login_locked_for(conn, key) > 0:
            raise HTTPException(status_code=429, detail="Nhập sai quá nhiều lần, đợi 15 phút rồi thử lại")
        try:
            ok = ph.verify(row["password_hash"], u.password)
        except Exception:
            ok = False
        if ok:
            conn.execute("DELETE FROM login_failures WHERE email = ?", (key,))
            conn.execute("UPDATE device_tokens SET revoked = 1 WHERE device_id = ?", (device_id,))
        else:
            record_login_failure(conn, key, ip)
        audit(conn, owner_id, "agent_uninstalled" if ok else "uninstall_denied", device_id, ip=ip)
    # Báo lỗi SAU khi ra khỏi 'with' để lần sai vẫn được lưu lại
    if not ok:
        raise HTTPException(status_code=403, detail="Sai mật khẩu phụ huynh")
    await close_agent(device_id)
    return {"uninstalled": device_id}


@app.delete("/events")
async def clear_events(request: Request):
    """Nút 'Xóa toàn bộ dữ liệu của con tôi': xóa trên server và ra lệnh agent xóa bộ đệm."""
    user = current_user(request)
    with db() as conn:
        devices = [
            r["device_id"]
            for r in conn.execute(
                "SELECT device_id FROM devices WHERE owner_id = ?", (user["id"],)
            ).fetchall()
        ]
        deleted = conn.execute(
            "DELETE FROM events WHERE device_id IN "
            "(SELECT device_id FROM devices WHERE owner_id = ?)",
            (user["id"],),
        ).rowcount
        conn.execute(
            "DELETE FROM usage_daily WHERE device_id IN "
            "(SELECT device_id FROM devices WHERE owner_id = ?)",
            (user["id"],),
        )
        wipe_rows = [create_command(conn, user["id"], d, "wipe_data") for d in devices]
        audit(conn, user["id"], "events_deleted",
              f"deleted={deleted}, devices={len(devices)}", ip=client_ip(request))

    notified, pending = [], []
    for row in wipe_rows:
        ws = connections.get(row["device_id"])
        if ws is not None:
            try:
                await send_command(ws, row)
                notified.append(row["device_id"])
                continue
            except Exception:
                connections.remove(row["device_id"], ws)
        pending.append(row["device_id"])  # máy đang tắt: nối lại sẽ nhận lệnh xóa
    return {"deleted": deleted, "agents_notified": notified, "agents_pending": pending}


@app.delete("/me")
async def delete_account(request: Request, response: Response):
    user = current_user(request)
    uid = user["id"]
    with db() as conn:
        devices = [
            r["device_id"]
            for r in conn.execute(
                "SELECT device_id FROM devices WHERE owner_id = ?", (uid,)
            ).fetchall()
        ]
        for d in devices:
            forget_device(conn, d)
        conn.execute("DELETE FROM devices WHERE owner_id = ?", (uid,))
        conn.execute("DELETE FROM policies WHERE owner_id = ?", (uid,))
        conn.execute("DELETE FROM pairing_codes WHERE owner_id = ?", (uid,))
        conn.execute("DELETE FROM commands WHERE owner_id = ?", (uid,))
        conn.execute("DELETE FROM audit_log WHERE user_id = ?", (uid,))
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
        conn.execute("DELETE FROM login_failures WHERE email = ?", (user["email"].strip().lower(),))
        conn.execute("DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE parent_id = ?)", (uid,))
        conn.execute("DELETE FROM users WHERE parent_id = ?", (uid,))
        conn.execute("DELETE FROM users WHERE id = ?", (uid,))
    for d in devices:
        await close_agent(d)
    response.delete_cookie("session")
    return {"account_deleted": True}

### Gỡ máy, xóa dữ liệu của con, xóa tài khoản - End

### Bảo mật đăng nhập và nhật ký kiểm toán

for col in ("ip TEXT", "old_value TEXT", "new_value TEXT"):
    try:
        with db() as conn:
            conn.execute(f"ALTER TABLE audit_log ADD COLUMN {col}")
    except sqlite3.OperationalError:
        pass  # cột đã có từ lần chạy trước

with db() as conn:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS login_failures (
            email TEXT PRIMARY KEY,
            fails INTEGER NOT NULL DEFAULT 0,
            last_fail REAL NOT NULL DEFAULT 0,
            locked_until REAL NOT NULL DEFAULT 0
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS login_attempts (
            ip TEXT NOT NULL,
            ts REAL NOT NULL
        )
    """)

MAX_FAILS = 5              # sai 5 lần liên tiếp
LOCK_SECONDS = 15 * 60     # thì khóa tài khoản 15 phút
IP_WINDOW = 15 * 60        # trong 15 phút
IP_FAIL_LIMIT = 20         # một IP sai quá 20 lần thì chặn IP đó


def client_ip(request) -> str:
    return request.client.host if request.client else "unknown"


### Mã hóa trường nhạy cảm bằng AES-GCM (đề F5)
import base64
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ENC_PREFIX = "enc1:"  # đánh dấu giá trị đã mã hóa; dữ liệu cũ (chữ thường) vẫn đọc được


def data_key():
    """Khóa 256 bit từ biến môi trường BEDUYAI_DATA_KEY (64 ký tự hex). Không ghi khóa vào code."""
    raw = os.environ.get("BEDUYAI_DATA_KEY", "")
    return bytes.fromhex(raw) if raw else None


if data_key() is None:
    print("CẢNH BÁO: chưa có BEDUYAI_DATA_KEY, IP và giá trị cũ/mới trong nhật ký sẽ KHÔNG được mã hóa. "
          "Chạy: python server/tao_khoa.py")


def encrypt_field(value, field):
    """AES-256-GCM: nonce ngẫu nhiên 12 byte cho mỗi giá trị; tên trường là dữ liệu xác thực kèm theo,
    nên chép giá trị mã hóa từ cột này sang cột khác thì giải mã sẽ báo lỗi."""
    key = data_key()
    if value is None or key is None:
        return value
    nonce = secrets.token_bytes(12)
    cipher = AESGCM(key).encrypt(nonce, str(value).encode("utf-8"), field.encode())
    return ENC_PREFIX + base64.b64encode(nonce + cipher).decode()


def decrypt_field(value, field):
    if not isinstance(value, str) or not value.startswith(ENC_PREFIX):
        return value
    key = data_key()
    if key is None:
        return "(đã mã hóa, thiếu khóa)"
    raw = base64.b64decode(value[len(ENC_PREFIX):])
    try:
        return AESGCM(key).decrypt(raw[:12], raw[12:], field.encode()).decode("utf-8")
    except InvalidTag:
        return "(dữ liệu bị sửa hoặc sai khóa)"

### Mã hóa trường nhạy cảm - End


def audit(conn, user_id, action, detail="", ip=None, old_value=None, new_value=None):
    conn.execute(
        "INSERT INTO audit_log (ts, user_id, action, detail, ip, old_value, new_value) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), user_id, action, detail,
         encrypt_field(ip, "ip"), encrypt_field(old_value, "old_value"),
         encrypt_field(new_value, "new_value")),
    )


def login_locked_for(conn, email) -> float:
    """Tài khoản còn bị khóa bao nhiêu giây (0 nếu không khóa)."""
    row = conn.execute(
        "SELECT locked_until FROM login_failures WHERE email = ?", (email,)
    ).fetchone()
    return max(0.0, row["locked_until"] - time.time()) if row else 0.0


def ip_blocked(conn, ip) -> bool:
    n = conn.execute(
        "SELECT COUNT(*) AS n FROM login_attempts WHERE ip = ? AND ts > ?",
        (ip, time.time() - IP_WINDOW),
    ).fetchone()["n"]
    return n >= IP_FAIL_LIMIT


def record_login_failure(conn, email, ip) -> bool:
    """Ghi một lần sai. Trả về True nếu lần sai này làm tài khoản bị khóa."""
    now = time.time()
    conn.execute("DELETE FROM login_attempts WHERE ts < ?", (now - IP_WINDOW,))
    conn.execute("INSERT INTO login_attempts (ip, ts) VALUES (?, ?)", (ip, now))
    conn.execute(
        "INSERT INTO login_failures (email, fails, last_fail) VALUES (?, 1, ?) "
        "ON CONFLICT(email) DO UPDATE SET "
        "fails = CASE WHEN last_fail < ? THEN 1 ELSE fails + 1 END, last_fail = ?",
        (email, now, now - LOCK_SECONDS, now),
    )
    fails = conn.execute(
        "SELECT fails FROM login_failures WHERE email = ?", (email,)
    ).fetchone()["fails"]
    if fails >= MAX_FAILS:
        conn.execute(
            "UPDATE login_failures SET fails = 0, locked_until = ? WHERE email = ?",
            (now + LOCK_SECONDS, email),
        )
        return True
    return False

### Bảo mật đăng nhập và nhật ký kiểm toán - End


@app.get("/audit")
def list_audit(request: Request, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    user = current_user(request)
    with db() as conn:
        rows = conn.execute(
            "SELECT ts, action, detail, ip, old_value, new_value FROM audit_log "
            "WHERE user_id = ? ORDER BY id DESC LIMIT ? OFFSET ?",
            (user["id"], limit, offset),
        ).fetchall()
    secret = ("ip", "old_value", "new_value")
    return [{k: decrypt_field(r[k], k) if k in secret else r[k] for k in r.keys()} for r in rows]

### Chính sách gửi cho agent, có chữ ký HMAC
import hmac

def canonical_json(obj) -> bytes:
    # Viết JSON theo luật cố định để hai bên ra cùng một chuỗi byte
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def sign(obj) -> str:
    if not POLICY_KEY:
        raise HTTPException(status_code=500, detail="Máy chủ chưa có BEDUYAI_POLICY_KEY")
    return hmac.new(POLICY_KEY, canonical_json(obj), hashlib.sha256).hexdigest()

def to_agent_policy(p: dict) -> dict:
    # Đổi từ dạng lưu trong máy chủ sang dạng agent của Trí cần
    sched = p["schedule"]
    return {
        "policy_version": p["policy_version"],
        "child_id": None,
        "quota_minutes": {
            "weekday": p["daily_limit_minutes"],
            "weekend": p["weekend_limit_minutes"],
        },
        "schedule": ["".join("1" if slot else "0" for slot in day) for day in sched] if sched else None,
        "blocked_categories": p["blocked_categories"],
        "extra_blocked_domains": p["blocked_domains"],
        "allowed_domains": [],
        "safesearch": p["safesearch"],
        "blocked_apps": p["blocked_apps"],
        "allowed_apps": [],
        "app_budgets": p["app_budgets"],
    }

def device_auth(request: Request):
    """Đọc 'Authorization: Bearer <access token>', trả về (device_id, owner_id)."""
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="Thiếu access token")
    with db() as conn:
        row = conn.execute(
            "SELECT device_id FROM device_tokens "
            "WHERE token_hash = ? AND kind = 'access' AND revoked = 0 AND expires_at > ?",
            (hash_code(token.strip()), time.time()),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=401, detail="Access token không hợp lệ hoặc đã hết hạn")
        dev = conn.execute(
            "SELECT owner_id FROM devices WHERE device_id = ?", (row["device_id"],)
        ).fetchone()
        if dev is None:
            raise HTTPException(status_code=401, detail="Thiết bị đã bị gỡ")
    return row["device_id"], dev["owner_id"]

### Số giây đã dùng mỗi ngày (bộ đếm quota của agent), gửi kèm nhịp tim (đề mục 4.3)
with db() as conn:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS usage_daily (
            device_id TEXT NOT NULL,
            day TEXT NOT NULL,
            used_sec INTEGER NOT NULL,
            PRIMARY KEY (device_id, day)
        )
    """)


def record_usage(conn, device_id, day, used_sec):
    """Chỉ nhận số lớn hơn: bộ đếm trong một ngày không bao giờ giảm."""
    conn.execute(
        "INSERT INTO usage_daily (device_id, day, used_sec) VALUES (?, ?, ?) "
        "ON CONFLICT(device_id, day) DO UPDATE SET used_sec = MAX(used_sec, excluded.used_sec)",
        (device_id, day, used_sec),
    )


@app.get("/agent/policy")
def agent_policy(request: Request, device_id: str, applied_version: int = 0,
                 used_sec: int | None = Query(None, ge=0, le=86400),
                 usage_day: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$")):
    """Nhịp tim + lấy chính sách. used_sec, usage_day là tùy chọn: agent bản cũ không gửi vẫn chạy."""
    token_device, owner_id = device_auth(request)
    if device_id != token_device:
        raise HTTPException(status_code=403, detail="Token không thuộc thiết bị này")
    with db() as conn:
        touch_device(conn, token_device, applied_version)
        if used_sec is not None and usage_day is not None:
            record_usage(conn, token_device, usage_day, used_sec)
        p = load_policy(conn, owner_id)
    policy = to_agent_policy(p)
    return {"policy": policy, "signature": sign(policy)}
### Chính sách cho agent - End

### Mã ghép đôi thiết bị
PAIRING_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # bỏ O, 0, I, 1 cho khỏi nhầm
PAIRING_TTL = 10 * 60  # 10 phút

with db() as conn:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pairing_codes (
            code_hash TEXT PRIMARY KEY,
            owner_id INTEGER NOT NULL,
            expires_at REAL NOT NULL,
            used INTEGER NOT NULL DEFAULT 0
        )
    """)

def hash_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()

@app.post("/pairing-codes")
def create_pairing_code(request: Request):
    user = current_user(request)
    code = "".join(secrets.choice(PAIRING_ALPHABET) for _ in range(8))
    with db() as conn:
        conn.execute(
            "INSERT INTO pairing_codes (code_hash, owner_id, expires_at) VALUES (?, ?, ?)",
            (hash_code(code), user["id"], time.time() + PAIRING_TTL),
        )
        audit(conn, user["id"], "pairing_code_created", ip=client_ip(request))
    return {"code": code, "expires_in_sec": PAIRING_TTL}
### Mã ghép đôi - End

### Server nhận mã ghép đôi và gắn thiết bị vào tài khoản
class EnrollIn(BaseModel):
    code: str = Field(min_length=8, max_length=8)
    device_id: str = Field(min_length=1, max_length=64)

@app.post("/enroll")
def enroll(e: EnrollIn, request: Request):
    # Chống đoán mã: một IP gửi sai quá 20 lần trong 15 phút thì bị chặn.
    # Đếm riêng với đăng nhập (thêm tiền tố) để đoán mã không khóa luôn việc đăng nhập.
    bucket = "enroll:" + client_ip(request)
    with db() as conn:
        if ip_blocked(conn, bucket):
            raise HTTPException(status_code=429, detail="Nhập sai mã ghép đôi quá nhiều lần, đợi 15 phút")
    try:
        return enroll_device(e, client_ip(request))
    except HTTPException as err:
        if err.status_code == 400:
            with db() as conn:  # giao dịch riêng: lần sai vẫn được lưu dù ghép đôi bị hủy
                conn.execute("INSERT INTO login_attempts (ip, ts) VALUES (?, ?)", (bucket, time.time()))
        raise


def enroll_device(e: EnrollIn, ip=None):
    code_hash = hash_code(e.code.strip().upper())
    with db() as conn:
        # Một câu lệnh duy nhất vừa kiểm tra vừa đánh dấu "đã dùng",
        # nên hai máy gửi cùng mã cùng lúc thì chỉ một máy thắng.
        result = conn.execute(
            "UPDATE pairing_codes SET used = 1 "
            "WHERE code_hash = ? AND used = 0 AND expires_at > ?",
            (code_hash, time.time()),
        )
        if result.rowcount == 0:
            raise HTTPException(status_code=400, detail="Mã ghép đôi không đúng hoặc đã hết hạn")
        owner_id = conn.execute(
            "SELECT owner_id FROM pairing_codes WHERE code_hash = ?", (code_hash,)
        ).fetchone()["owner_id"]
        try:
            conn.execute(
                "INSERT INTO devices (device_id, owner_id) VALUES (?, ?)",
                (e.device_id, owner_id),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail="Thiết bị đã được đăng ký")
        audit(conn, owner_id, "device_paired", e.device_id, ip=ip)  # IP của máy con
        tokens = issue_tokens(conn, e.device_id)
    return {"paired": True, "device_id": e.device_id, **tokens}
### Ghép đôi - End

### Token thiết bị: access 15 phút, refresh 30 ngày
ACCESS_TTL = 15 * 60
REFRESH_TTL = 30 * 24 * 3600

with db() as conn:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS device_tokens (
            token_hash TEXT PRIMARY KEY,
            device_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            expires_at REAL NOT NULL,
            revoked INTEGER NOT NULL DEFAULT 0
        )
    """)

def issue_tokens(conn, device_id):
    now = time.time()
    access = secrets.token_urlsafe(32)
    refresh = secrets.token_urlsafe(32)
    conn.execute(
        "INSERT INTO device_tokens (token_hash, device_id, kind, expires_at) VALUES (?, ?, 'access', ?)",
        (hash_code(access), device_id, now + ACCESS_TTL),
    )
    conn.execute(
        "INSERT INTO device_tokens (token_hash, device_id, kind, expires_at) VALUES (?, ?, 'refresh', ?)",
        (hash_code(refresh), device_id, now + REFRESH_TTL),
    )
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "Bearer",
        "access_expires_in_sec": ACCESS_TTL,
    }

class RefreshIn(BaseModel):
    refresh_token: str = Field(min_length=10, max_length=200)

@app.post("/token/refresh")
def refresh_token(r: RefreshIn):
    h = hash_code(r.refresh_token)
    with db() as conn:
        # Vừa kiểm tra vừa hủy thẻ cũ trong một câu lệnh: mỗi refresh token chỉ dùng được một lần
        used = conn.execute(
            "UPDATE device_tokens SET revoked = 1 "
            "WHERE token_hash = ? AND kind = 'refresh' AND revoked = 0 AND expires_at > ?",
            (h, time.time()),
        )
        if used.rowcount == 0:
            raise HTTPException(status_code=401, detail="Refresh token không hợp lệ hoặc đã hết hạn")
        device_id = conn.execute(
            "SELECT device_id FROM device_tokens WHERE token_hash = ?", (h,)
        ).fetchone()["device_id"]
        if conn.execute("SELECT 1 FROM devices WHERE device_id = ?", (device_id,)).fetchone() is None:
            raise HTTPException(status_code=401, detail="Thiết bị đã bị gỡ")
        return issue_tokens(conn, device_id)
### Token thiết bị - End

### Server nhận sự kiện theo lô từ agent (POST /agent/events)
class AgentEvent(Event):
    event_id: str = Field(min_length=1, max_length=64)  # chỉ để chống trùng, không lưu như trường của sự kiện
    child_id: str | None = None
    duration_sec: int = Field(ge=0)

class EventBatch(BaseModel):
    device_id: str
    events: list[AgentEvent] = Field(max_length=100)

def ts_epoch(ts):
    """Đổi ts dạng ISO (vd 2026-12-04T08:00:00Z) sang số giây; sai định dạng thì None."""
    from datetime import datetime
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


@app.post("/agent/events")
def agent_events(batch: EventBatch, request: Request):
    token_device, owner_id = device_auth(request)
    # Máy chỉ được ghi sự kiện của chính nó
    if batch.device_id != token_device or any(e.device_id != token_device for e in batch.events):
        raise HTTPException(status_code=403, detail="Sự kiện không thuộc thiết bị của token này")
    stored = dropped = 0
    with db() as conn:  # cả lô là một giao dịch: lưu hết hoặc không lưu gì
        touch_device(conn, token_device)
        # Bố mẹ đã bấm "xóa dữ liệu của con" mà agent chưa báo xóa xong bộ đệm:
        # bỏ sự kiện cũ hơn lúc bấm, để dữ liệu đã xóa không "sống lại".
        # Agent báo 'applied' thì ngừng lọc, để trẻ không lùi đồng hồ mà giấu được sự kiện mới.
        wipe_at = conn.execute(
            "SELECT MAX(created_at) AS t FROM commands "
            "WHERE device_id = ? AND type = 'wipe_data' AND status != 'applied'",
            (token_device,),
        ).fetchone()["t"]
        # Máy đã gắn với bé nào thì server tự ghi child_id, không tin giá trị máy trẻ gửi lên
        child_id = conn.execute(
            "SELECT child_id FROM devices WHERE device_id = ?", (token_device,)
        ).fetchone()["child_id"]
        for e in batch.events:
            if wipe_at is not None:
                t = ts_epoch(e.ts)
                if t is None or t < wipe_at:
                    dropped += 1
                    continue
            key = hashlib.sha256(f"{token_device}:{e.event_id}".encode()).hexdigest()
            cur = conn.execute(
                "INSERT OR IGNORE INTO events "
                "(event_hash, ts, device_id, child_id, type, subject, duration_sec, policy_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (key, e.ts, e.device_id, str(child_id) if child_id is not None else e.child_id, e.type,
                 e.subject, e.duration_sec, e.policy_id),
            )
            stored += cur.rowcount
    return {"received": len(batch.events), "stored": stored,
            "duplicate": len(batch.events) - stored - dropped, "dropped": dropped}
### Nhận sự kiện theo lô - End

### Ghi lại lần cuối thấy thiết bị (nhịp tim)
with db() as conn:
    try:
        conn.execute("ALTER TABLE devices ADD COLUMN applied_version INTEGER")
    except sqlite3.OperationalError:
        pass  # cột đã có từ trước

with db() as conn:
    try:
        conn.execute("ALTER TABLE devices ADD COLUMN child_id INTEGER")  # máy này của bé nào
    except sqlite3.OperationalError:
        pass


def touch_device(conn, device_id, applied_version=None):
    if applied_version is None:
        conn.execute("UPDATE devices SET last_seen = ? WHERE device_id = ?",
                     (time.time(), device_id))
    else:
        conn.execute("UPDATE devices SET last_seen = ?, applied_version = ? WHERE device_id = ?",
                     (time.time(), applied_version, device_id))
### Nhịp tim - End

### Lệnh khẩn gửi cho agent (WebSocket)

with db() as conn:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS commands (
            command_id TEXT PRIMARY KEY,
            device_id TEXT NOT NULL,
            owner_id INTEGER NOT NULL,
            type TEXT NOT NULL,
            minutes INTEGER,
            status TEXT NOT NULL DEFAULT 'pending',
            detail TEXT NOT NULL DEFAULT '',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )
    """)


def command_payload(row) -> dict:
    """Phần nội dung lệnh đúng định dạng của agent (add_time mới có 'minutes')."""
    cmd = {"command_id": row["command_id"], "type": row["type"]}
    if row["type"] == "add_time":
        cmd["minutes"] = row["minutes"]
    return cmd


def signed_command(row) -> dict:
    """Lệnh kèm chữ ký HMAC: {"command": {...}, "signature": "..."}."""
    cmd = command_payload(row)
    return {"command": cmd, "signature": sign(cmd)}


def create_command(conn, owner_id, device_id, type, minutes=None):
    """Ghi lệnh vào sổ với trạng thái 'pending', trả về dòng vừa tạo."""
    command_id = secrets.token_urlsafe(12)
    now = time.time()
    conn.execute(
        "INSERT INTO commands "
        "(command_id, device_id, owner_id, type, minutes, status, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, 'pending', ?, ?)",
        (command_id, device_id, owner_id, type, minutes, now, now),
    )
    return conn.execute(
        "SELECT * FROM commands WHERE command_id = ?", (command_id,)
    ).fetchone()

### Lệnh khẩn gửi cho agent (WebSocket) - End

### WebSocket cho agent

from fastapi import WebSocket, WebSocketDisconnect


class AgentConnections:
    """Danh sách agent đang nối: device_id -> WebSocket."""

    def __init__(self):
        self.active = {}

    async def add(self, device_id, ws):
        old = self.active.get(device_id)
        self.active[device_id] = ws
        if old is not None:  # cùng một máy nối lại: đóng đường dây cũ
            try:
                await old.close(code=1000)
            except Exception:
                pass

    def remove(self, device_id, ws):
        if self.active.get(device_id) is ws:
            del self.active[device_id]

    def get(self, device_id):
        return self.active.get(device_id)


connections = AgentConnections()

STATUS_FROM_AGENT = {"processing", "applied", "failed"}


def pending_commands(conn, device_id):
    """Lệnh chưa xong của một máy, theo thứ tự tạo."""
    return conn.execute(
        "SELECT * FROM commands WHERE device_id = ? "
        "AND status IN ('pending', 'sent', 'processing') ORDER BY created_at",
        (device_id,),
    ).fetchall()


def set_command_status(conn, command_id, device_id, status, detail=""):
    """Agent báo trạng thái. Chỉ nhận cho lệnh của đúng máy đó, và không lùi lại
    khi lệnh đã 'applied' hoặc 'failed'. Trả về owner_id nếu có cập nhật."""
    row = conn.execute(
        "SELECT owner_id FROM commands WHERE command_id = ? AND device_id = ?",
        (command_id, device_id),
    ).fetchone()
    if row is None:
        return None
    result = conn.execute(
        "UPDATE commands SET status = ?, detail = ?, updated_at = ? "
        "WHERE command_id = ? AND device_id = ? AND status NOT IN ('applied', 'failed')",
        (status, detail, time.time(), command_id, device_id),
    )
    return row["owner_id"] if result.rowcount else None


async def send_command(ws, row):
    """Gửi một lệnh đã ký qua WebSocket, rồi đổi 'pending' thành 'sent'."""
    await ws.send_json(signed_command(row))
    with db() as conn:
        conn.execute(
            "UPDATE commands SET status = 'sent', updated_at = ? "
            "WHERE command_id = ? AND status = 'pending'",
            (time.time(), row["command_id"]),
        )


@app.websocket("/ws/agent")
async def ws_agent(ws: WebSocket, device_id: str):
    # Xác thực bằng header 'Authorization: Bearer ...' như /agent/policy
    try:
        token_device, owner_id = device_auth(ws)
    except HTTPException:
        await ws.close(code=1008)
        return
    if device_id != token_device:
        await ws.close(code=1008)
        return

    await ws.accept()
    await connections.add(device_id, ws)
    try:
        with db() as conn:
            touch_device(conn, device_id)
            rows = pending_commands(conn, device_id)
        for row in rows:  # lệnh nằm chờ lúc máy mất mạng: gửi bù
            await send_command(ws, row)

        while True:
            text = await ws.receive_text()
            try:
                msg = json.loads(text)
            except ValueError:
                continue
            if not isinstance(msg, dict):
                continue
            command_id = msg.get("command_id")
            status = msg.get("status")
            if not isinstance(command_id, str) or status not in STATUS_FROM_AGENT:
                continue
            detail = str(msg.get("detail", ""))[:200]
            with db() as conn:
                touch_device(conn, device_id)
                owner = set_command_status(conn, command_id, device_id, status, detail)
                if owner is not None and status in ("applied", "failed"):
                    audit(conn, owner, f"command_{status}", f"{command_id} {detail}".strip(),
                          ip=client_ip(ws))  # IP của máy con
    except WebSocketDisconnect:
        pass
    finally:
        connections.remove(device_id, ws)

### WebSocket cho agent - End

### Bố mẹ ra lệnh khẩn

from typing import Literal


class CommandIn(BaseModel):
    type: Literal["lock_now", "add_time"]
    minutes: int | None = Field(default=None, ge=1, le=240)


@app.post("/devices/{device_id}/commands")
async def send_device_command(device_id: str, c: CommandIn, request: Request):
    user = current_user(request)
    if c.type == "add_time" and c.minutes is None:
        raise HTTPException(status_code=422, detail="add_time cần 'minutes' từ 1 đến 240")

    with db() as conn:
        # Chỉ chủ của máy mới ra lệnh được (chống IDOR)
        dev = conn.execute(
            "SELECT device_id FROM devices WHERE device_id = ? AND owner_id = ?",
            (device_id, user["id"]),
        ).fetchone()
        if dev is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy thiết bị")
        row = create_command(
            conn, user["id"], device_id, c.type,
            c.minutes if c.type == "add_time" else None,
        )
        audit(conn, user["id"], "command_created", f"{row['command_id']} {c.type} {device_id}",
              ip=client_ip(request))

    # Máy đang nối thì gửi ngay; không thì lệnh nằm chờ trong sổ
    delivered = False
    ws = connections.get(device_id)
    if ws is not None:
        try:
            await send_command(ws, row)
            delivered = True
        except Exception:
            connections.remove(device_id, ws)

    return {
        "command_id": row["command_id"],
        "status": "sent" if delivered else "pending",
        "online": delivered,
    }

### Bố mẹ ra lệnh khẩn - End

### Hạn lưu trữ 90 ngày

import asyncio
from contextlib import asynccontextmanager

RETENTION_DAYS = 90
PURGE_EVERY_SEC = 6 * 3600


def purge_old_data(conn, now=None):
    """Xóa dữ liệu quá 90 ngày và những thứ đã hết hạn. Trả về số dòng đã xóa mỗi bảng."""
    now = time.time() if now is None else now
    cutoff = now - RETENTION_DAYS * 86400
    cutoff_day = time.strftime("%Y-%m-%d", time.gmtime(cutoff))

    def run(sql, args):
        return conn.execute(sql, args).rowcount

    return {
        # ts dạng ISO 'YYYY-MM-DD...': so 10 ký tự đầu (ngày) là đủ
        "events": run("DELETE FROM events WHERE substr(ts, 1, 10) < ?", (cutoff_day,)),
        "audit_log": run("DELETE FROM audit_log WHERE substr(ts, 1, 10) < ?", (cutoff_day,)),
        "usage_daily": run("DELETE FROM usage_daily WHERE day < ?", (cutoff_day,)),
        "commands": run("DELETE FROM commands WHERE updated_at < ?", (cutoff,)),
        "sessions": run("DELETE FROM sessions WHERE expires_at < ?", (now,)),
        "pairing_codes": run("DELETE FROM pairing_codes WHERE expires_at < ?", (now,)),
        "device_tokens": run("DELETE FROM device_tokens WHERE expires_at < ? OR revoked = 1", (now,)),
        "login_attempts": run("DELETE FROM login_attempts WHERE ts < ?", (now - IP_WINDOW,)),
    }


async def purge_loop():
    while True:
        try:
            with db() as conn:
                counts = purge_old_data(conn)
            if any(counts.values()):
                print("Dọn dữ liệu quá hạn:", counts)
        except Exception as e:
            print("Lỗi khi dọn dữ liệu:", e)
        await asyncio.sleep(PURGE_EVERY_SEC)


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(purge_loop())  # chạy ngay khi bật server, rồi mỗi 6 tiếng
    yield
    task.cancel()


app.router.lifespan_context = lifespan

### Hạn lưu trữ 90 ngày - End

### Báo cáo cho bố mẹ

import csv
import io
from datetime import datetime, timedelta, timezone as dt_timezone

REPORT_TZ = dt_timezone(timedelta(hours=7))  # giờ Việt Nam
TZ_SHIFT = "+7 hours"                         # cùng độ lệch, viết theo kiểu SQLite


def report_scope(conn, user_id, device_id):
    """Điều kiện SQL: chỉ máy của bố mẹ này (hoặc đúng một máy của họ)."""
    if device_id is None:
        return "device_id IN (SELECT device_id FROM devices WHERE owner_id = ?)", (user_id,)
    owned = conn.execute(
        "SELECT 1 FROM devices WHERE device_id = ? AND owner_id = ?", (device_id, user_id)
    ).fetchone()
    if owned is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy thiết bị")
    return "device_id = ?", (device_id,)


def report_days(days):
    """Danh sách ngày (giờ VN), cũ nhất trước, kết thúc là hôm nay."""
    today = datetime.now(REPORT_TZ).date()
    return [(today - timedelta(days=i)).isoformat() for i in range(days - 1, -1, -1)]


def minutes(sec):
    return round((sec or 0) / 60, 1)


def minutes_per_day(conn, scope, args, day_list):
    """Số giây dùng máy mỗi ngày, lấy từ bộ đếm quota của agent (usage_daily).

    Agent bản cũ chưa gửi used_sec thì tạm cộng duration_sec của app_stop; số này chỉ gần đúng vì
    nhiều ứng dụng mở cùng lúc bị cộng chồng. Trường usage_source cho biết đang dùng nguồn nào.
    """
    rows = conn.execute(
        f"SELECT day, SUM(used_sec) AS sec FROM usage_daily WHERE {scope} AND day >= ? GROUP BY day",
        (*args, day_list[0])).fetchall()
    if rows:
        return {r["day"]: r["sec"] for r in rows}, "used_sec"
    rows = conn.execute(
        f"SELECT date(ts, '{TZ_SHIFT}') AS day, SUM(duration_sec) AS sec FROM events "
        f"WHERE {scope} AND date(ts, '{TZ_SHIFT}') >= ? AND type = 'app_stop' GROUP BY day",
        (*args, day_list[0])).fetchall()
    return {r["day"]: r["sec"] for r in rows}, "app_stop"


from phan_loai import group_label  # noqa: E402


@app.get("/reports/summary")
def report_summary(request: Request, days: int = Query(7, ge=1, le=90),
                   device_id: str | None = None):
    user = current_user(request)
    day_list = report_days(days)
    with db() as conn:
        scope, args = report_scope(conn, user["id"], device_id)
        where = f"{scope} AND date(ts, '{TZ_SHIFT}') >= ?"
        a = (*args, day_list[0])

        per_day, source = minutes_per_day(conn, scope, args, day_list)
        top_apps = conn.execute(
            f"SELECT subject, SUM(duration_sec) AS sec FROM events "
            f"WHERE {where} AND type = 'app_stop' "
            f"GROUP BY subject ORDER BY sec DESC, subject LIMIT 10", a
        ).fetchall()
        top_domains = conn.execute(
            f"SELECT subject, COUNT(*) AS n FROM events "
            f"WHERE {where} AND type = 'domain_query' "
            f"GROUP BY subject ORDER BY n DESC, subject LIMIT 10", a
        ).fetchall()
        blocked = {
            r["type"]: r["n"]
            for r in conn.execute(
                f"SELECT type, COUNT(*) AS n FROM events "
                f"WHERE {where} AND type IN ('blocked_app', 'blocked_domain') GROUP BY type", a)
        }
        requests_ = conn.execute(
            f"SELECT ts, device_id, subject FROM events "
            f"WHERE {where} AND type = 'unlock_request' ORDER BY ts DESC LIMIT 50", a
        ).fetchall()

    weeks = {}
    for d in day_list:
        week = datetime.fromisoformat(d).strftime("%Y-W%W")
        weeks[week] = weeks.get(week, 0) + per_day.get(d, 0)
    return {
        "usage_source": source,
        "days": [{"date": d, "minutes": minutes(per_day.get(d))} for d in day_list],
        "weeks": [{"week": w, "minutes": minutes(sec)} for w, sec in weeks.items()],
        "top_apps": [{"subject": r["subject"], "minutes": minutes(r["sec"])} for r in top_apps],
        "top_domains": [{"subject": r["subject"], "count": r["n"], "group": group_label(r["subject"])}
                        for r in top_domains],
        "blocked": {
            "apps": blocked.get("blocked_app", 0),
            "domains": blocked.get("blocked_domain", 0),
            "total": sum(blocked.values()),
        },
        "requests": [dict(r) for r in requests_],
    }


def csv_safe(value):
    """Chặn chèn công thức vào Excel: ô bắt đầu bằng = + - @ thì thêm dấu ' phía trước."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@"):
        return "'" + value
    return value


@app.get("/reports/export.csv")
def report_csv(request: Request, days: int = Query(7, ge=1, le=90),
               device_id: str | None = None):
    user = current_user(request)
    start = report_days(days)[0]
    cols = ("ts", "device_id", "child_id", "type", "subject", "duration_sec", "policy_id")
    with db() as conn:
        scope, args = report_scope(conn, user["id"], device_id)
        rows = conn.execute(
            f"SELECT {', '.join(cols)} FROM events "
            f"WHERE {scope} AND date(ts, '{TZ_SHIFT}') >= ? ORDER BY ts",
            (*args, start),
        ).fetchall()
        audit(conn, user["id"], "report_exported", f"days={days}, rows={len(rows)}",
              ip=client_ip(request))

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(cols)
    for r in rows:
        writer.writerow([csv_safe(r[c]) for c in cols])
    name = f"beduyai-bao-cao-{start}-{days}-ngay.csv"
    return Response(
        content="\ufeff" + buf.getvalue(),  # BOM để Excel đọc đúng tiếng Việt
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )

### Báo cáo cho bố mẹ - End

### Chống CSRF

from fastapi.responses import JSONResponse

try:
    with db() as conn:
        conn.execute("ALTER TABLE sessions ADD COLUMN csrf TEXT")
except sqlite3.OperationalError:
    pass  # cột đã có

CSRF_EXEMPT = {"/login", "/register"}       # chưa có phiên thì chưa có mã
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@app.middleware("http")
async def csrf_guard(request: Request, call_next):
    if request.method in WRITE_METHODS and request.url.path not in CSRF_EXEMPT:
        session = request.cookies.get("session")
        if session:  # chỉ yêu cầu dùng cookie mới cần (agent dùng token thì không)
            with db() as conn:
                row = conn.execute(
                    "SELECT csrf FROM sessions WHERE token = ?", (session,)
                ).fetchone()
            if row is not None:
                sent = request.headers.get("x-csrf-token", "")
                if not row["csrf"] or not hmac.compare_digest(sent, row["csrf"]):
                    return JSONResponse(status_code=403,
                                        content={"detail": "Thiếu hoặc sai mã CSRF"})
    return await call_next(request)

### Chống CSRF - End

### Tài khoản của trẻ (child-view)

class ChildAccountIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=10, max_length=128)


@app.post("/child-accounts")
def create_child_account(c: ChildAccountIn, request: Request):
    parent = current_user(request)
    try:
        with db() as conn:
            cur = conn.execute(
                "INSERT INTO users (email, password_hash, role, parent_id) VALUES (?, ?, 'child', ?)",
                (c.email, ph.hash(c.password), parent["id"]),
            )
            audit(conn, parent["id"], "child_account_created", c.email, ip=client_ip(request))
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Email đã tồn tại")
    return {"id": cur.lastrowid, "email": c.email, "role": "child"}


@app.get("/child-accounts")
def list_child_accounts(request: Request):
    parent = current_user(request)
    with db() as conn:
        rows = conn.execute(
            "SELECT id, email FROM users WHERE role = 'child' AND parent_id = ? ORDER BY id",
            (parent["id"],),
        ).fetchall()
    return [dict(r) for r in rows]


@app.delete("/child-accounts/{child_id}")
def delete_child_account(child_id: int, request: Request):
    parent = current_user(request)
    with db() as conn:
        row = conn.execute(
            "SELECT email FROM users WHERE id = ? AND role = 'child' AND parent_id = ?",
            (child_id, parent["id"]),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản của trẻ")
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (child_id,))
        conn.execute("DELETE FROM users WHERE id = ?", (child_id,))
        conn.execute("UPDATE devices SET child_id = NULL WHERE child_id = ?", (child_id,))
        audit(conn, parent["id"], "child_account_removed", row["email"], ip=client_ip(request))
    return {"deleted": child_id}


class DeviceChildIn(BaseModel):
    child_id: int | None  # id trong /child-accounts; null = máy dùng chung


@app.put("/devices/{device_id}/child")
def set_device_child(device_id: str, d: DeviceChildIn, request: Request):
    """Gắn máy với một bé. Nhờ vậy dữ liệu theo đúng mô hình 1 phụ huynh : n trẻ : m thiết bị."""
    parent = current_user(request)
    with db() as conn:
        # Tên bé đang gắn với máy, để nhật ký có cả giá trị cũ và mới
        old = conn.execute(
            "SELECT u.email FROM devices d LEFT JOIN users u ON u.id = d.child_id "
            "WHERE d.device_id = ? AND d.owner_id = ?", (device_id, parent["id"]),
        ).fetchone()
        old_email = (old["email"] if old else None) or "dùng chung"
        email = "dùng chung"
        if d.child_id is not None:
            child = conn.execute(
                "SELECT email FROM users WHERE id = ? AND role = 'child' AND parent_id = ?",
                (d.child_id, parent["id"]),
            ).fetchone()
            if child is None:
                raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản của trẻ")
            email = child["email"]
        cur = conn.execute(
            "UPDATE devices SET child_id = ? WHERE device_id = ? AND owner_id = ?",
            (d.child_id, device_id, parent["id"]),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Không tìm thấy thiết bị")
        audit(conn, parent["id"], "device_child_set", f"{device_id}: {old_email} -> {email}",
              ip=client_ip(request),
              old_value=json.dumps({"child": old_email}, ensure_ascii=False),
              new_value=json.dumps({"child": email}, ensure_ascii=False))
    return {"device_id": device_id, "child_id": d.child_id}


def child_scope(child):
    """Trẻ chỉ thấy máy gắn với mình và máy dùng chung (chưa gắn với bé nào), không thấy máy của anh chị em."""
    return ("device_id IN (SELECT device_id FROM devices WHERE owner_id = ? "
            "AND (child_id = ? OR child_id IS NULL))", (child["parent_id"], child["id"]))


# Việc riêng của bố mẹ (đăng nhập, đăng ký) không hiện cho trẻ
CHILD_HIDDEN_ACTIONS = ("login", "login_failed", "login_locked", "registered")


@app.get("/child/today")
def child_today(request: Request):
    """Màn hình 'Hôm nay em đã dùng gì': chỉ tính hôm nay (giờ VN), dạng dữ liệu theo web của Duy."""
    child = child_user(request)
    parent_id = child["parent_id"]
    today = report_days(1)[0]
    with db() as conn:
        scope, args = child_scope(child)
        where = f"{scope} AND date(ts, '{TZ_SHIFT}') = ?"
        a = (*args, today)
        apps = conn.execute(
            f"SELECT subject, SUM(duration_sec) AS sec, COUNT(*) AS n FROM events "
            f"WHERE {where} AND type = 'app_stop' "
            f"GROUP BY subject ORDER BY sec DESC, n DESC, subject LIMIT 5", a).fetchall()
        blocked_count = conn.execute(
            f"SELECT COUNT(*) AS n FROM events WHERE {where} "
            f"AND type IN ('blocked_app', 'blocked_domain')", a).fetchone()["n"]
        blocked = conn.execute(
            f"SELECT ts, type, subject FROM events WHERE {where} "
            f"AND type IN ('blocked_app', 'blocked_domain') ORDER BY ts DESC LIMIT 10", a).fetchall()
        requests_ = conn.execute(
            f"SELECT ts, type, subject FROM events WHERE {where} "
            f"AND type IN ('unlock_request', 'override_granted') ORDER BY ts DESC LIMIT 10", a).fetchall()
        used = conn.execute(
            f"SELECT SUM(used_sec) AS sec FROM usage_daily WHERE {scope} AND day = ?", a).fetchone()["sec"]
        bonus = conn.execute(  # giờ bố mẹ cộng thêm hôm nay
            f"SELECT SUM(duration_sec) AS sec FROM events WHERE {where} "
            f"AND type = 'override_granted'", a).fetchone()["sec"] or 0
        policy = load_policy(conn, parent_id)
    weekend = datetime.now(REPORT_TZ).weekday() >= 5
    limit = policy["weekend_limit_minutes"] if weekend else policy["daily_limit_minutes"]
    return {
        "date": today,
        "limit_minutes": limit + bonus // 60,
        "bonus_minutes": bonus // 60,
        "used_minutes": None if used is None else minutes(used),  # None: agent chưa gửi used_sec
        "apps": [{"name": r["subject"], "subject": r["subject"],
                  "minutes": minutes(r["sec"]), "count": r["n"]} for r in apps],
        "blocked_count": blocked_count,
        "blocked": [dict(r) for r in blocked],
        "requests": [dict(r) for r in requests_],
    }


@app.get("/child/audit")
def child_audit(request: Request):
    """Nguyên tắc NT5: trẻ được xem bố mẹ đã thay đổi gì, lúc nào."""
    child = child_user(request)
    with db() as conn:
        rows = conn.execute(
            "SELECT ts, action, detail, old_value, new_value FROM audit_log WHERE user_id = ? "
            "AND action NOT IN (?, ?, ?, ?) ORDER BY id DESC LIMIT 50",
            (child["parent_id"], *CHILD_HIDDEN_ACTIONS),
        ).fetchall()
    return [{**dict(r), "old_value": decrypt_field(r["old_value"], "old_value"),
             "new_value": decrypt_field(r["new_value"], "new_value")} for r in rows]

### Tài khoản của trẻ - End

### Quản trị máy chủ (admin): chỉ xem số tổng, KHÔNG xem được dữ liệu của gia đình nào

@app.get("/admin/overview")
def admin_overview(request: Request):
    admin_user(request)
    now = time.time()
    with db() as conn:
        def count(sql, *args):
            return conn.execute(sql, args).fetchone()[0]
        return {
            "parents": count("SELECT COUNT(*) FROM users WHERE role = 'parent'"),
            "children": count("SELECT COUNT(*) FROM users WHERE role = 'child'"),
            "devices": count("SELECT COUNT(*) FROM devices"),
            "devices_online": count("SELECT COUNT(*) FROM devices WHERE last_seen > ?", now - 90),
            "events": count("SELECT COUNT(*) FROM events"),
            "commands_waiting": count("SELECT COUNT(*) FROM commands WHERE status IN ('pending', 'sent')"),
            "accounts_locked": count("SELECT COUNT(*) FROM login_failures WHERE locked_until > ?", now),
            "retention_days": RETENTION_DAYS,
        }

### Quản trị máy chủ - End
