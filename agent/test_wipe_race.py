"""Test wipe_data không để sót dữ liệu cũ trong RAM và không để dữ liệu cũ quay lại sau khi xóa (đề F3).

Liên quan OSI: truy vấn DNS (tầng 7) thật đi qua UDP cổng 53 (tầng 4). Test gọi thẳng DnsProxy.handle()
nên không mở socket nào; phần gửi sự kiện (HTTP POST, tầng 7) thay bằng hàm giả.
Giao thức: không có.
Chạy: cd agent && python -m pytest test_wipe_race.py -v
"""

import itertools
import json
import logging
import random
import threading
import time

import pytest

from app_monitor import track_apps
from dns_proxy import A, make_query
from test_wipe_data import agent, signed  # noqa: F401  (agent là fixture dùng chung)

_ids = itertools.count(1)


def wipe(agent):
    return agent.handle_command(signed({"command_id": f"w-{next(_ids)}", "type": "wipe_data"}))


def ask(agent, domain):
    """Trẻ mở 1 trang web: gói DNS query đi qua proxy."""
    return agent.dns.handle(make_query(b"\x12\x34", domain, A))


def saved(agent):
    """Mọi thứ về hoạt động của trẻ đang nằm trong SQLite, gộp thành 1 chuỗi để tìm tên miền."""
    rows = [agent.cache._db.execute(f"SELECT * FROM {table}").fetchall() for table in ("events", "dns_log")]
    return json.dumps(rows, ensure_ascii=False)


@pytest.fixture
def child(agent, monkeypatch):  # noqa: F811
    """Agent có Tray UI đang chạy, chặn game-a.example, mọi miền khác thì DNS thật trả lời ngay."""
    agent.dns.set_rules({"game-a.example": "game"}, set(), {})
    monkeypatch.setattr(agent.dns, "forward", lambda packet: packet)
    agent.ui_seen = float("inf")  # Tray UI luôn được coi là vừa hỏi trạng thái
    monkeypatch.setattr(agent, "tray_visible", lambda: True)
    return agent


def test_wipe_forgets_everything_in_ram(child):
    ask(child, "game-a.example")
    ask(child, "www.cu.example")
    child.log_dns(child.dns.drain_queries())  # đã ghi SQLite
    ask(child, "www.cu2.example")             # còn nằm trong RAM, chưa kịp ghi
    child.request_time()
    assert child.last_blocked["name"] == "game-a.example"
    wipe(child)
    assert child.last_blocked is None
    ram = [child.status(), list(child.dns.query_log), child._last_query, child._last_notice_by_rule]
    assert ".example" not in json.dumps(ram, ensure_ascii=False)
    child.log_dns(child.dns.drain_queries())  # nhịp ghi log kế tiếp của vòng lặp chính
    assert ".example" not in saved(child)
    assert child.cache.pending_events() == []


def test_query_waiting_for_real_dns_during_wipe_is_dropped(child, monkeypatch):
    """Trẻ mở trang trước lúc xóa, DNS thật trả lời sau lúc xóa: truy vấn đó thuộc dữ liệu đã xóa."""
    def slow_dns(packet):
        wipe(child)
        return packet

    monkeypatch.setattr(child.dns, "forward", slow_dns)
    assert ask(child, "www.cu.example")  # trẻ vẫn nhận được câu trả lời DNS
    child.log_dns(child.dns.drain_queries())
    assert ".example" not in saved(child)


def test_blocked_query_during_wipe_is_dropped(child, monkeypatch):
    """Lệnh xóa chen giữa lúc proxy quyết định chặn và lúc ghi lại: không ghi vào RAM, SQLite lẫn agent.log."""
    handler = logging.FileHandler(child.private_dir / "agent.log", encoding="utf-8")
    root = logging.getLogger()
    root.addHandler(handler)
    monkeypatch.setattr(root, "level", logging.INFO)
    decide = child.dns.decide

    def wipe_then_decide(domain):
        wipe(child)
        return decide(domain)

    monkeypatch.setattr(child.dns, "decide", wipe_then_decide)
    try:
        reply = ask(child, "game-a.example")
    finally:
        root.removeHandler(handler)
        handler.close()
    assert reply[3] & 0x0F == 3  # vẫn bị chặn (NXDOMAIN)
    assert child.last_blocked is None
    assert "game-a" not in saved(child) + json.dumps(child.status())
    assert "game-a" not in (child.private_dir / "agent.log").read_text("utf-8")


def test_activity_after_wipe_is_recorded(child):
    """Vào lại đúng trang cũ ngay sau khi xóa: là hoạt động mới, phải được ghi, không bị coi là vừa ghi rồi."""
    for _ in range(2):
        ask(child, "game-a.example")
        ask(child, "www.moi.example")
        child.log_dns(child.dns.drain_queries())
        events = [(e["type"], e["subject"]) for e in child.cache.pending_events()]
        assert events == [("blocked_domain", "game-a.example"), ("domain_query", "moi.example")]
        assert child.last_blocked["name"] == "game-a.example"
        wipe(child)


def test_wipe_keeps_everything_needed_to_run(child):
    keep = {"device_tokens": {"access_token": "a", "refresh_token": "r"}, "policy": child.policy}
    for key, value in keep.items():
        child.cache.set(key, value)
    child.handle_command(signed({"command_id": "c-lock", "type": "lock_now"}))
    child.quota.used = 100.0
    child.quota.save()
    wipe(child)
    assert {key: child.cache.get(key) for key in keep} == keep
    counter = child.cache.get("quota_counter")
    assert (counter["used"], counter["parent_lock"], child.quota.parent_lock) == (100.0, True, True)
    assert "c-lock" in child.cache.get("done_commands")
    assert child.dns.decide("game-a.example")  # vẫn chặn


def test_app_running_through_wipe_only_counts_time_after_it(child):
    now = time.monotonic()
    child.apps.running["word.exe"] = now - 3600  # mở 1 tiếng trước lúc xóa
    wipe(child)
    started, _ = track_apps(child.apps.running, {"word.exe"}, now + 2)  # lần quét kế tiếp: vẫn đang mở
    _, stopped = track_apps(child.apps.running, set(), now + 7)
    assert started == ["word.exe"]
    assert stopped == [("word.exe", 5)]  # không để lộ 1 tiếng đã xóa


def test_app_closed_just_before_wipe_leaves_nothing(child):
    """App tắt giữa lần quét cuối và lúc xóa: lần quét sau không được ghi app_stop cho app đã xóa."""
    child.apps.running["cu.exe"] = time.monotonic() - 3600
    wipe(child)
    assert track_apps(child.apps.running, set(), time.monotonic()) == ([], [])


def test_domain_event_keeps_the_time_of_the_query(child):
    """Bố mẹ bấm xóa sau lúc trẻ mở trang nhưng trước lúc agent ghi sự kiện: ghi giờ lúc ghi thì server
    tưởng là hoạt động mới (server lọc sự kiện cũ theo ts) và giữ lại."""
    old = "2026-12-28T03:00:00+00:00"
    child.log_dns([(old, "www.cu.example", "A", "allow")])
    assert [e["ts"] for e in child.cache.pending_events()] == [old]


def test_agent_killed_right_after_wipe_does_not_wipe_new_activity(child, monkeypatch):
    """Xóa xong mà agent bị tắt trước khi ghi "đã làm lệnh này": server gửi lại, hoạt động mới không bị xóa oan."""
    message = signed({"command_id": "w-crash", "type": "wipe_data"})
    with monkeypatch.context() as m:
        def killed(values):
            raise RuntimeError("giả lập agent bị tắt ngang")

        m.setattr(child.cache, "set_many", killed)
        try:
            child.handle_command(message)
        except RuntimeError:
            pass
    child.add_event("app_start", "moi.exe")
    child.handle_command(message)
    assert [e["subject"] for e in child.cache.pending_events()] == ["moi.exe"]


def run_during_wipe(child, old_job, started, release):
    """old_job đang chạy dở thì lệnh wipe_data tới từ luồng khác. Trả về sau khi cả hai xong."""
    job, wiping = threading.Thread(target=old_job), threading.Thread(target=wipe, args=(child,))
    job.start()
    assert started.wait(5)
    wiping.start()
    wiping.join(0.3)
    release.set()
    job.join(5)
    wiping.join(5)
    assert not job.is_alive() and not wiping.is_alive()


def test_app_scan_running_during_wipe_leaves_nothing(child, monkeypatch):
    started, release = threading.Event(), threading.Event()
    app = {"name": "cu.exe", "label": "Game cũ", "matched_by": "name", "renamed": False, "sha256": None}

    def slow_scan(policy):
        started.set()
        release.wait(5)
        return [app], ["cu.exe"], [("cu.exe", 60)]

    monkeypatch.setattr(child.apps, "scan", slow_scan)
    run_during_wipe(child, child.scan_apps, started, release)
    assert child.last_blocked is None
    assert "cu.exe" not in saved(child)


def test_dns_batch_being_written_during_wipe_leaves_nothing(child, monkeypatch):
    """Vòng lặp chính đã lấy lô truy vấn ra khỏi hàng chờ nhưng chưa ghi SQLite thì lệnh xóa tới."""
    started, release = threading.Event(), threading.Event()
    ask(child, "www.cu.example")
    drain = child.dns.drain_queries

    def slow_drain():
        rows = drain()
        started.set()
        release.wait(5)
        return rows

    monkeypatch.setattr(child.dns, "drain_queries", slow_drain)
    run_during_wipe(child, child.save_dns_queries, started, release)
    assert ".example" not in saved(child)


def test_event_batch_never_reaches_server_after_wipe_is_done(child, monkeypatch):
    """Lô sự kiện đọc ra trước lúc xóa phải gửi xong TRƯỚC khi agent báo "applied".

    Server chỉ lọc sự kiện cũ tới lúc nhận "applied"; lô cũ tới sau đó là dữ liệu đã xóa sống lại.
    """
    started, release, order = threading.Event(), threading.Event(), []
    child.add_event("app_start", "cu.exe")
    pending = child.cache.pending_events

    def slow_pending(limit):
        batch = pending(limit)
        started.set()
        release.wait(5)
        return batch

    monkeypatch.setattr(child.cache, "pending_events", slow_pending)
    monkeypatch.setattr(child.link, "call", lambda *args: order.append("gửi lô cũ"))
    clear_log = child.clear_log
    monkeypatch.setattr(child, "clear_log", lambda: (clear_log(), order.append("xóa xong")))
    run_during_wipe(child, child.link.flush_events, started, release)
    assert order == ["gửi lô cũ", "xóa xong"]


def test_many_dns_threads_during_wipe(child, monkeypatch):
    """8 luồng DNS + luồng ghi log chạy liên tục, xóa 15 lần: truy vấn cũ mất hết, truy vấn mới còn đủ."""
    def random_dns(packet):
        time.sleep(random.uniform(0, 0.004))
        return packet

    monkeypatch.setattr(child.dns, "forward", random_dns)
    for turn in range(15):
        wiping, wiped = threading.Event(), threading.Event()

        def browse(n):
            i = 0
            while not wiping.is_set():
                ask(child, f"a{n}-{i}.cu{turn}.example")
                i += 1
            wiped.wait(5)
            ask(child, f"b{n}.moi{turn}.example")

        def write_log():
            while not wiped.is_set():
                child.save_dns_queries()

        threads = [threading.Thread(target=browse, args=(n,)) for n in range(8)]
        threads.append(threading.Thread(target=write_log))
        for t in threads:
            t.start()
        time.sleep(0.02)
        wiping.set()
        wipe(child)
        wiped.set()
        for t in threads:
            t.join(5)
        child.save_dns_queries()
        rows = {row[1] for row in child.cache._db.execute("SELECT * FROM dns_log")}
        assert rows == {f"b{n}.moi{turn}.example" for n in range(8)}
