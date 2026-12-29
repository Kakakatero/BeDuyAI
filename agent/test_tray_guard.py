"""Test M3 mục 8: trẻ tắt Tray UI (End task) thì màn hình khóa biến mất -> service phải tự xử lý.

Liên quan OSI: không gửi gói tin ra mạng. Tray UI báo "còn sống" bằng HTTP (tầng 7) tới API nội bộ
127.0.0.1 (loopback) 2 giây/lần; quá 15 giây không hỏi = Tray UI không chạy.
Giao thức: không có (test gọi thẳng hàm, không mở cổng).
Chạy: cd agent && python -m pytest test_tray_guard.py -v
"""

import pytest

import agent_service
from agent_service import LOCK_COMMAND, OS_LOCK_REPEAT, TRAY_COMMAND, TRAY_RESTART_SEC, Agent


@pytest.fixture
def agent(tmp_path, monkeypatch):
    monkeypatch.setenv("BEDUYAI_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(agent_service, "user_logged_on", lambda: True)
    launched = []
    monkeypatch.setattr(agent_service, "run_in_user_session", launched.append)  # không chạy lệnh thật
    agent = Agent()
    agent.as_service = True  # test chạy ở phiên của người dùng; giả làm service (SYSTEM, phiên 0)
    agent.launched = launched
    yield agent
    agent.cache.close()


def lock(agent):
    agent.tick()  # tick đầu tiên của agent mới đặt "hôm nay" (và xóa lệnh khóa cũ) -> khóa sau đó
    agent.quota.lock_now()
    agent.tick()
    assert agent.quota.state == "locked"


def test_tray_killed_while_locked_locks_windows_and_restarts_tray(agent):
    lock(agent)
    agent.guard_tray()  # Tray UI chưa từng hỏi / đã bị tắt
    assert agent.launched == [LOCK_COMMAND, TRAY_COMMAND]


def test_tray_running_shows_its_own_lock_screen(agent):
    lock(agent)
    agent.ui_seen = agent_service.time.monotonic()  # Tray UI vừa hỏi trạng thái
    agent.guard_tray()
    assert agent.launched == []


def test_unlocked_with_tray_killed_only_restarts_tray(agent):
    agent.guard_tray()
    assert agent.launched == [TRAY_COMMAND]


def test_repeats_are_rate_limited(agent, monkeypatch):
    """Không khóa Windows / mở Tray UI mỗi giây: khóa lại sau OS_LOCK_REPEAT, mở lại sau TRAY_RESTART_SEC."""
    lock(agent)
    clock = [1000.0]
    monkeypatch.setattr(agent_service.time, "monotonic", lambda: clock[0])
    agent.guard_tray()
    clock[0] += 1
    agent.guard_tray()
    assert agent.launched == [LOCK_COMMAND, TRAY_COMMAND]
    clock[0] += OS_LOCK_REPEAT
    agent.guard_tray()
    assert agent.launched[-1] == LOCK_COMMAND and agent.launched.count(TRAY_COMMAND) == 1
    clock[0] += TRAY_RESTART_SEC
    agent.guard_tray()
    assert agent.launched.count(TRAY_COMMAND) == 2


def test_console_mode_does_nothing(agent):
    """Chạy console (thử nghiệm, script đo) thì không khóa máy của người đang lập trình."""
    agent.as_service = False
    lock(agent)
    agent.guard_tray()
    assert agent.launched == []


def test_nobody_logged_on_does_nothing(agent, monkeypatch):
    monkeypatch.setattr(agent_service, "user_logged_on", lambda: False)
    lock(agent)
    agent.guard_tray()
    assert agent.launched == []


def test_tray_of_switched_out_account_is_ignored(agent, monkeypatch):
    """Chuyển sang tài khoản trẻ mà không đăng xuất bố mẹ: Tray UI cũ vẫn hỏi, nhưng tài khoản trẻ phải có biểu tượng."""
    monkeypatch.setattr(agent_service.win32ts, "WTSGetActiveConsoleSessionId", lambda: 2)
    agent.tick()
    agent.on_tray_poll(idle=900, session=1)  # tài khoản bố mẹ, đang ở ngầm
    assert not agent.tray_visible()
    agent.guard_tray()
    assert agent.launched == [TRAY_COMMAND]
    agent.on_tray_poll(idle=3, session=2)    # tài khoản trẻ, đang dùng
    assert agent.tray_visible() and agent.ui_idle == 3
