"""Test agent dùng đúng policy của server: gia đình mới, ghép đôi lại, policy phiên bản 0, policy cũ, mất mạng.

Liên quan OSI: policy thật tới qua HTTP GET /agent/policy (tầng 7), có chữ ký HMAC-SHA256.
Giao thức: không có (thay hàm gọi mạng bằng server giả trong RAM).
Chạy: cd agent && python -m pytest test_policy_sync.py -v
Bản chạy với server thật của Trình: tests/test_agent_voi_server.py.
"""

import hashlib
import hmac
import urllib.error

import pytest

from agent_service import Agent, canonical_json

KEY = "khoa-thu"


class FakeServer:
    """Trả policy có chữ ký như server thật; online = False thì giống mất mạng."""

    def __init__(self):
        self.online = True
        self.body = None

    def set_policy(self, base, version, weekday, **changes):
        policy = {**base, "policy_version": version,
                  "quota_minutes": {"weekday": weekday, "weekend": weekday}, **changes}
        self.body = {"policy": policy,
                     "signature": hmac.new(KEY.encode(), canonical_json(policy), hashlib.sha256).hexdigest()}

    def send(self, method, path, body=None, token=None):
        if not self.online:
            raise urllib.error.URLError("mất mạng")
        if path in ("/enroll", "/token/refresh"):
            return {"access_token": "a", "refresh_token": "r"}
        return self.body if path.startswith("/agent/policy") else {}


@pytest.fixture
def server():
    return FakeServer()


@pytest.fixture
def start(tmp_path, monkeypatch, server):
    """start() = bật agent trên cùng thư mục dữ liệu; gọi lần nữa = khởi động lại."""
    monkeypatch.setenv("BEDUYAI_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("BEDUYAI_POLICY_KEY", KEY)
    monkeypatch.setattr("agent_service.flush_dns_cache", lambda: None)  # không đụng DNS thật của Windows
    agents = []

    def start():
        if agents:
            agents[-1].cache.close()
        agents.append(Agent())
        agents[-1].link._send = server.send
        return agents[-1]

    yield start
    agents[-1].cache.close()


def limits(agent):
    return agent.policy["policy_version"], agent.policy["quota_minutes"]["weekday"]


def test_new_family_gets_server_default(start, server):
    """Bố mẹ chưa lưu luật lần nào: server trả phiên bản 0, agent phải theo số phút của server."""
    agent = start()
    agent.link.enroll("K7M2QX4P")
    server.set_policy(agent.policy, 0, 45)
    agent.heartbeat()
    assert limits(agent) == (0, 45)
    server.online = False
    assert limits(start()) == (0, 45)  # khởi động lại lúc mất mạng: vẫn là luật của server


def test_device_with_old_default_saved_follows_server(start, server):
    """Máy đã ghép đôi từ trước, đang giữ mặc định cũ 60 phút, phiên bản 0."""
    agent = start()
    agent.cache.set("device_tokens", {"access_token": "a", "refresh_token": "r"})
    agent.cache.set("policy", {**agent.policy, "quota_minutes": {"weekday": 60, "weekend": 120}})
    agent = start()
    assert limits(agent) == (0, 60)
    server.set_policy(agent.policy, 0, 120)
    agent.heartbeat()
    assert limits(agent) == (0, 120)


def test_same_default_is_not_applied_again(start, server):
    """Nội dung giống hệt thì không áp dụng lại: nếu không, mỗi phút trẻ lại thấy "Bố mẹ vừa cập nhật quy tắc"."""
    agent = start()
    agent.link.enroll("K7M2QX4P")
    server.set_policy(agent.policy, 0, 45)
    agent.heartbeat()
    first = agent.notice["id"]
    agent.heartbeat()
    agent.heartbeat()
    assert agent.notice["id"] == first


def test_unsigned_default_is_rejected(start, server):
    agent = start()
    agent.link.enroll("K7M2QX4P")
    before = limits(agent)
    server.set_policy(agent.policy, 0, 45)
    server.body["policy"]["quota_minutes"]["weekday"] = 999  # sửa trên đường truyền
    agent.heartbeat()
    assert limits(agent) == before


@pytest.mark.parametrize("version", [0, 2, 3])
def test_replayed_policy_never_replaces_parents_policy(start, server, version):
    """Bố mẹ đã đặt luật phiên bản 3. Gói cũ, gói mặc định hay gói phiên bản 3 của gia đình khác gửi lại: bỏ qua."""
    agent = start()
    agent.link.enroll("K7M2QX4P")
    server.set_policy(agent.policy, 3, 90)
    agent.heartbeat()
    server.set_policy(agent.policy, version, 999)  # chữ ký đúng
    agent.heartbeat()
    assert limits(agent) == (3, 90)
    assert limits(start()) == (3, 90)


def test_newer_version_is_applied(start, server):
    agent = start()
    agent.link.enroll("K7M2QX4P")
    for version, minutes in ((1, 90), (2, 30)):
        server.set_policy(agent.policy, version, minutes)
        agent.heartbeat()
        assert limits(agent) == (version, minutes)


@pytest.mark.parametrize("version", [0, 2])
def test_repaired_device_follows_the_new_family(start, server, version):
    """Máy từng thuộc gia đình có luật phiên bản 5, nay ghép đôi với gia đình khác có phiên bản thấp hơn."""
    agent = start()
    agent.cache.set("policy", {**agent.policy, "policy_version": 5})
    agent = start()
    start().link.enroll("K7M2QX4P")  # lệnh `pair` chạy ở tiến trình khác, chung file SQLite
    agent = start()
    server.set_policy(agent.policy, version, 45)
    good, server.body = server.body, {**server.body, "signature": "0" * 64}
    agent.heartbeat()
    assert limits(agent)[0] == 5  # chữ ký sai thì vẫn từ chối
    server.body = good
    agent.heartbeat()
    assert limits(agent) == (version, 45)
    server.set_policy(agent.policy, version - 1, 999)
    agent.heartbeat()
    assert limits(agent) == (version, 45)  # chỉ gói đầu tiên sau ghép đôi được miễn so phiên bản


def test_late_answer_of_old_family_does_not_use_up_the_exception(start, server):
    """Nhịp tim gửi trước khi ghép đôi lại, trả lời về sau: policy v6 của nhà cũ không được khóa mất v1 của nhà mới."""
    agent = start()
    agent.link.enroll("K7M2QX4P")
    server.set_policy(agent.policy, 5, 180)
    agent.heartbeat()
    server.set_policy(agent.policy, 6, 180)
    answer = agent.link._send

    def repair_meanwhile(method, path, body=None, token=None):
        agent.link._send = answer
        old_family = answer(method, path, body, token)
        agent.link.enroll("NEWCODE1")
        return old_family

    agent.link._send = repair_meanwhile
    agent.heartbeat()
    server.set_policy(agent.policy, 1, 45)
    agent.heartbeat()
    assert limits(agent) == (1, 45)


def test_running_service_notices_repairing(start, server):
    """Service đang chạy sẵn, người cài chạy `pair` ở cửa sổ khác: không cần khởi động lại service."""
    agent = start()
    agent.apply_policy({**agent.policy, "policy_version": 5})
    agent.link.enroll("K7M2QX4P")
    server.set_policy(agent.policy, 1, 45)
    agent.heartbeat()
    assert limits(agent) == (1, 45)
