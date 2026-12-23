"""Đo M4 (độ trễ lệnh khẩn, độ trễ policy, wipe_data) và M5 (chịu lỗi) với server THẬT của nhóm, chạy trên máy này.

Liên quan OSI (mọi gói đi qua loopback 127.0.0.1, tầng 3, không ra card mạng):
  Bố mẹ (script) --HTTP POST /devices/{id}/commands--> server            (tầng 7, trên TCP tầng 4)
  server --WebSocket (1 kết nối TCP luôn mở)--> agent: lock_now / add_time / wipe_data có chữ ký HMAC
  agent --HTTP GET /agent/policy mỗi 60 giây--> server: nhận policy mới (heartbeat)
  Script hỏi trạng thái agent qua API nội bộ http://127.0.0.1:<cổng>/status, giống Tray UI.
Giao thức: HTTP và WebSocket trên TCP (http://, chưa có TLS vì chứng chỉ server nằm trên máy Trình).

Cách đo (ghi vào báo cáo):
  - Script tự chạy server của Trình (thư mục truyền vào) với CSDL tạm và khóa ký ngẫu nhiên tạo riêng cho lần đo,
    rồi chạy agent thật (Agent.run, cấu hình thật: heartbeat 60 giây) trong tiến trình riêng, ghép đôi bằng mã
    như bố mẹ làm trên web. Agent dùng DNS proxy / API ở cổng trống, dữ liệu ở thư mục tạm (xóa khi xong).
  - Lệnh khẩn: bấm giờ từ lúc gửi POST lệnh tới lúc agent báo trạng thái mới (lock_now: "locked";
    add_time: hết "locked"). Gồm cả mạng + server + agent áp dụng (agent đổi trạng thái ở nhịp đếm giờ 1 giây).
  - Policy: đổi quota bằng PUT /policy, bấm giờ tới lúc agent báo policy_version mới (chờ heartbeat kế tiếp).
    Trước mỗi lần đổi chờ ngẫu nhiên 0-60 giây, để thời điểm bấm lưu rơi ngẫu nhiên trong chu kỳ heartbeat.
  - wipe_data: DELETE /events (nút "Xóa dữ liệu của con"), bấm giờ tới lúc agent báo đã xóa.
  - M5 (1) tắt server 20 giây rồi bật lại: đo thời gian agent nối lại WebSocket, và sự kiện sinh ra lúc mất server
    (trẻ bấm "Xin thêm giờ") lên server sau bao lâu, đúng 1 lần hay không.
    M5 (2) tắt agent đột ngột, bố mẹ bấm "Khóa ngay" lúc agent tắt, rồi bật lại agent: đo tới lúc máy khóa.
Chạy: cd agent && python measure_with_server.py D:\\BeDuyAI\\main-check [số lần mỗi phép đo, mặc định 30]
      (khoảng 35 phút, phần lớn là chờ heartbeat 60 giây khi đo policy)
Kết quả: docs/measurements/m4m5_server_<ngày giờ>.csv (từng mẫu) và .txt (điều kiện đo + bảng tổng hợp).
"""

import csv
import logging
import os
import platform
import random
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import httpx
import psutil

from measure_dns import OUT_DIR
from measure_resources import free_port, percentile

OUTAGE_SEC = 20


def kill_tree(proc):
    """Tắt đột ngột 1 tiến trình và các tiến trình con (python.exe của venv chỉ là trình khởi chạy)."""
    try:
        for child in psutil.Process(proc.pid).children(recursive=True):
            child.kill()
    except psutil.NoSuchProcess:
        pass
    proc.kill()
    proc.wait()


def wait_for(check, timeout, interval=0.02):
    """Gọi check() tới khi trả về giá trị đúng; lỗi (server/agent chưa lên) coi như chưa xong. Hết giờ -> None."""
    end = time.perf_counter() + timeout
    while time.perf_counter() < end:
        try:
            result = check()
            if result:
                return result
        except (httpx.HTTPError, OSError, KeyError, ValueError):
            pass
        time.sleep(interval)
    return None


def measure(action, check, timeout, interval=0.02):
    """Bấm giờ: làm action() rồi chờ check() đúng. Trả về số mili-giây, hoặc None nếu quá timeout giây."""
    start = time.perf_counter()
    action()
    return None if wait_for(check, timeout, interval) is None else (time.perf_counter() - start) * 1000


def run_agent(server_url, device_id, code, dns_port, api_port):
    """Tiến trình con: agent thật trỏ tới server của lần đo. code = "-" nghĩa là đã ghép đôi từ trước."""
    from agent_service import Agent
    from websocket_client import ws_url
    data_dir = Path(os.environ["BEDUYAI_DATA_DIR"])
    data_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(data_dir / "measure_agent.log", encoding="utf-8")])
    agent = Agent()
    agent.config.update(device_id=device_id, local_api_port=api_port)
    agent.dns.port = dns_port
    agent.link.server_url, agent.link.device_id = server_url, device_id
    agent.ws.url = ws_url(server_url, device_id)
    if code != "-":
        agent.link.enroll(code)
    agent.run()


def main():
    server_dir = Path(sys.argv[1])
    samples = int(sys.argv[2]) if len(sys.argv) > 2 else 30
    tmp = Path(tempfile.mkdtemp(prefix="beduyai-m4m5-"))
    port, api_port = free_port(socket.SOCK_STREAM), free_port(socket.SOCK_STREAM)
    dns_port = free_port(socket.SOCK_DGRAM)
    base = f"http://127.0.0.1:{port}"
    env = {**os.environ, "BEDUYAI_POLICY_KEY": secrets.token_hex(32),  # khóa ký chỉ dùng cho lần đo này
           "BEDUYAI_DB": str(tmp / "server.db"), "BEDUYAI_DATA_DIR": str(tmp / "agent"),
           "PYTHONIOENCODING": "utf-8"}  # server in tiếng Việt ra cửa sổ: thiếu dòng này thì lỗi mã cp1252
    device = "win-m4-" + secrets.token_hex(3)
    rows = []

    def record(kind, i, ms, note=""):
        rows.append({"ts_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), "kind": kind,
                     "i": i, "latency_ms": None if ms is None else round(ms, 1), "note": note})
        print(f"{kind:<26}{i:>3}  {'MẤT' if ms is None else f'{ms:,.0f} ms':>12}  {note}", flush=True)

    def start_server():
        log = open(tmp / "server.log", "ab")
        proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app", "--app-dir", str(server_dir),
                                 "--port", str(port)], env=env, cwd=tmp, stdout=log, stderr=subprocess.STDOUT)
        log.close()
        return proc

    def start_agent(code):
        return subprocess.Popen([sys.executable, __file__, "--agent", base, device, code, str(dns_port), str(api_port)],
                                env=env, cwd=tmp)

    def server_count(event_type):
        """Đọc thẳng CSDL tạm của server: GET /events chỉ trả 20 sự kiện mới nhất."""
        with closing(sqlite3.connect(tmp / "server.db")) as db:
            return db.execute("SELECT COUNT(*) FROM events WHERE device_id = ? AND type = ?",
                              (device, event_type)).fetchone()[0]

    def status():
        token =(tmp / "agent" / "local_token").read_text("utf-8").strip()
        return httpx.get(f"http://127.0.0.1:{api_port}/status", params={"idle": 0},
                         headers={"X-Agent-Token": token}, timeout=2).json()

    # Không giữ kết nối cũ (keep-alive): server bị tắt/bật giữa chừng thì kết nối cũ đã chết
    parent = httpx.Client(base_url=base, timeout=10, limits=httpx.Limits(max_keepalive_connections=0))

    def command(kind, minutes=None):
        body = {"type": kind} if minutes is None else {"type": kind, "minutes": minutes}
        r = parent.post(f"/devices/{device}/commands", json=body)
        r.raise_for_status()
        return r.json()

    server = start_server()
    agent = None
    try:
        if not wait_for(lambda: httpx.get(base + "/health", timeout=2).status_code == 200, 30, 0.2):
            sys.exit(f"Server không chạy được, xem {tmp / 'server.log'}")
        email, password = f"m4-{secrets.token_hex(3)}@beduyai.local", secrets.token_urlsafe(16)
        parent.post("/register", json={"email": email, "password": password}).raise_for_status()
        parent.post("/login", json={"email": email, "password": password}).raise_for_status()
        parent.headers["X-CSRF-Token"] = parent.cookies.get("csrf_token", "")  # lệnh ghi từ web cần mã CSRF
        code = parent.post("/pairing-codes").json()["code"]
        agent = start_agent(code)
        if not wait_for(lambda: command("add_time", 1)["online"], 90, 1):  # chờ agent nối WebSocket
            sys.exit("Agent không nối được WebSocket tới server")
        time.sleep(2)  # để các lệnh add_time lúc chờ được áp dụng xong

        # ---------- M4: lệnh khẩn qua WebSocket ----------
        for i in range(1, samples + 1):
            sent = {}
            ms = measure(lambda: sent.update(command("lock_now")), lambda: status()["state"] == "locked", 10)
            record("lock_now", i, ms, sent.get("status", ""))
            ms = measure(lambda: sent.update(command("add_time", 1)), lambda: status()["state"] != "locked", 10)
            record("add_time", i, ms, sent.get("status", ""))

        # ---------- M4: policy qua heartbeat 60 giây ----------
        for i in range(1, samples + 1):
            # Bố mẹ bấm lưu vào lúc bất kỳ: không chờ thì lần nào cũng sửa ngay sau heartbeat -> luôn đo trường hợp tệ nhất
            time.sleep(random.uniform(0, 60))
            before = status()["policy_version"]
            ms = measure(lambda: parent.put("/policy", json={"daily_limit_minutes": 100 + i, "blocked_domains": []})
                         .raise_for_status(), lambda: status()["policy_version"] != before, 90, 0.2)
            record("policy", i, ms, f"v{status()['policy_version']}")

        # ---------- wipe_data: nút "Xóa dữ liệu của con" ----------
        notice_id = status()["notice"]["id"]
        reply = {}
        ms = measure(lambda: reply.update(parent.delete("/events").json()),
                     lambda: status()["notice"]["id"] != notice_id and "xóa" in status()["notice"]["text"], 10)
        applied = wait_for(lambda: "đã xóa" in parent.get("/audit").text, 5, 0.2)  # detail agent gửi về
        record("wipe_data", 1, ms, f"agents_notified={reply.get('agents_notified')}, nhật ký bố mẹ có kết quả xóa={bool(applied)}")

        # ---------- M5 (1): server tắt 20 giây ----------
        kill_tree(server)
        token = (tmp / "agent" / "local_token").read_text("utf-8").strip()
        httpx.post(f"http://127.0.0.1:{api_port}/unlock-request", headers={"X-Agent-Token": token}, timeout=2)
        time.sleep(OUTAGE_SEC)
        start = time.perf_counter()
        server = start_server()
        ms = wait_for(lambda: command("add_time", 1)["online"] and (time.perf_counter() - start) * 1000, 180, 1)
        record("m5_server_back_ws", 1, ms, f"server tắt {OUTAGE_SEC} giây; đo từ lúc bật lại tới khi lệnh tới agent ngay")
        found = wait_for(lambda: server_count("unlock_request"), 180, 1)
        elapsed = (time.perf_counter() - start) * 1000
        time.sleep(5)  # chờ thêm: nếu agent gửi lặp thì số dòng sẽ tăng
        record("m5_offline_event_synced", 1, elapsed if found else None,
               f"unlock_request sinh lúc mất server, trên server có {server_count('unlock_request')} dòng")

        # ---------- M5 (2): agent bị tắt đột ngột, bố mẹ khóa lúc agent tắt ----------
        kill_tree(agent)
        pending = command("lock_now")["status"]
        start = time.perf_counter()
        agent = start_agent("-")
        locked = wait_for(lambda: status()["state"] == "locked", 120, 0.1)
        record("m5_agent_restart_lock", 1, (time.perf_counter() - start) * 1000 if locked else None,
               f"lệnh lúc agent tắt: {pending}; đo từ lúc bật lại agent tới khi máy khóa")
    finally:
        if agent:
            kill_tree(agent)
        kill_tree(server)
        parent.close()
        shutil.rmtree(tmp, ignore_errors=True)

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUT_DIR / f"m4m5_server_{stamp}.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    lines = [
        "M4 / M5 - Lệnh khẩn, policy, wipe_data, chịu lỗi (server thật của nhóm, chạy trên cùng máy)",
        f"Thời điểm: {datetime.now():%Y-%m-%d %H:%M:%S} (giờ máy) | {platform.platform()} | Python {platform.python_version()}",
        f"Server: main.py trong {server_dir} (http, 127.0.0.1) | agent thật, heartbeat 60 giây | {samples} lần mỗi phép đo",
        "",
        f"{'Phép đo':<24}{'n':>4}{'mất':>5}{'p50':>11}{'p95':>11}{'max':>11}",
    ]
    for kind in ("lock_now", "add_time", "policy"):
        values = [r["latency_ms"] for r in rows if r["kind"] == kind and r["latency_ms"] is not None]
        lost = sum(1 for r in rows if r["kind"] == kind and r["latency_ms"] is None)
        lines.append(f"{kind:<24}{len(values):>4}{lost:>5}" + "".join(
            f"{v / 1000:>10.2f}s" for v in (percentile(values, 50), percentile(values, 95), max(values))))
    lines.append("")
    for r in rows:
        if r["kind"].startswith(("wipe", "m5")):
            value = "MẤT" if r["latency_ms"] is None else f"{r['latency_ms'] / 1000:.2f}s"
            lines.append(f"{r['kind']:<24}{value:>10}  {r['note']}")
    text = "\n".join(lines)
    csv_path.with_suffix(".txt").write_text(text + "\n", encoding="utf-8")
    print("\n" + text)
    print(f"\nĐã lưu: {csv_path} và .txt cùng tên")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--agent"]:
        run_agent(sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]), int(sys.argv[6]))
    else:
        main()
