"""Test gỡ cài đặt bằng mật khẩu phụ huynh (đề F4, NÊN CÓ).

Liên quan OSI: bản thật gửi HTTP POST /agent/uninstall (tầng 7). Test dùng server giả và lệnh Windows giả,
không gửi gói tin, không đổi gì trên máy.
Chạy: cd agent && python -m pytest test_go_cai_dat.py -v
"""

import urllib.error

import go_cai_dat
from offline_handler import NotPairedError


class Link:
    def __init__(self, error=None):
        self.error, self.calls = error, []

    def call(self, method, path, body):
        self.calls.append((method, path, body))
        if self.error:
            raise self.error


def http_error(code):
    return urllib.error.HTTPError("http://may-chu", code, "", {}, None)


def test_wrong_password_or_no_server_changes_nothing(tmp_path):
    marker = tmp_path / "da_duyet_go"
    for error, word in ((http_error(403), "Sai mật khẩu"), (http_error(429), "15 phút"),
                        (urllib.error.URLError("tắt"), "Không nối được"), (NotPairedError("x"), "chưa ghép đôi")):
        assert word in go_cai_dat.approve(Link(error), marker, ask=lambda _: "thu")
    assert not marker.exists()


def test_right_password_asks_server_once(tmp_path):
    marker, link = tmp_path / "da_duyet_go", Link()
    assert go_cai_dat.approve(link, marker, ask=lambda _: "mat-khau") is None
    assert go_cai_dat.approve(link, marker, ask=lambda _: 1 / 0) is None  # chạy lại: không hỏi nữa
    assert link.calls == [("POST", "/agent/uninstall", {"password": "mat-khau"})]
    assert "mat-khau" not in marker.read_text("utf-8")


def fake_windows(monkeypatch, delete_works=True):
    ran, service = [], {"exists": True}

    def run(*command):
        ran.append(command)
        if command[:2] == ("sc.exe", "query"):
            return (0, "STATE : 1  STOPPED") if service["exists"] else (1060, "")
        if command[:2] == ("sc.exe", "delete") and delete_works:
            service["exists"] = False
        return 0, ""

    monkeypatch.setattr(go_cai_dat, "run", run)
    return ran


def test_remove_restores_dns_before_stopping_service(tmp_path, monkeypatch):
    ran = fake_windows(monkeypatch)
    data = tmp_path / "BeDuyAI"
    (data / "private").mkdir(parents=True)
    assert go_cai_dat.remove(data, wait=lambda s: None) == []
    flat = [" ".join(c) for c in ran]
    dns = next(i for i, c in enumerate(flat) if "ResetServerAddresses" in c)
    stop = next(i for i, c in enumerate(flat) if c.startswith("sc.exe stop"))
    assert dns < stop and any(c.startswith("sc.exe delete") for c in flat)
    assert not data.exists()


def test_failed_step_keeps_approval_for_next_run(tmp_path, monkeypatch):
    fake_windows(monkeypatch, delete_works=False)
    data = tmp_path / "BeDuyAI"
    (data / "private").mkdir(parents=True)
    assert "xóa service" in go_cai_dat.remove(data, wait=lambda s: None)[0]
    assert (data / "private").exists()
