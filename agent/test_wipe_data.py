"""Test lệnh wipe_data - bố mẹ bấm "Xóa dữ liệu của con" trên web thì agent xóa bộ đệm trên máy trẻ (đề F3).

Liên quan OSI: lệnh thật đi xuống qua WebSocket (tầng 7, trên TCP tầng 4, có TLS tầng 6 nếu wss://)
và có chữ ký HMAC. Test này gọi thẳng hàm xử lý lệnh, không mở kết nối mạng nào.
Giao thức: không có (chỉ đọc/ghi file SQLite trên ổ đĩa).
Chạy: cd agent && python -m pytest test_wipe_data.py -v
"""

import hashlib
import hmac
import json

import pytest

from agent_service import Agent
from local_cache import LocalCache

POLICY = {"policy_version": 3, "child_id": None}
KEY = "khoa-thu"
DNS_ROW = ("2026-12-04T08:00:00+00:00", "game-b.example", "A", "block")


def signed(command):
    """Ký lệnh giống server: HMAC-SHA256 trên JSON chuẩn hóa (docs/GIAO-TIEP-AGENT.md mục 5)."""
    body = json.dumps(command, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return {"command": command, "signature": hmac.new(KEY.encode(), body, hashlib.sha256).hexdigest()}


@pytest.fixture
def agent(tmp_path, monkeypatch):
    monkeypatch.setenv("BEDUYAI_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("BEDUYAI_POLICY_KEY", KEY)
    agent = Agent()  # chỉ tạo đối tượng, không chạy DNS proxy hay kết nối server
    yield agent
    agent.cache.close()


def test_wipe_deletes_unsent_events_and_dns_log_but_keeps_policy(tmp_path):
    """Xóa cả sự kiện CHƯA gửi: nếu còn, lúc có mạng lại agent gửi lên và dữ liệu cũ quay về server."""
    cache = LocalCache(tmp_path / "agent_cache.db")
    cache.set("policy", POLICY)
    cache.add_event("win-01", POLICY, "blocked_domain", "game-a.example")  # chưa gửi
    sent = cache.add_event("win-01", POLICY, "app_start", "chrome.exe")
    cache.mark_sent([sent["event_id"]])                                      # đã gửi
    cache.add_dns_log([DNS_ROW])
    assert cache.wipe_activity() == (2, 1)
    assert cache.pending_events() == []
    assert cache.get("policy") == POLICY  # luật vẫn còn -> mất mạng vẫn chặn được
    cache.close()


def test_wiped_domains_cannot_be_read_back_from_db_file(tmp_path):
    """Xóa xong, mở thẳng file agent_cache.db cũng không còn thấy tên miền cũ."""
    path = tmp_path / "agent_cache.db"
    cache = LocalCache(path)
    cache.add_event("win-01", POLICY, "blocked_domain", "game-a.example")
    cache.add_dns_log([DNS_ROW])
    cache.wipe_activity()
    cache.close()
    raw = path.read_bytes()
    assert b"game-a.example" not in raw
    assert b"game-b.example" not in raw


def test_signed_wipe_data_command_clears_history(agent):
    agent.add_event("blocked_domain", "game-a.example")
    assert "1 sự kiện" in agent.handle_command(signed({"command_id": "c-1", "type": "wipe_data"}))
    assert agent.cache.pending_events() == []
    assert "xóa" in agent.notice["text"]  # trẻ được báo trên Tray UI (minh bạch, đề F3)


def test_resent_wipe_data_does_not_delete_new_events(agent):
    """Server gửi lại lệnh cũ khi nối lại (mất gói 'applied') -> không được xóa sự kiện sinh ra sau đó."""
    message = signed({"command_id": "c-1", "type": "wipe_data"})
    agent.handle_command(message)
    agent.add_event("app_start", "chrome.exe")
    agent.handle_command(message)
    assert [e["subject"] for e in agent.cache.pending_events()] == ["chrome.exe"]
