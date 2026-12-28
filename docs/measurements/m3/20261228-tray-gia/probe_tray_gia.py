"""M3 - Chương trình khác đọc local_token rồi báo thay Tray UI thì agent còn đếm giờ, còn khóa máy không?

Liên quan OSI: HTTP GET /status (tầng 7) qua TCP (tầng 4) tới 127.0.0.1 (tầng 3, loopback, gói không ra khỏi máy).
Giao thức: HTTP tới API nội bộ của agent, cổng trống bất kỳ.
Cách thử: dùng đúng lớp Agent và LocalApiHandler, dữ liệu ở thư mục tạm. Không mở DNS, không gọi server.
  Hàm chạy lệnh trên màn hình được thay bằng danh sách ghi lại, nên máy thử không bị khóa thật.
  Vì vậy đây là phép thử logic, chưa phải thử bằng service SYSTEM và tài khoản trẻ.
Chạy: python docs/measurements/m3/20261228-tray-gia/probe_tray_gia.py   (khoảng 20 giây)
"""

import json
import os
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

os.environ["BEDUYAI_DATA_DIR"] = tempfile.mkdtemp(prefix="beduyai-tray-gia-")
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "agent"))
import agent_service as service  # noqa: E402

agent = service.Agent()
commands = []  # lệnh service định chạy trên màn hình của trẻ (khóa Windows, mở lại Tray UI)
service.run_in_user_session = commands.append
service.user_logged_on = lambda: True
agent.as_service = True
api = ThreadingHTTPServer(("127.0.0.1", 0), service.LocalApiHandler)
api.agent = agent
threading.Thread(target=api.serve_forever, daemon=True).start()


def run(idle, seconds=6):
    """Mỗi giây gửi /status với số giây rảnh tay `idle` (None = không gửi). Trả về số giây agent đếm thêm."""
    before = agent.quota.used
    for _ in range(seconds):
        if idle is not None:
            request = urllib.request.Request(f"http://127.0.0.1:{api.server_port}/status?idle={idle}",
                                             headers={"X-Agent-Token": agent.token})
            json.load(urllib.request.urlopen(request))
        agent.tick()
        agent.guard_tray()
        time.sleep(1)
    return round(agent.quota.used - before, 1)


run(0, 1)  # lần tick đầu chỉ đặt mốc thời gian
print("Tray thật, con đang dùng máy (idle=0), 6 giây   : đếm thêm", run(0), "giây")
print("Tray giả báo rảnh tay (idle=9999), 6 giây       : đếm thêm", run(9999), "giây")
agent.quota.lock_now()
commands.clear()
run(9999, 3)
print("Máy đang khóa, Tray giả vẫn báo: trạng thái", agent.quota.state, "| số lệnh khóa/mở lại Tray:", len(commands))
agent.ui_seen = None
run(None, 1)
print("Máy đang khóa, không ai báo    : trạng thái", agent.quota.state, "| số lệnh khóa/mở lại Tray:", len(commands))
api.shutdown()
agent.cache.close()
