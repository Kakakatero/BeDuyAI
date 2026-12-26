"""Test nhịp tim gửi kèm số giây đã dùng hôm nay (đề mục 4.3) để server làm báo cáo theo ngày.

Liên quan OSI: used_sec, usage_day nằm trong đường dẫn của HTTP GET /agent/policy (tầng 7).
Giao thức: không có (thay hàm gọi mạng bằng hàm giả).
Chạy: cd agent && python -m pytest test_heartbeat_usage.py -v
"""

import pytest

from agent_service import Agent


@pytest.fixture
def agent(tmp_path, monkeypatch):
    monkeypatch.setenv("BEDUYAI_DATA_DIR", str(tmp_path))
    agent = Agent()
    agent.paths = []
    agent.link.call = lambda method, path, *a, **k: agent.paths.append(path)
    yield agent
    agent.cache.close()


def test_heartbeat_sends_used_seconds_and_day(agent):
    agent.quota.day, agent.quota.used = "2026-12-23", 754.9
    agent.fetch_policy()
    assert "&used_sec=754&usage_day=2026-12-23" in agent.paths[0]


def test_heartbeat_without_counter_sends_nothing_extra(agent):
    agent.fetch_policy()  # agent vừa khởi động lần đầu, chưa đếm giây nào
    assert "used_sec" not in agent.paths[0]
