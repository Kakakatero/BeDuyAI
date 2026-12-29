"""Test popup của trẻ: đang mở thì số tự cập nhật, đang ẩn thì không nạp gì.

Liên quan OSI: không gửi gói tin, chỉ kiểm nội dung HTML hiển thị.
Giao thức: không có.
Chạy: cd agent && python -m pytest test_tray_popup.py -v
"""

import types

from tray_ui import TrayApp, render_popup


def status(used):
    return {"state": "ok", "reason": "", "remaining_sec": 7200 - used, "limit_sec": 7200, "used_sec": used,
            "online": True, "last_blocked": None, "notice": {"id": 1, "text": ""},
            "groups": [{"label": "Trò chơi", "used_sec": used, "limit_sec": 180}]}


def make_app():
    app = TrayApp.__new__(TrayApp)  # không tạo cửa sổ và biểu tượng thật
    app.pages = []
    app.window = types.SimpleNamespace(load_html=app.pages.append, show=lambda: None, hide=lambda: None)
    app.icon = types.SimpleNamespace(icon=None, title="", notify=lambda *a: None)
    app.status, app.last_notice_id, app.color, app.popup_page = None, None, None, None
    return app


def test_open_popup_follows_the_clock():
    app = make_app()
    app.update(status(30))
    assert app.pages == []  # popup đang ẩn
    app.show_popup()
    app.update(status(32))  # chưa sang phút mới: không nạp lại
    assert len(app.pages) == 1
    app.update(status(65))
    assert len(app.pages) == 2 and "1 / 3 phút" in app.pages[-1]


def test_closed_popup_is_not_reloaded():
    app = make_app()
    app.update(status(30))
    app.show_popup()
    app.on_closing()
    app.update(status(65))
    assert len(app.pages) == 1


def test_note_explains_dropped_seconds():
    page = render_popup(status(7200 - 650))  # còn 10 phút 50 giây
    assert "10 là còn từ 10 đến gần 11 phút" in page
    assert "Đã bỏ phần giây" not in render_popup(status(7200 - 40))  # dưới 1 phút đã hiện bằng giây
    assert "Đã bỏ phần giây" not in render_popup(None)
