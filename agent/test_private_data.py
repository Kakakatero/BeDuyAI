"""Test dữ liệu riêng tư trên máy trẻ: token và nhật ký nằm trong thư mục private, wipe_data xóa cả agent.log.

Liên quan OSI: không gửi gói tin nào. Liên quan vì token thiết bị là "giấy phép" để gọi server
qua HTTP/WebSocket (tầng 7): trẻ đọc được token thì giả làm máy để gửi sự kiện giả, nhận lệnh thay agent.
Giao thức: không có (chỉ đọc/ghi file trên ổ đĩa).
Chạy: cd agent && python -m pytest test_private_data.py -v
"""

import logging
import time

import pytest

from agent_service import Agent
from local_cache import LocalCache
from test_wipe_data import KEY, signed


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("BEDUYAI_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("BEDUYAI_POLICY_KEY", KEY)
    return tmp_path


def test_old_cache_moves_into_private_folder_keeping_pairing(data_dir):
    """Máy đã ghép đôi bằng bản cũ (agent_cache.db để ngoài) -> lên bản mới không phải ghép đôi lại."""
    old = LocalCache(data_dir / "agent_cache.db")
    old.set("device_tokens", {"access_token": "token-cu", "refresh_token": "r"})
    old.close()
    agent = Agent()
    assert agent.link.access_token() == "token-cu"
    assert not (data_dir / "agent_cache.db").exists()  # không còn bản token nằm ở chỗ trẻ đọc được
    agent.cache.close()


def test_wipe_data_also_clears_agent_log(data_dir):
    """agent.log có dòng "CHẶN <tên miền>" -> bố mẹ bấm xóa dữ liệu thì log cũng phải sạch."""
    agent = Agent()
    handler = logging.FileHandler(agent.private_dir / "agent.log", encoding="utf-8")  # giống log của service
    logging.getLogger().addHandler(handler)
    try:
        logging.getLogger("dns_proxy").warning("CHẶN game-a.example (luật game-a.example, nhóm game)")
        (agent.private_dir / "agent.log.2026-12-01").write_text("CHẶN game-b.example\n", "utf-8")  # log ngày cũ
        agent.handle_command(signed({"command_id": "c-1", "type": "wipe_data"}))
        handler.flush()
        assert "game-a.example" not in (agent.private_dir / "agent.log").read_text("utf-8")
        assert not (agent.private_dir / "agent.log.2026-12-01").exists()
    finally:
        logging.getLogger().removeHandler(handler)
        handler.close()
        agent.cache.close()


DNS_ROW = ("2026-12-04T08:00:00+00:00", "www.wikipedia.org", "A", "allow")
GAME = {"name": "game.exe", "label": "game.exe", "renamed": False, "matched_by": "name"}


@pytest.fixture
def agent(data_dir):
    agent = Agent()
    agent.apps.scan = lambda policy: ([GAME], ["notepad.exe"], [])  # giả lập: 1 app bị chặn, 1 app vừa mở
    yield agent
    agent.cache.close()


def test_no_activity_recorded_while_tray_icon_is_hidden(agent):
    """Không chạy ngầm: Tray UI tắt (trẻ không thấy biểu tượng) -> không ghi trang web, app trẻ dùng."""
    agent.log_dns([DNS_ROW])
    agent.scan_apps()
    assert [e["type"] for e in agent.cache.pending_events()] == ["blocked_app"]  # vẫn chặn, vẫn báo bố mẹ
    assert agent.cache.wipe_activity() == (1, 0)  # 0 dòng log DNS


def test_activity_recorded_while_tray_icon_is_visible(agent):
    agent.ui_seen = time.monotonic()  # Tray UI vừa hỏi trạng thái
    agent.log_dns([DNS_ROW])
    agent.scan_apps()
    assert sorted(e["type"] for e in agent.cache.pending_events()) == ["app_start", "blocked_app", "domain_query"]
    assert agent.cache.wipe_activity() == (3, 1)
