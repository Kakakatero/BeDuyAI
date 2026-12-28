"""Kiểm thử các luật của agent: lịch, đếm giờ, so khớp tên miền, chữ ký HMAC, app mở/tắt.

Không cần server, không cần mạng, không cần quyền Administrator.
Chạy: cd agent && python -m pytest test_rules.py -v
"""

import hashlib
import hmac
from datetime import datetime

import pytest

from agent_service import canonical_json, check_new_policy, verify_hmac
from app_monitor import decide, track_apps
from dns_proxy import match_domain, second_level
from local_cache import LocalCache
from quota_manager import QuotaManager, in_schedule

MONDAY = datetime(2026, 11, 23, 10, 0)    # thứ 2, 10:00
SATURDAY = datetime(2026, 11, 28, 10, 0)  # thứ 7
POLICY = {"policy_version": 1, "quota_minutes": {"weekday": 60, "weekend": 120}, "schedule": None}
KEY = b"khoa-thu"


@pytest.fixture
def cache(tmp_path):
    c = LocalCache(tmp_path / "agent_cache.db")
    yield c
    c.close()


def use_for(quota, seconds, now=MONDAY, start=0.0):
    """Giả lập trẻ dùng máy `seconds` giây: tick mỗi 1 giây. Trả về mọi sự kiện sinh ra."""
    events = []
    for i in range(int(seconds) + 1):
        events += quota.tick(POLICY, active=True, now=now, mono=start + i)
    return events


# ---------- lịch 7 x 48 ----------
def test_no_schedule_means_always_allowed():
    assert in_schedule({"schedule": None}, MONDAY)


def test_schedule_slot_is_30_minutes():
    day = "0" * 20 + "1" + "0" * 27  # chỉ ô 20 = 10:00-10:30 được dùng
    policy = {"schedule": [day] * 7}
    assert in_schedule(policy, datetime(2026, 11, 23, 10, 29))
    assert not in_schedule(policy, datetime(2026, 11, 23, 10, 30))
    assert not in_schedule(policy, datetime(2026, 11, 23, 9, 59))


def test_outside_schedule_locks_without_counting(cache):
    quota = QuotaManager(cache)
    closed = {**POLICY, "schedule": ["0" * 48] * 7}
    quota.tick(closed, now=MONDAY, mono=0)
    quota.tick(closed, now=MONDAY, mono=5)
    assert (quota.state, quota.reason, quota.used) == ("locked", "schedule", 0)


# ---------- đếm giờ ----------
def test_weekend_uses_weekend_quota(cache):
    quota = QuotaManager(cache)
    quota.tick(POLICY, now=SATURDAY, mono=0)
    assert quota.limit == 120 * 60


def test_warnings_at_10_5_1_minutes_then_grace_then_lock(cache):
    quota = QuotaManager(cache)
    quota.tick(POLICY, now=MONDAY, mono=0)
    quota.used = 60 * 60 - 610  # còn 10 phút 10 giây
    events = use_for(quota, 610, start=1)
    warnings = [e for e in events if e[0] == "quota_warning"]
    assert len(warnings) == 3  # mỗi mốc 10/5/1 phút nhắc đúng 1 lần
    assert quota.state == "grace"
    events = use_for(quota, 61, start=1000)
    assert quota.state == "locked"
    assert ("locked", "quota", 3600) in events


def test_idle_time_is_not_counted(cache):
    quota = QuotaManager(cache)
    for i in range(100):
        quota.tick(POLICY, active=False, now=MONDAY, mono=i)
    assert quota.used == 0


def test_sleep_does_not_count_as_usage(cache):
    quota = QuotaManager(cache)
    quota.tick(POLICY, now=MONDAY, mono=0)
    quota.tick(POLICY, now=MONDAY, mono=3600)  # máy ngủ 1 giờ rồi thức dậy
    assert quota.used <= 5


def test_clock_rollback_does_not_reset_quota(cache):
    quota = QuotaManager(cache)
    use_for(quota, 100, now=MONDAY)
    quota.tick(POLICY, now=datetime(2026, 11, 22, 10, 0), mono=200)  # trẻ lùi đồng hồ về hôm qua
    assert quota.used >= 100
    quota.tick(POLICY, now=datetime(2026, 11, 24, 10, 0), mono=201)  # sang ngày mới thật
    assert quota.used <= 1  # đếm lại từ 0 (cộng 1 giây của chính tick này)


def test_clock_rollback_to_weekend_keeps_weekday_limit(cache):
    quota = QuotaManager(cache)
    use_for(quota, 100, now=MONDAY)
    quota.tick(POLICY, now=datetime(2026, 11, 22, 10, 0), mono=200)  # thứ 2 lùi về Chủ nhật
    assert quota.limit == 60 * 60  # hạn mức của ngày đang đếm (thứ 2), không phải 120 phút cuối tuần


def test_restart_keeps_used_time(cache):
    quota = QuotaManager(cache)
    use_for(quota, 100)
    quota.save()
    again = QuotaManager(cache)  # khởi động lại máy / agent
    again.tick(POLICY, now=MONDAY, mono=0)
    assert again.used >= 100


def test_parent_add_time_unlocks(cache):
    quota = QuotaManager(cache)
    quota.tick(POLICY, now=MONDAY, mono=0)
    quota.lock_now()
    quota.tick(POLICY, now=MONDAY, mono=1)
    assert (quota.state, quota.reason) == ("locked", "parent")
    quota.add_time(15 * 60)
    quota.tick(POLICY, now=MONDAY, mono=2)
    assert quota.state == "ok" and quota.limit == 75 * 60


# ---------- tên miền ----------
RULES = {"facebook.com": "social"}


def test_subdomain_is_blocked():
    assert match_domain("m.facebook.com", RULES) == "facebook.com"
    assert match_domain("a.b.facebook.com.", RULES) == "facebook.com"


def test_similar_name_is_not_blocked():
    assert match_domain("notfacebook.com", RULES) is None
    assert match_domain("facebook.com.vn", RULES) is None


def test_second_level_domain():
    assert second_level("www.youtube.com") == "youtube.com"
    assert second_level("m.vnexpress.net.") == "vnexpress.net"
    assert second_level("thi.hcmus.edu.vn") == "hcmus.edu.vn"


# ---------- chữ ký policy ----------
def signed(policy):
    return {"policy": policy, "signature": hmac.new(KEY, canonical_json(policy), hashlib.sha256).hexdigest()}


def test_valid_signature_newer_version_is_applied():
    assert check_new_policy(signed({**POLICY, "policy_version": 2}), KEY, 1)["policy_version"] == 2


def test_tampered_policy_is_rejected():
    body = signed({**POLICY, "policy_version": 2})
    body["policy"]["quota_minutes"] = {"weekday": 999, "weekend": 999}  # sửa trên đường truyền
    with pytest.raises(ValueError):
        check_new_policy(body, KEY, 1)


def test_old_or_same_version_is_ignored():
    assert check_new_policy(signed({**POLICY, "policy_version": 1}), KEY, 1) is None


def test_missing_key_rejects_everything():
    with pytest.raises(ValueError):
        verify_hmac(POLICY, "abc", b"")


# ---------- ứng dụng ----------
def test_renamed_app_is_caught_by_sha256():
    policy = {"blocked_apps": [{"name": "game.exe", "sha256": "ab" * 32}]}
    assert decide("notepad.exe", "ab" * 32, policy)[1] == "sha256"
    assert decide("notepad.exe", "cd" * 32, policy) is None


def test_app_start_and_stop_with_duration():
    running = {}
    assert track_apps(running, {"chrome.exe"}, 0) == (["chrome.exe"], [])
    assert track_apps(running, {"chrome.exe", "zalo.exe"}, 10) == (["zalo.exe"], [])
    assert track_apps(running, {"zalo.exe"}, 70) == ([], [("chrome.exe", 70)])


# ---------- ân hạn đủ 60 giây ----------
def quota_of(minutes):
    return {**POLICY, "quota_minutes": {"weekday": minutes, "weekend": minutes}}


def run_ticks(quota, policy, times, active=True):
    """Tick tại từng thời điểm trong `times`, trả về {thời điểm: trạng thái}."""
    states = {}
    for t in times:
        quota.tick(policy, active, MONDAY, t)
        states[t] = quota.state
    return states


def test_grace_is_exactly_60_seconds_after_3_minute_quota(cache):
    quota = QuotaManager(cache)
    states = run_ticks(quota, quota_of(3), range(0, 242))
    assert {t: states[t] for t in (179, 180, 181, 239, 240, 241)} == {
        179: "warning", 180: "grace", 181: "grace", 239: "grace", 240: "locked", 241: "locked"}
    assert quota.used == 180


def test_time_past_the_quota_goes_to_grace(cache):
    """Tick không đều: nhịp 178 -> 182 có 2 giây thuộc quota, 2 giây thuộc ân hạn. Khóa ở giây 240."""
    quota = QuotaManager(cache)
    run_ticks(quota, quota_of(3), list(range(0, 179)) + [182])
    assert (quota.used, quota.grace_used, quota.state) == (180, 2, "grace")
    states = run_ticks(quota, quota_of(3), [185, 190, 194, 199, 204, 209, 214, 219, 224, 229, 234, 239, 240])
    assert (states[239], states[240]) == ("grace", "locked")


def test_grace_starts_when_parent_lowers_the_limit(cache):
    """Bố mẹ giảm hạn mức xuống dưới số đã dùng: ân hạn tính từ lúc luật mới có hiệu lực, không tính giây trước đó."""
    quota = QuotaManager(cache)
    run_ticks(quota, quota_of(60), range(0, 301))
    states = run_ticks(quota, quota_of(3), range(301, 362))
    assert (states[301], states[360], states[361]) == ("grace", "grace", "locked")


def test_add_time_during_grace_gives_a_full_new_grace(cache):
    quota = QuotaManager(cache)
    run_ticks(quota, quota_of(3), range(0, 201))  # đang ân hạn được 20 giây
    assert quota.state == "grace"
    quota.add_time(60)
    states = run_ticks(quota, quota_of(3), range(201, 322))
    assert (states[201], states[259], states[260], states[319], states[320]) == (
        "warning", "warning", "grace", "grace", "locked")
    assert quota.used == 240  # 20 giây ân hạn trước đó không bị tính vào giờ dùng


def test_failed_add_time_does_not_stretch_grace(cache):
    """Lệnh cộng giờ thất bại (không ghi được ổ đĩa) ở giây 239: vẫn khóa đúng giây 240."""
    quota = QuotaManager(cache)
    run_ticks(quota, quota_of(3), range(0, 240))
    cache._db.execute("PRAGMA query_only = ON")
    with pytest.raises(Exception):
        quota.add_time(60)
    cache._db.execute("PRAGMA query_only = OFF")
    assert run_ticks(quota, quota_of(3), [240]) == {240: "locked"}


def test_parent_lock_during_grace_is_immediate(cache):
    quota = QuotaManager(cache)
    run_ticks(quota, quota_of(3), range(0, 201))
    quota.lock_now()
    quota.tick(quota_of(3), now=MONDAY, mono=201)
    assert (quota.state, quota.reason) == ("locked", "parent")


def test_leaving_schedule_during_grace_locks_immediately(cache):
    quota = QuotaManager(cache)
    run_ticks(quota, quota_of(3), range(0, 201))
    quota.tick({**quota_of(3), "schedule": ["0" * 48] * 7}, now=MONDAY, mono=201)
    assert (quota.state, quota.reason) == ("locked", "schedule")


def test_add_time_during_grace_that_is_still_not_enough(cache):
    """Hạn mức bị giảm nhiều hơn số phút cộng thêm: vẫn hết giờ, nhưng được đủ 60 giây ân hạn mới."""
    quota = QuotaManager(cache)
    run_ticks(quota, quota_of(60), range(0, 601))
    run_ticks(quota, quota_of(3), range(601, 641))
    quota.add_time(60)  # hạn mức 240 giây, đã dùng 600 giây
    states = run_ticks(quota, quota_of(3), range(644, 706))  # nhịp đầu tới trễ 4 giây
    assert (states[644], states[703], states[704]) == ("grace", "grace", "locked")
