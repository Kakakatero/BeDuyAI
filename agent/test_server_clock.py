"""Test đối chiếu giờ máy chủ (đề M6): đổi giờ, đổi múi giờ Windows không được thêm quota.

Liên quan OSI: server giả trả lời HTTP (tầng 7) qua TCP (tầng 4) tại 127.0.0.1 (tầng 3, loopback).
  Giờ của server nằm trong header "Date" của HTTP response.
Giao thức: HTTP.
Chạy: cd agent && python -m pytest test_server_clock.py -v
"""

import json
import os
import subprocess
import sys
import threading
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from agent_service import Agent
from quota_manager import ServerClock

NOON_UTC = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)  # thứ 2, 19:00 giờ Việt Nam


class FakeServer(BaseHTTPRequestHandler):
    date = ""  # nội dung header Date server sẽ gửi

    def date_time_string(self, timestamp=None):
        return FakeServer.date

    def do_GET(self):
        body = json.dumps({"policy": {"policy_version": 0}}).encode()
        self.send_response(200)  # hàm này tự thêm header Date
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def agent(tmp_path, monkeypatch):
    monkeypatch.setenv("BEDUYAI_DATA_DIR", str(tmp_path))
    server = HTTPServer(("127.0.0.1", 0), FakeServer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    agent = Agent()
    agent.link.server_url = f"http://127.0.0.1:{server.server_port}"
    agent.link.save_tokens({"access_token": "a", "refresh_token": "r"})
    yield agent
    agent.cache.close()
    server.shutdown()
    server.server_close()


def vn_day(utc):
    return (utc + timedelta(hours=7)).date().isoformat()


def test_clock_runs_from_server_time_in_vietnam_time():
    clock = ServerClock()
    clock.sync(NOON_UTC, mono=100)
    assert clock.now(mono=190) == datetime(2026, 12, 28, 19, 1, 30)


def test_windows_time_zone_does_not_change_the_day():
    """Tài khoản thường đổi được múi giờ Windows. Tiến trình mới (sau khi bật lại máy) đọc múi giờ mới."""
    code = "from quota_manager import ServerClock; print(ServerClock().now().isoformat())"
    out = subprocess.run([sys.executable, "-c", code], env={**os.environ, "TZ": "LIN-14"},  # UTC+14
                         capture_output=True, text=True, check=True, cwd=os.path.dirname(__file__))
    real = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=7)
    assert abs(datetime.fromisoformat(out.stdout.strip()) - real) < timedelta(seconds=30)


@pytest.mark.parametrize("ahead", [timedelta(days=1), timedelta(days=-1)])
def test_quota_day_follows_server_when_windows_clock_is_changed(agent, ahead):
    server_utc = datetime.now(timezone.utc) - ahead  # đồng hồ Windows lệch `ahead` so với server
    FakeServer.date = format_datetime(server_utc, usegmt=True)
    agent.heartbeat()
    agent.tick()
    assert agent.quota.day == vn_day(server_utc)
    assert "1440 phút" in agent.notice["text"]  # báo trẻ biết đồng hồ đang lệch


def test_warns_once_until_clock_is_right_again(agent):
    def beat(skew_minutes):
        FakeServer.date = format_datetime(datetime.now(timezone.utc) - timedelta(minutes=skew_minutes), usegmt=True)
        agent.heartbeat()
        return agent.notice["id"]

    assert beat(4) == 0        # dưới ngưỡng 5 phút: không báo
    first = beat(6)
    assert first == 1
    assert beat(6) == first    # vẫn lệch: không báo lại mỗi phút
    beat(0)
    assert beat(6) == first + 1


def test_bad_date_header_is_ignored(agent):
    FakeServer.date = "hôm nay".encode("utf-8").decode("latin-1")
    agent.heartbeat()
    agent.tick()
    assert agent.quota.day == vn_day(datetime.now(timezone.utc))
