"""Kiểm thử gửi sự kiện theo lô (offline_handler.py), không cần server thật.

Chạy: cd agent && python -m pytest test_offline_handler.py -v
"""

import io
import ssl
import urllib.error

import pytest

from local_cache import LocalCache
from offline_handler import OfflineHandler

POLICY = {"policy_version": 1, "child_id": None}
BAD = "bad.example"  # server giả từ chối sự kiện có subject này


@pytest.fixture
def link(tmp_path):
    cache = LocalCache(tmp_path / "agent_cache.db")
    handler = OfflineHandler(cache, "http://server.test", "win-01", ssl.create_default_context())
    handler.requests = []  # kích thước từng lô server giả nhận được

    def fake_call(method, path, body=None):
        """Giống server thật: 1 sự kiện sai là cả lô bị 422, không lưu gì."""
        assert (method, path) == ("POST", "/agent/events")
        handler.requests.append(len(body["events"]))
        if any(e["subject"] == BAD for e in body["events"]):
            raise urllib.error.HTTPError("http://server.test/agent/events", 422, "Unprocessable Content",
                                         None, io.BytesIO(b'{"detail":[{"msg":"bad event"}]}'))
        return {"received": len(body["events"])}

    handler.call = fake_call
    yield handler
    cache.close()


def add(link, subject):
    return link.cache.add_event("win-01", POLICY, "blocked_domain", subject)["event_id"]


def sent_state(link, event_id):
    return link.cache._db.execute("SELECT sent FROM events WHERE event_id = ?", (event_id,)).fetchone()[0]


def test_bad_event_does_not_block_the_queue(link):
    good_before = [add(link, f"a{i}.example") for i in range(5)]
    bad = add(link, BAD)
    good_after = [add(link, f"b{i}.example") for i in range(5)]

    assert link.flush_events() == 10
    assert link.cache.pending_events() == []
    assert all(sent_state(link, i) == 1 for i in good_before + good_after)
    assert sent_state(link, bad) == 2

    # Lần sau không gửi lại sự kiện sai
    link.requests.clear()
    assert link.flush_events() == 0
    assert link.requests == []


def test_bad_event_in_full_batch_costs_few_requests(link):
    for i in range(99):
        add(link, f"x{i}.example")
    add(link, BAD)

    assert link.flush_events() == 99
    assert len(link.requests) <= 2 * 7 + 1  # chia đôi: khoảng 2 request mỗi tầng, 7 tầng cho 100 sự kiện


def test_network_error_keeps_events_queued(link):
    add(link, "a.example")

    def offline(method, path, body=None):
        raise urllib.error.URLError("mất mạng")

    link.call = offline
    with pytest.raises(OSError):
        link.flush_events()
    assert len(link.cache.pending_events()) == 1


def test_prune_removes_old_rejected_events(link):
    bad = add(link, BAD)
    link.flush_events()
    link.cache._db.execute(
        "UPDATE events SET body = json_set(body, '$.ts', '2000-01-01T00:00:00+00:00') WHERE event_id = ?", (bad,))
    link.cache.prune(keep_days=90)
    assert link.cache._db.execute("SELECT count(*) FROM events").fetchone()[0] == 0
