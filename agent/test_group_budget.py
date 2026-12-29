"""Test ngân sách giờ theo nhóm ứng dụng (đề F1, NÊN CÓ): hai bộ đếm độc lập.

Liên quan OSI: không gửi gói tin, chỉ đếm giờ và so tên tiến trình.
Giao thức: không có.
Chạy: cd agent && python -m pytest test_group_budget.py -v
"""

import json
import types

import pytest

import agent_service
import app_monitor
from agent_service import Agent
from app_monitor import AppMonitor
from group_budget import GroupBudget, find_group
from local_cache import LocalCache

SHA = "ab" * 32
POLICY = {"policy_version": 1, "blocked_apps": [], "app_budgets": [
    {"group": "study", "minutes": None, "apps": [{"name": "winword.exe"}]},
    {"group": "game", "minutes": 45, "apps": [{"name": "game.exe", "sha256": SHA}]}]}
DAY = "2026-12-29"


@pytest.fixture
def cache(tmp_path):
    c = LocalCache(tmp_path / "agent_cache.db")
    yield c
    c.close()


def use(budget, group, start, seconds, day=DAY, policy=POLICY):
    notices = []
    for i in range(seconds + 1):
        notices += budget.tick(policy, {group} if group else set(), day, mono=start + i)
    return notices


def test_two_counters_run_independently(cache):
    b = GroupBudget(cache)
    use(b, "study", 0, 600)
    use(b, "game", 600, 300)
    assert (round(b.used["study"]), round(b.used["game"])) == (600, 300)
    use(b, None, 900, 100)  # đang dùng ứng dụng khác: không nhóm nào được cộng
    assert (round(b.used["study"]), round(b.used["game"])) == (600, 300)


def test_game_runs_out_after_45_minutes_study_never(cache):
    b = GroupBudget(cache)
    use(b, "study", 0, 3 * 3600)
    assert b.over == frozenset()
    notices = use(b, "game", 3 * 3600, 45 * 60)
    assert b.over == {"game"}
    assert notices == [("game", 300), ("game", 60), ("game", 0)]


def test_short_budget_still_warns(cache):
    policy = {"app_budgets": [{"group": "game", "minutes": 3, "apps": [{"name": "game.exe"}]}]}
    assert [n[1] for n in use(GroupBudget(cache), "game", 0, 180, policy=policy)] == [179, 60, 0]


def test_counter_survives_restart_and_resets_next_day(cache):
    b = GroupBudget(cache)
    use(b, "game", 0, 45 * 60)
    b.save()
    again = GroupBudget(cache)
    assert again.tick(POLICY, set(), DAY, mono=0) == [] and again.over == {"game"}
    again.tick(POLICY, set(), "2026-12-28", mono=1)  # lùi ngày: không được thêm giờ
    assert again.over == {"game"}
    again.tick(POLICY, set(), "2026-12-30", mono=2)
    assert again.over == frozenset() and again.used == {}


def test_parent_raises_budget_reopens_group(cache):
    b = GroupBudget(cache)
    use(b, "game", 0, 45 * 60)
    more = json.loads(json.dumps(POLICY))
    more["app_budgets"][1]["minutes"] = 60
    b.tick(more, set(), DAY, mono=3000)
    assert b.over == frozenset()


def test_find_group_by_name_or_hash():
    assert find_group("WINWORD.EXE", None, POLICY)[0] == "study"
    assert find_group("bai-tap.exe", SHA, POLICY)[0] == "game"  # đổi tên file vẫn đúng nhóm
    assert find_group("chrome.exe", "cd" * 32, POLICY) is None
    assert find_group("chrome.exe", None, {}) is None           # policy của server bản cũ


class FakeProcess:
    def __init__(self, pid, name):
        self.pid, self.info, self.killed = pid, {"name": name, "exe": "D:/app/" + name}, False

    def kill(self):
        self.killed = True


def test_scan_closes_only_apps_of_the_group_out_of_time(monkeypatch):
    word, game = FakeProcess(10, "winword.exe"), FakeProcess(20, "bai-tap.exe")
    monkeypatch.setattr(app_monitor, "win32ts", types.SimpleNamespace(
        WTSGetActiveConsoleSessionId=lambda: 1, ProcessIdToSessionId=lambda pid: 1))
    monkeypatch.setattr(app_monitor.psutil, "process_iter", lambda attrs: [word, game])
    apps = AppMonitor()
    monkeypatch.setattr(apps, "file_hash", lambda path: SHA if "bai-tap" in path else "cd" * 32)
    assert apps.scan(POLICY)[0] == [] and apps.groups == {10: "study", 20: "game"}
    apps.over = {"game"}
    closed = apps.scan(POLICY)[0]
    assert (word.killed, game.killed) == (False, True)
    assert (closed[0]["out_of_budget"], closed[0]["renamed"]) == ("game", True)


@pytest.fixture
def agent(tmp_path, monkeypatch):
    monkeypatch.setenv("BEDUYAI_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(agent_service, "user_logged_on", lambda: True)
    agent = Agent()
    agent.policy = {**agent.policy, **POLICY}
    agent.apps.groups = {10: "study", 20: "game"}
    yield agent
    agent.cache.close()


def test_agent_counts_the_window_in_front(agent):
    agent.tick()
    agent.ui_seen, agent.ui_pid = agent_service.time.monotonic(), 20
    assert agent.active_groups() == {"game"}
    agent.ui_pid = 99
    assert agent.active_groups() == set()
    agent.ui_pid, agent.ui_idle = 20, 400  # rời máy quá 5 phút
    assert agent.active_groups() == set()


def test_closing_tray_does_not_stop_group_counter(agent):
    agent.tick()
    agent.ui_seen = None
    assert agent.active_groups() == {"study", "game"}


def test_child_sees_group_time_and_reason(agent):
    agent.tick()
    assert [g["label"] for g in agent.status()["groups"]] == ["Học tập", "Trò chơi"]
    agent.apps.scan = lambda policy: (
        [{"name": "game.exe", "label": "Game", "matched_by": "name", "renamed": False, "out_of_budget": "game"}], [], [])
    agent.scan_apps()
    assert "hết giờ của nhóm Trò chơi" in agent.notice["text"]
