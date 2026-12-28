"""Test lệnh khẩn của bố mẹ (khóa ngay, cộng giờ) tới lúc agent vừa khởi động hoặc vừa sang ngày mới.

Liên quan OSI: lệnh đi xuống qua WebSocket (tầng 7, trên TCP tầng 4). Giờ server nằm trong header "Date"
của HTTP response 101 lúc bắt tay WebSocket. Test có mạng chỉ dùng 127.0.0.1 (loopback, tầng 3).
Giao thức: HTTP, WebSocket.
Chạy: cd agent && python -m pytest test_command_startup.py -v
"""

import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

import pytest
from websockets.sync.server import serve

from agent_service import Agent
from quota_manager import VN_TZ
from test_wipe_data import KEY, signed

MONDAY = datetime(2026, 12, 28, 10, 0, tzinfo=VN_TZ)
TUESDAY = MONDAY + timedelta(days=1)
LOCK = signed({"command_id": "c-lock", "type": "lock_now"})
ADD_15 = signed({"command_id": "c-add", "type": "add_time", "minutes": 15})


@pytest.fixture
def start(tmp_path, monkeypatch):
    """start(giờ server) = bật agent trên cùng thư mục dữ liệu, như khởi động lại máy."""
    monkeypatch.setenv("BEDUYAI_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("BEDUYAI_POLICY_KEY", KEY)
    monkeypatch.setattr("agent_service.user_logged_on", lambda: True)
    agents = []

    def start(server_time):
        if agents:
            agents[-1].cache.close()
        agents.append(Agent())
        agents[-1].clock.sync(server_time)
        return agents[-1]

    yield start
    agents[-1].cache.close()


def test_lock_before_first_tick_is_kept(start):
    agent = start(MONDAY)
    agent.handle_command(LOCK)
    agent.tick()
    assert (agent.quota.state, agent.quota.reason) == ("locked", "parent")


def test_add_time_before_first_tick_is_kept(start):
    agent = start(MONDAY)
    agent.tick()
    normal_limit = agent.quota.limit
    agent = start(TUESDAY)  # khởi động lại hôm sau, lệnh tới trước tick đầu tiên
    agent.handle_command(ADD_15)
    agent.tick()
    assert agent.quota.bonus == 15 * 60
    assert agent.quota.limit == normal_limit + 15 * 60


def test_command_on_new_day_still_resets_yesterday(start):
    """Lệnh tới trước tick đầu ngày: giữ lệnh mới, nhưng số giây đã dùng và giờ thưởng hôm qua vẫn về 0."""
    agent = start(MONDAY)
    agent.handle_command(ADD_15)
    agent.tick()
    agent.quota.used = 3000.0
    agent.quota.save()
    agent = start(TUESDAY)
    agent.handle_command(LOCK)
    agent.tick()
    assert (agent.quota.day, agent.quota.used, agent.quota.bonus) == ("2026-12-29", 0, 0)
    assert agent.quota.state == "locked"


def test_restart_same_day_keeps_used_time_and_command(start):
    agent = start(MONDAY)
    agent.tick()
    agent.quota.used = 1234.0
    agent.quota.save()
    agent = start(MONDAY + timedelta(hours=1))
    agent.handle_command(ADD_15)
    agent.tick()
    assert (agent.quota.used, agent.quota.bonus) == (1234.0, 15 * 60)


def test_real_new_day_still_clears_lock_and_bonus(start):
    agent = start(MONDAY)
    agent.handle_command(ADD_15)
    agent.handle_command(LOCK)
    agent.tick()
    agent.clock.sync(TUESDAY)
    agent.tick()
    assert (agent.quota.state, agent.quota.bonus) == ("ok", 0)


def test_resent_add_time_after_restart_counts_once(start):
    start(MONDAY).handle_command(ADD_15)
    agent = start(MONDAY)
    assert "đã áp dụng trước đó" in agent.handle_command(ADD_15)
    agent.tick()
    assert agent.quota.bonus == 15 * 60


def test_crash_right_after_add_time_does_not_double_it(start, monkeypatch):
    """Agent chết ngay sau khi cộng giờ, chưa kịp trả "applied" -> server gửi lại -> vẫn chỉ cộng 1 lần."""
    agent = start(MONDAY)

    def crash(*args):
        raise RuntimeError("giả lập agent bị tắt ngang")

    monkeypatch.setattr(agent, "add_event", crash)
    try:
        agent.handle_command(ADD_15)
    except RuntimeError:
        pass
    agent = start(MONDAY)
    agent.handle_command(ADD_15)
    agent.tick()
    assert agent.quota.bonus == 15 * 60


@pytest.mark.parametrize("command", [LOCK, ADD_15], ids=["lock_now", "add_time"])
def test_failed_command_leaves_nothing_behind(start, command):
    """Không ghi được SQLite -> agent báo "failed" -> máy không được khóa hay cộng giờ nửa vời."""
    agent = start(MONDAY)
    agent.tick()
    agent.cache._db.execute("PRAGMA query_only = ON")  # giả lập ổ đĩa không ghi được
    with pytest.raises(Exception):
        agent.handle_command(command)
    agent.cache._db.execute("PRAGMA query_only = OFF")
    agent.tick()
    assert (agent.quota.state, agent.quota.bonus) == ("ok", 0)
    agent.handle_command(command)  # bố mẹ bấm lại thì vẫn áp dụng được
    agent.tick()
    assert (agent.quota.parent_lock, agent.quota.bonus) == ((True, 0) if command is LOCK else (False, 15 * 60))


def test_tick_and_commands_from_two_threads(start):
    """tick() ở luồng chính, lệnh ở luồng WebSocket, đúng lúc sang ngày mới: không lệnh nào bị mất."""
    agent = start(MONDAY)
    for i in range(1, 61):
        agent.clock.sync(MONDAY + timedelta(days=i))
        gate = threading.Barrier(2)

        def send():
            gate.wait()
            agent.handle_command(signed({"command_id": f"lock-{i}", "type": "lock_now"}))

        thread = threading.Thread(target=send)
        thread.start()
        gate.wait()
        agent.tick()
        thread.join()
        agent.tick()
        assert agent.quota.state == "locked", f"mất lệnh khóa ở ngày thứ {i}"


def test_heartbeat_never_mixes_used_time_of_two_days(start):
    """used_sec và usage_day phải cùng 1 ngày: lấy lệch thì server ghi số giây hôm qua vào hôm nay."""
    agent = start(MONDAY)
    paths = []
    agent.link.call = lambda method, path: paths.append(path)
    heartbeat = threading.Thread(target=agent.fetch_policy)
    with agent.quota._lock:  # luồng chính đang ở giữa lúc sang ngày mới: ngày đã đổi, số giây chưa về 0
        agent.quota.day, agent.quota.used = "2026-12-29", 5000.0
        heartbeat.start()
        heartbeat.join(0.3)
        agent.quota.used = 0.0
    heartbeat.join(5)
    assert [p.split("&used_sec=")[1] for p in paths] == ["0&usage_day=2026-12-29"]


def test_command_uses_server_time_from_websocket_handshake(start):
    """Đồng hồ Windows chậm 1 ngày (vd hết pin CMOS), lệnh khóa tới trước nhịp tim đầu tiên.

    Nếu tính ngày theo Windows thì nhịp tim sau đó đưa ngày tiến lên và xóa mất lệnh vừa báo "applied".
    """
    server_utc = datetime.now(timezone.utc) + timedelta(days=1)
    date = format_datetime(server_utc, usegmt=True)
    replies, done = [], threading.Event()

    def add_date(connection, request, response):
        del response.headers["Date"]
        response.headers["Date"] = date

    def send_lock(ws):
        ws.send(json.dumps(LOCK))
        while not done.is_set():
            replies.append(json.loads(ws.recv(timeout=5))["status"])
            if replies[-1] != "processing":
                done.set()

    agent = start(MONDAY)
    agent.clock._anchor = None  # vừa khởi động, chưa có nhịp tim nào
    with serve(send_lock, "127.0.0.1", 0, process_response=add_date, close_timeout=1) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        agent.ws.url = f"ws://127.0.0.1:{server.socket.getsockname()[1]}/ws/agent"
        threading.Thread(target=agent.ws.run_forever, daemon=True).start()
        assert done.wait(10)
        agent.stop()
        server.shutdown()
    assert replies == ["processing", "applied"]
    agent.link.server_date = date
    agent.check_clock()  # nhịp tim đầu tiên
    agent.tick()
    assert (agent.quota.state, agent.quota.reason) == ("locked", "parent")


def test_add_time_stays_applied_when_only_the_event_fails(start, monkeypatch):
    """Đã cộng giờ mà ghi sự kiện override_granted lỗi: vẫn báo "applied", nếu không bố mẹ bấm lại là cộng 2 lần."""
    agent = start(MONDAY)

    def disk_error(*args):
        raise sqlite3.OperationalError("giả lập lỗi ổ đĩa")

    monkeypatch.setattr(agent, "add_event", disk_error)
    assert "đã cộng 15 phút" in agent.handle_command(ADD_15)
    assert agent.quota.bonus == 15 * 60


def test_add_time_resent_after_hundreds_of_commands_counts_once(start):
    agent = start(MONDAY)
    agent.handle_command(ADD_15)
    for i in range(300):
        agent.handle_command(signed({"command_id": f"c-{i}", "type": "lock_now"}))
    assert "đã áp dụng trước đó" in agent.handle_command(ADD_15)
    assert (agent.quota.bonus, agent.quota.parent_lock) == (15 * 60, True)


def test_save_at_shutdown_waits_for_a_running_command(start):
    """run() lưu bộ đếm lúc tắt, luồng WebSocket đang ghi lệnh: lưu xen giữa thì ghi đè mất lệnh vừa áp dụng."""
    quota = start(MONDAY).quota
    thread = threading.Thread(target=quota.save)
    with quota._lock:  # như thể luồng WebSocket đang ở giữa add_time()
        thread.start()
        thread.join(0.3)
        assert thread.is_alive()
    thread.join(5)
    assert not thread.is_alive()
