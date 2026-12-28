"""Agent THẬT (agent/agent_service.py) nói chuyện với server THẬT (uvicorn) qua 127.0.0.1.

Khác test_tich_hop.py (agent mô phỏng): ở đây lệnh, policy, sự kiện đi qua đúng code chạy trên máy trẻ.
Không mở cổng DNS 53, không cài service, không khóa màn hình, không đụng cache DNS của Windows.
Chỉ chạy được trên Windows (agent cần pywin32), máy khác thì tự bỏ qua.
Liên quan OSI: HTTP và WebSocket (tầng 7) trên TCP (tầng 4), địa chỉ loopback (tầng 3).
Chạy: pytest tests/test_agent_voi_server.py -v
"""

import sys
import threading
import time
from pathlib import Path

import pytest

pytest.importorskip("win32service", reason="agent chỉ chạy trên Windows")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agent"))

from agent_service import Agent  # noqa: E402
from dns_proxy import A, make_query  # noqa: E402
from test_tich_hop import KEY, parent_login, server  # noqa: E402, F401  (server là fixture dùng chung)
from websocket_client import ws_url  # noqa: E402


@pytest.fixture
def start(tmp_path, monkeypatch, server):  # noqa: F811
    """start() = bật agent trên cùng thư mục dữ liệu; gọi lần nữa = khởi động lại máy trẻ."""
    monkeypatch.setenv("BEDUYAI_DATA_DIR", str(tmp_path / "agent"))
    monkeypatch.setenv("BEDUYAI_POLICY_KEY", KEY)
    monkeypatch.setattr("agent_service.flush_dns_cache", lambda: None)
    monkeypatch.setattr("agent_service.user_logged_on", lambda: True)
    agents = []

    def start():
        if agents:
            agents[-1].cache.close()
        agent = Agent()
        agent.link.server_url = server.url
        agent.ws.url = ws_url(server.url, agent.config["device_id"])
        agents.append(agent)
        return agent

    yield start
    server.stop()  # đóng WebSocket trước, để luồng nghe lệnh dừng rồi mới đóng SQLite
    for agent in agents:
        agent.stop()
    time.sleep(0.2)
    agents[-1].cache.close()


def pair(agent, parent):
    agent.link.enroll(parent.post("/pairing-codes").json()["code"])


def open_ws(agent):
    threading.Thread(target=agent.ws.run_forever, daemon=True).start()


def wait_for(check, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.05)
    return False


def applied(parent):
    return [a["action"] for a in parent.get("/audit").json()].count("command_applied")


def test_gia_dinh_moi_agent_dung_dung_so_phut_dashboard_hien(server, start):  # noqa: F811
    """Tài khoản mới chưa lưu luật: số phút agent áp dụng = số phút GET /policy trả cho Dashboard."""
    parent = parent_login(server.url)
    agent = start()
    default = agent.policy
    pair(agent, parent)
    agent.heartbeat()
    shown = parent.get("/policy").json()
    assert agent.policy["quota_minutes"] == {"weekday": shown["daily_limit_minutes"],
                                             "weekend": shown["weekend_limit_minutes"]}
    assert agent.policy == default  # config.json của agent trùng mặc định của server, lúc chưa có mạng cũng đúng

    parent.put("/policy", json={"daily_limit_minutes": 75, "weekend_limit_minutes": 90, "blocked_domains": []})
    agent.heartbeat()
    assert agent.policy["quota_minutes"] == {"weekday": 75, "weekend": 90}
    server.stop()
    agent = start()  # khởi động lại lúc mất mạng
    agent.heartbeat()
    assert agent.policy["quota_minutes"] == {"weekday": 75, "weekend": 90}


def test_may_giu_mac_dinh_cu_theo_lai_server(server, start):  # noqa: F811
    parent = parent_login(server.url)
    agent = start()
    pair(agent, parent)
    agent.cache.set("just_paired", False)  # như máy ghép đôi bằng bản cũ
    agent.cache.set("policy", {**agent.policy, "quota_minutes": {"weekday": 60, "weekend": 120}})
    agent = start()
    assert agent.policy["quota_minutes"]["weekday"] == 60
    agent.heartbeat()
    assert agent.policy["quota_minutes"]["weekday"] == parent.get("/policy").json()["daily_limit_minutes"]


def test_lenh_gui_luc_may_tat_khong_mat_khi_bat_lai(server, start):  # noqa: F811
    """Bố mẹ cộng giờ rồi khóa lúc máy trẻ tắt: bật máy, lệnh tới trước tick đầu tiên vẫn có hiệu lực, chỉ 1 lần."""
    parent = parent_login(server.url)
    agent = start()
    pair(agent, parent)
    device = agent.config["device_id"]
    parent.post(f"/devices/{device}/commands", json={"type": "add_time", "minutes": 15})
    parent.post(f"/devices/{device}/commands", json={"type": "lock_now"})
    agent = start()
    open_ws(agent)
    assert wait_for(lambda: applied(parent) == 2)
    agent.tick()
    assert (agent.quota.state, agent.quota.reason, agent.quota.bonus) == ("locked", "parent", 15 * 60)


def test_xoa_du_lieu_luc_agent_offline(server, start):  # noqa: F811
    """Máy trẻ mất mạng còn sự kiện chưa gửi, bố mẹ bấm xóa, máy có mạng lại: dữ liệu cũ không về server."""
    parent = parent_login(server.url)
    agent = start()
    pair(agent, parent)
    agent.dns.set_rules({"cu.example": "game"}, set(), {})
    agent.dns.forward = lambda packet: packet
    agent.tray_visible = lambda: True

    def browse(domain):
        agent.dns.handle(make_query(b"\x12\x34", domain, A))

    browse("cu.example")                       # sự kiện blocked_domain nằm trong SQLite
    browse("www.cu2.example")                  # truy vấn còn trong RAM
    assert len(agent.cache.pending_events()) == 1
    time.sleep(1.1)  # giờ của sự kiện chỉ chính xác tới giây
    parent.delete("/events")
    time.sleep(1.1)
    agent.save_dns_queries()                   # truy vấn cũ được ghi SAU lúc bố mẹ bấm xóa
    assert len(agent.cache.pending_events()) == 2

    agent.heartbeat()                          # có mạng lại: nhịp tim chạy TRƯỚC khi WebSocket nhận lệnh xóa
    assert parent.get("/events").json() == []  # server bỏ sự kiện cũ hơn lúc bấm xóa
    open_ws(agent)
    assert wait_for(lambda: applied(parent) == 1)
    agent.save_dns_queries()
    agent.heartbeat()
    assert parent.get("/events").json() == []
    assert agent.last_blocked is None

    time.sleep(1.1)
    browse("www.moi.example")                  # hoạt động sau lúc xóa vẫn lên server
    agent.log_dns(agent.dns.drain_queries())
    agent.heartbeat()
    assert [e["subject"] for e in parent.get("/events").json()] == ["moi.example"]
