"""Tray UI - Biểu tượng ở khay hệ thống để trẻ thấy thời gian còn lại và lý do bị chặn.

Liên quan OSI: Tray UI hỏi trạng thái từ Agent Service bằng HTTP GET (tầng 7),
đi qua TCP (tầng 4) tới địa chỉ 127.0.0.1 (tầng 3).
127.0.0.1 = địa chỉ loopback, gói tin không ra khỏi máy (không qua card mạng, router).
Giao thức: HTTP tới http://127.0.0.1:<local_api_port>/status (GET) và /unlock-request (POST), kèm token cục bộ.
Chức năng:
  - Chạy trong phiên đăng nhập của trẻ với quyền user thường, luôn hiện biểu tượng (không chạy ẩn).
  - Đổi màu biểu tượng theo trạng thái, hiện thông báo nhắc giờ / trang bị chặn.
  - Popup "Xem chi tiết" viết bằng HTML + CSS thuần (templates/), hiển thị bằng pywebview.
  - Service báo "locked" thì khóa màn hình Windows.
Vì sao tách khỏi service? Service chạy dưới SYSTEM ở phiên riêng (session 0),
không vẽ được lên màn hình của trẻ và không biết trẻ có đang chạm chuột/phím không.

Chạy: python tray_ui.py   (đặt vào Startup của tài khoản trẻ để tự chạy khi đăng nhập)
"""

import ctypes
import html
import json
import os
import threading
import time
import urllib.request
from pathlib import Path
from string import Template

import pystray
import webview
from PIL import Image, ImageDraw

AGENT_DIR = Path(__file__).resolve().parent
CONFIG = json.loads((AGENT_DIR / "config.json").read_text("utf-8"))
DATA_DIR = Path(os.environ.get("BEDUYAI_DATA_DIR", CONFIG["data_dir"]))
API_URL = f"http://127.0.0.1:{CONFIG['local_api_port']}"
STATUS_URL = API_URL + "/status"
POLL_SEC = 2

# Không đi qua proxy của trình duyệt: 127.0.0.1 là chính máy này
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

COLORS = {"ok": "#4f9a5b", "warning": "#e09a2b", "grace": "#d9534f", "locked": "#d9534f", None: "#9aa39b"}
STATE_TEXT = {
    "ok": "Đang dùng máy",
    "warning": "Sắp hết giờ",
    "grace": "Hết giờ - sắp khóa",
    "locked": "Máy đang khóa",
    None: "Không kết nối được BeDuyAI",
}


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]


def idle_seconds():
    """Số giây kể từ lần cuối trẻ chạm chuột/bàn phím (Windows API GetLastInputInfo)."""
    info = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO))
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info))
    return ((ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000


def fetch_status():
    """Hỏi trạng thái từ Agent Service.

    Request : GET /status?idle=12, header X-Agent-Token: <token đọc từ file local_token>
    Response: JSON {"state", "remaining_sec", "notice", "last_blocked", ...}
    Gói tin: HTTP (tầng 7) -> TCP cổng 47800 (tầng 4) -> IP 127.0.0.1 (tầng 3) -> loopback.
    Trả về None nếu service không chạy.
    """
    try:
        token = (DATA_DIR / "local_token").read_text("utf-8").strip()
        request = urllib.request.Request(f"{STATUS_URL}?idle={int(idle_seconds())}",
                                         headers={"X-Agent-Token": token})
        with OPENER.open(request, timeout=3) as response:
            return json.load(response)
    except (OSError, ValueError):
        return None


def send_time_request():
    """Trẻ bấm "Xin thêm giờ". Trả về câu trả lời để hiện cho trẻ.

    Request : POST /unlock-request, header X-Agent-Token (cùng đường loopback như /status)
    Service ghi sự kiện unlock_request, heartbeat kế tiếp gửi lên server -> bố mẹ thấy trên web.
    """
    try:
        token = (DATA_DIR / "local_token").read_text("utf-8").strip()
        request = urllib.request.Request(API_URL + "/unlock-request", data=b"", method="POST",
                                         headers={"X-Agent-Token": token})
        with OPENER.open(request, timeout=3) as response:
            return json.load(response)["message"]
    except (OSError, ValueError, KeyError):
        return "Không gửi được: BeDuyAI đang không chạy."


def format_duration(seconds):
    minutes, seconds = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours} giờ {minutes:02d} phút" if hours else f"{minutes} phút {seconds:02d} giây"


def reason_text(status):
    """Giải thích cho trẻ bằng lời dễ hiểu."""
    if not status:
        return "Không kết nối được với BeDuyAI Agent. Con hãy báo bố mẹ nhé."
    state = status["state"]
    if state == "locked" and status["reason"] == "schedule":
        return "Bây giờ nằm ngoài khung giờ dùng máy mà bố mẹ đã đặt."
    if state == "locked" and status["reason"] == "parent":
        return "Bố mẹ vừa khóa máy từ xa. Con nghỉ ngơi một chút nhé."
    if state == "locked":
        return "Hôm nay con đã dùng hết thời gian bố mẹ cho phép."
    if state == "grace":
        return f"Đã hết giờ. Máy sẽ khóa sau {status['grace_left_sec']} giây, con lưu bài lại nhé."
    if state == "warning":
        return "Sắp hết giờ rồi, con chuẩn bị lưu bài nhé."
    return "Con vẫn còn thời gian dùng máy hôm nay."


def render_popup(status):
    """Ghép dữ liệu vào templates/tray_popup.html (HTML + CSS thuần, không JavaScript)."""
    page = (AGENT_DIR / "templates" / "tray_popup.html").read_text("utf-8")
    css = (AGENT_DIR / "templates" / "tray_style.css").read_text("utf-8")
    # File HTML có <link> để mở thử trực tiếp bằng trình duyệt; khi hiển thị thì nhúng CSS vào luôn
    page = page.replace('<link rel="stylesheet" href="tray_style.css">', f"<style>{css}</style>")
    s = status or {}
    blocked = s.get("last_blocked")
    values = {
        "state_class": s.get("state", "offline"),
        "state_text": STATE_TEXT[s.get("state")],
        "remaining": format_duration(s["remaining_sec"]) if status else "--",
        "percent": round(100 * s.get("remaining_sec", 0) / (s.get("limit_sec") or 1)),
        "used": format_duration(s["used_sec"]) if status else "--",
        "limit": format_duration(s["limit_sec"]) if status else "--",
        "reason": reason_text(status),
        "blocked": (f"{blocked['name']} - {blocked['reason']} (lúc {blocked['time']})"
                    if blocked else "Chưa có gì bị chặn."),
        "policy_version": s.get("policy_version", "-"),
        "online": ("Đã kết nối máy chủ của bố mẹ." if s.get("online")
                   else "Chưa kết nối máy chủ, đang dùng quy tắc đã lưu trên máy."),
    }
    # html.escape: tên miền lạ không thể chèn thẻ HTML vào popup
    return Template(page).safe_substitute({k: html.escape(str(v)) for k, v in values.items()})


def make_icon(color):
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    ImageDraw.Draw(image).ellipse((4, 4, 60, 60), fill=color)
    return image


class TrayApp:
    def __init__(self):
        self.status = None
        self.last_notice_id = None
        self.color = None
        self.window = webview.create_window("BeDuyAI", html=render_popup(None), width=380, height=660,
                                            resizable=False, hidden=True)
        self.window.events.closing += self.on_closing
        self.icon = pystray.Icon("BeDuyAI", make_icon(COLORS[None]), "BeDuyAI", menu=pystray.Menu(
            pystray.MenuItem("Xem chi tiết", self.show_popup, default=True),
            pystray.MenuItem("Xin thêm giờ", self.ask_for_time)))

    def on_closing(self):
        # Bấm X chỉ ẩn popup; Tray UI vẫn chạy để biểu tượng công khai luôn hiện
        threading.Thread(target=self.window.hide, daemon=True).start()
        return False

    def show_popup(self):
        self.window.load_html(render_popup(self.status))
        self.window.show()

    def ask_for_time(self):
        self.icon.notify(send_time_request(), "BeDuyAI")

    def poll_forever(self, icon):
        try:
            icon.visible = True
        except Exception:
            os._exit(1)  # không hiện được biểu tượng công khai -> không chạy ẩn
        while True:
            self.update(fetch_status())
            time.sleep(POLL_SEC)

    def update(self, status):
        self.status = status
        state = status["state"] if status else None
        if COLORS[state] != self.color:
            self.color = COLORS[state]
            self.icon.icon = make_icon(self.color)
        self.icon.title = (f"BeDuyAI - còn {format_duration(status['remaining_sec'])}"
                           if status else STATE_TEXT[None])
        if not status:
            return
        notice = status["notice"]
        # Bỏ qua thông báo cũ lúc vừa mở Tray UI; chỉ hiện thông báo mới
        if self.last_notice_id is not None and notice["id"] != self.last_notice_id and notice["text"]:
            self.icon.notify(notice["text"], "BeDuyAI")
        self.last_notice_id = notice["id"]
        if state == "locked":
            ctypes.windll.user32.LockWorkStation()  # trẻ mở khóa lại thì 2 giây sau lại khóa


def main():
    app = TrayApp()
    app.icon.run_detached(setup=app.poll_forever)  # biểu tượng khay chạy ở luồng riêng
    webview.start()  # pywebview bắt buộc chạy ở luồng chính


if __name__ == "__main__":
    main()
