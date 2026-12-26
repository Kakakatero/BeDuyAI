"""5 kịch bản tích hợp: chạy máy chủ uvicorn THẬT trong tiến trình riêng, gọi qua mạng (127.0.0.1).

Khác test_server.py (gọi thẳng vào app, không qua mạng), ở đây có đủ TCP, HTTP, WebSocket và TLS.
Chạy riêng: pytest tests/test_tich_hop.py -v
"""

import datetime as dt
import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import socket
import ssl
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from websockets.sync.client import connect

SERVER_DIR = Path(__file__).resolve().parent.parent / "server"
KEY = secrets.token_hex(32)


class Server:
    """Máy chủ thật: bật, tắt, bật lại trên cùng cổng và cùng cơ sở dữ liệu."""

    def __init__(self, tmp, cert=None, key=None):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.tmp, self.cert, self.key = tmp, cert, key
        self.url = f"{'https' if cert else 'http'}://127.0.0.1:{self.port}"
        self.proc = None

    def start(self, verify=True):
        env = {**os.environ, "BEDUYAI_DB": str(self.tmp / "server.db"), "BEDUYAI_POLICY_KEY": KEY,
               "BEDUYAI_DATA_KEY": "44" * 32, "BEDUYAI_COOKIE_SECURE": "1" if self.cert else "0",
               "PYTHONIOENCODING": "utf-8"}
        cmd = [sys.executable, "-m", "uvicorn", "main:app", "--app-dir", str(SERVER_DIR), "--port", str(self.port)]
        if self.cert:
            cmd += ["--ssl-certfile", str(self.cert), "--ssl-keyfile", str(self.key)]
        with open(self.tmp / "server.log", "ab") as log:
            self.proc = subprocess.Popen(cmd, env=env, stdout=log, stderr=subprocess.STDOUT)
        end = time.time() + 20
        while time.time() < end:
            try:
                httpx.get(self.url + "/health", verify=verify, timeout=1)
                return self
            except httpx.HTTPError:
                time.sleep(0.1)
        raise AssertionError((self.tmp / "server.log").read_text(encoding="utf-8"))

    def stop(self):
        if self.proc:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:  # uvicorn còn chờ kết nối giữ sẵn (keep-alive) đóng
                self.proc.kill()
                self.proc.wait()
            self.proc = None


@pytest.fixture
def server(tmp_path):
    s = Server(tmp_path).start()
    yield s
    s.stop()


def parent_login(url, email="ph@test.com", verify=True):
    c = httpx.Client(base_url=url, verify=verify, timeout=10)
    body = {"email": email, "password": "matkhau-ph-123"}
    assert c.post("/register", json=body).status_code == 200
    assert c.post("/login", json=body).status_code == 200
    c.headers["X-CSRF-Token"] = c.cookies["csrf_token"]
    return c


class FakeAgent:
    """Làm đúng những gì agent trên Windows làm với máy chủ."""

    def __init__(self, url, code, device_id, ssl_ctx=None):
        self.url, self.device_id, self.ssl = url, device_id, ssl_ctx
        self.http = httpx.Client(base_url=url, verify=ssl_ctx or True, timeout=10)
        r = self.http.post("/enroll", json={"code": code, "device_id": device_id})
        assert r.status_code == 200, r.text
        self.auth = {"Authorization": "Bearer " + r.json()["access_token"]}
        self.http.headers.update(self.auth)

    def heartbeat(self, **params):
        return self.http.get("/agent/policy", params={"device_id": self.device_id, **params})

    def send(self, *events):
        return self.http.post("/agent/events", json={"device_id": self.device_id, "events": [
            {"event_id": eid, "ts": ts, "device_id": self.device_id, "type": etype, "subject": subject,
             "duration_sec": dur, "policy_id": "1"} for eid, ts, etype, subject, dur in events]})

    def ws(self):
        return connect(self.url.replace("http", "ws", 1) + f"/ws/agent?device_id={self.device_id}",
                       additional_headers=self.auth, ssl=self.ssl)


def signed_ok(obj, signature):
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hmac.compare_digest(hmac.new(KEY.encode(), raw, hashlib.sha256).hexdigest(), signature)


def now_iso(shift=0):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + shift))


def pair(parent, url, device_id, ssl_ctx=None):
    return FakeAgent(url, parent.post("/pairing-codes").json()["code"], device_id, ssl_ctx)


def wait_online(parent, device_id):
    """Chờ máy chủ ghi nhận đường WebSocket: lệnh trả về 'sent' nghĩa là đã nối."""
    end = time.time() + 5
    while time.time() < end:
        if parent.get("/devices").json()[0]["online"]:
            time.sleep(0.2)
            return
        time.sleep(0.05)


def test_kich_ban_1_ghep_doi_dat_luat_gui_su_kien_xem_bao_cao(server):
    """Bố mẹ tạo mã → agent ghép đôi → nhận luật có chữ ký → gửi sự kiện → bố mẹ và trẻ xem báo cáo."""
    parent = parent_login(server.url)
    agent = pair(parent, server.url, "pc-1")
    parent.put("/policy", json={"daily_limit_minutes": 75, "weekend_limit_minutes": 75, "blocked_domains": ["game.test"]})
    body = agent.heartbeat().json()
    assert signed_ok(body["policy"], body["signature"])
    assert body["policy"]["quota_minutes"]["weekday"] == 75
    assert not signed_ok({**body["policy"], "quota_minutes": {"weekday": 999, "weekend": 999}}, body["signature"])

    today = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=7)).date().isoformat()
    agent.heartbeat(applied_version=1, used_sec=1500, usage_day=today)
    events = [("a", now_iso(), "app_stop", "word.exe", 900), ("b", now_iso(), "blocked_domain", "game.test", 0)]
    assert agent.send(*events).json()["stored"] == 2
    assert agent.send(*events).json()["duplicate"] == 2  # mạng chập chờn, gửi lại: không đếm hai lần

    report = parent.get("/reports/summary").json()
    assert report["days"][-1]["minutes"] == 25.0
    assert report["blocked"]["total"] == 1
    assert parent.get("/devices").json()[0]["applied_version"] == 1

    parent.post("/child-accounts", json={"email": "be@test.com", "password": "matkhau-be-123"})
    child = httpx.Client(base_url=server.url)
    child.post("/login", json={"email": "be@test.com", "password": "matkhau-be-123"})
    today_view = child.get("/child/today").json()
    assert (today_view["used_minutes"], today_view["limit_minutes"]) == (25.0, 75)
    assert "policy_updated" in [a["action"] for a in child.get("/child/audit").json()]


def test_kich_ban_2_khoa_ngay_toi_may_tre_duoi_5_giay(server):
    """Bố mẹ bấm 'Khóa ngay' → lệnh có chữ ký tới agent qua WebSocket, đề yêu cầu dưới 5 giây."""
    parent = parent_login(server.url)
    agent = pair(parent, server.url, "pc-2")
    with agent.ws() as ws:
        wait_online(parent, "pc-2")
        start = time.perf_counter()
        r = parent.post("/devices/pc-2/commands", json={"type": "lock_now"}).json()
        msg = json.loads(ws.recv(timeout=5))
        assert time.perf_counter() - start < 5
        assert r["status"] == "sent"
        assert msg["command"] == {"command_id": r["command_id"], "type": "lock_now"}
        assert signed_ok(msg["command"], msg["signature"])
        ws.send(json.dumps({"command_id": r["command_id"], "status": "applied", "detail": "đã khóa máy"}))
        time.sleep(0.5)
    assert "command_applied" in [a["action"] for a in parent.get("/audit").json()]


def test_kich_ban_3_mat_mang_va_may_chu_khoi_dong_lai(server):
    """Máy trẻ mất mạng, bố mẹ cộng giờ, máy chủ còn bị tắt rồi bật lại → nối lại vẫn nhận đúng lệnh, một lần."""
    parent = parent_login(server.url)
    agent = pair(parent, server.url, "pc-3")
    r = parent.post("/devices/pc-3/commands", json={"type": "add_time", "minutes": 15}).json()
    assert r["status"] == "pending"
    server.stop()
    with pytest.raises(httpx.HTTPError):
        agent.heartbeat()
    server.start()
    with agent.ws() as ws:  # token cũ vẫn dùng được, không phải ghép đôi lại
        msg = json.loads(ws.recv(timeout=5))
        assert msg["command"] == {"command_id": r["command_id"], "type": "add_time", "minutes": 15}
        ws.send(json.dumps({"command_id": r["command_id"], "status": "applied"}))
        time.sleep(0.5)
    with agent.ws() as ws:
        with pytest.raises(TimeoutError):
            ws.recv(timeout=1)  # đã 'applied' thì không gửi lại


def test_kich_ban_4_xoa_du_lieu_cua_con_o_ca_hai_noi(server):
    """'Xóa dữ liệu của con' → xóa trên máy chủ, agent nhận wipe_data, sự kiện cũ gửi muộn không sống lại."""
    parent = parent_login(server.url)
    agent = pair(parent, server.url, "pc-4")
    agent.send(("cu-1", now_iso(-60), "app_start", "game.exe", 0))
    r = parent.delete("/events").json()
    assert (r["deleted"], r["agents_pending"]) == (1, ["pc-4"])
    late = agent.send(("cu-2", now_iso(-60), "app_start", "game.exe", 0)).json()
    assert (late["stored"], late["dropped"]) == (0, 1)
    with agent.ws() as ws:
        msg = json.loads(ws.recv(timeout=5))
        assert msg["command"]["type"] == "wipe_data" and signed_ok(msg["command"], msg["signature"])
        ws.send(json.dumps({"command_id": msg["command"]["command_id"], "status": "applied"}))
        time.sleep(0.5)
    assert parent.get("/events").json() == []
    assert agent.send(("moi-1", now_iso(), "app_start", "word.exe", 0)).json()["stored"] == 1


def make_ca(name):
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    now = dt.datetime.now(dt.timezone.utc)
    ca = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
          .serial_number(x509.random_serial_number())
          .not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=2))
          .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
          .add_extension(x509.KeyUsage(False, False, False, False, False, True, True, False, False), critical=True)
          .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
          .sign(key, hashes.SHA256()))
    return key, ca


def make_server_cert(tmp, ca_key, ca):
    key = ec.generate_private_key(ec.SECP256R1())
    now = dt.datetime.now(dt.timezone.utc)
    cert = (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "beduyai-test")]))
            .issuer_name(ca.subject).public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=2))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), False)
            .sign(ca_key, hashes.SHA256()))
    pem = serialization.Encoding.PEM
    (tmp / "server.crt").write_bytes(cert.public_bytes(pem))
    (tmp / "server.key").write_bytes(key.private_bytes(
        pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return tmp / "server.crt", tmp / "server.key"


def trust(ca):
    return ssl.create_default_context(cadata=ca.public_bytes(serialization.Encoding.PEM).decode())


@pytest.mark.filterwarnings("ignore:ssl.TLSVersion.TLSv1_1")
def test_kich_ban_5_https_wss_chi_tin_ca_cua_nhom(tmp_path):
    """Toàn bộ chạy qua https/wss; client chỉ tin CA lạ thì từ chối máy chủ; TLS 1.1 bị máy chủ từ chối."""
    ca_key, ca = make_ca("BeDuyAI Test CA")
    _, other_ca = make_ca("CA la")
    group = trust(ca)
    server = Server(tmp_path, *make_server_cert(tmp_path, ca_key, ca)).start(verify=group)
    try:
        parent = parent_login(server.url, verify=group)
        agent = pair(parent, server.url, "pc-5", group)
        with agent.ws() as ws:
            wait_online(parent, "pc-5")
            parent.post("/devices/pc-5/commands", json={"type": "lock_now"})
            assert json.loads(ws.recv(timeout=5))["command"]["type"] == "lock_now"

        with pytest.raises(httpx.ConnectError, match="CERTIFICATE_VERIFY_FAILED"):
            httpx.get(server.url + "/health", verify=trust(other_ca))

        old = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        old.check_hostname, old.verify_mode = False, ssl.CERT_NONE
        old.set_ciphers("DEFAULT:@SECLEVEL=0")
        old.minimum_version = old.maximum_version = ssl.TLSVersion.TLSv1_1
        with socket.create_connection(("127.0.0.1", server.port), timeout=5) as tcp:
            with pytest.raises((ssl.SSLError, ConnectionError)) as refused:
                old.wrap_socket(tcp)
        # Lỗi phải do máy chủ từ chối, không phải do máy này không biết nói TLS 1.1
        assert "NO_PROTOCOLS_AVAILABLE" not in str(refused.value)
    finally:
        server.stop()
