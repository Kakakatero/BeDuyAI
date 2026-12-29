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
import math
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

# Màu ông mặt trời ở khay hệ thống: vàng = còn giờ, cam = sắp hết, đỏ cam = hết giờ/đang khóa, xám = mất kết nối
COLORS = {"ok": "#ffc933", "warning": "#ff9a3d", "grace": "#f2683c", "locked": "#f2683c", None: "#c3cbdc"}
INK = "#1b2447"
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


def foreground_pid():
    """Mã tiến trình của cửa sổ đang ở trước (Windows API). Chỉ gửi con số này, không đọc tiêu đề hay nội dung."""
    pid = ctypes.c_ulong(0)
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    user32.GetWindowThreadProcessId.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong))
    user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(pid))
    return pid.value


def session_id():
    """Phiên đăng nhập Windows mà Tray UI này đang chạy."""
    session = ctypes.c_ulong(0)
    ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(session))
    return session.value


def fetch_status():
    """Hỏi trạng thái từ Agent Service.

    Request : GET /status?idle=12&pid=4321&session=2, header X-Agent-Token: <token đọc từ file local_token>
    Response: JSON {"state", "remaining_sec", "notice", "last_blocked", ...}
    Gói tin: HTTP (tầng 7) -> TCP cổng 47800 (tầng 4) -> IP 127.0.0.1 (tầng 3) -> loopback.
    Trả về None nếu service không chạy.
    """
    try:
        token = (DATA_DIR / "local_token").read_text("utf-8").strip()
        request = urllib.request.Request(f"{STATUS_URL}?idle={int(idle_seconds())}&pid={foreground_pid()}&session={SESSION}",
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


def remaining_text(status):
    """Số lớn dưới ông mặt trời: tính bằng phút, còn dưới 1 phút thì tính bằng giây."""
    if not status:
        return "--", "chưa có số liệu"
    seconds = int(status["remaining_sec"])
    if 0 < seconds < 60:
        return str(seconds), "giây còn lại hôm nay"
    return str(seconds // 60), "phút còn lại hôm nay"


def rounding_note(status):
    """Ghi chú dưới số phút: số đã bỏ phần giây, để không ai tưởng lần nhắc 10 phút bị trễ."""
    minutes = int((status or {}).get("remaining_sec", 0)) // 60
    return f"Đã bỏ phần giây: {minutes} là còn từ {minutes} đến gần {minutes + 1} phút." if minutes else ""


def sun_svg(status):
    """Ông mặt trời giống trên web: 12 tia tắt dần theo giờ đã dùng, hết giờ hoặc bị khóa thì ngủ."""
    s = status or {}
    lit = math.ceil(12 * min(1, s.get("remaining_sec", 0) / (s.get("limit_sec") or 1)))
    rays = ""
    for css_class in ("ray-o", "ray"):  # viền mực vẽ trước, màu cam vẽ đè lên
        for i in range(12):
            sin, cos = math.sin(i * math.pi / 6), math.cos(i * math.pi / 6)
            rays += (f'<line class="{css_class}{"" if i < lit else " off"}" x1="{120 + 84 * sin:.1f}" y1="{120 - 84 * cos:.1f}"'
                     f' x2="{120 + 108 * sin:.1f}" y2="{120 - 108 * cos:.1f}"/>')
    if s.get("state") in ("ok", "warning"):
        face = ('<circle class="eye" cx="101" cy="112" r="5.5"/><circle class="eye" cx="139" cy="112" r="5.5"/>'
                '<path class="mouth" d="M102 133q18 20 36 0"/>')
    else:
        face = '<path class="mouth" d="M93 113q8 7 16 0M131 113q8 7 16 0M108 140h24"/>'
    return (f'<svg viewBox="0 0 240 240" aria-hidden="true">{rays}<circle class="sun" cx="120" cy="120" r="64"/>'
            f'<circle class="cheek" cx="88" cy="130" r="8"/><circle class="cheek" cx="152" cy="130" r="8"/>{face}</svg>')


def groups_html(status):
    """Giờ đã dùng theo nhóm ứng dụng, chỉ hiện khi bố mẹ có đặt nhóm."""
    lines = ""
    for g in (status or {}).get("groups") or []:
        limit = "không giới hạn" if g["limit_sec"] is None else f"{g['limit_sec'] // 60} phút"
        lines += (f'<div class="line"><span>{html.escape(g["label"])}</span>'
                  f'<strong>{g["used_sec"] // 60} / {limit}</strong></div>')
    return f'<section class="tile blue">{lines}</section>' if lines else ""


def render_popup(status):
    """Ghép dữ liệu vào templates/tray_popup.html (HTML + CSS thuần, không JavaScript)."""
    page = (AGENT_DIR / "templates" / "tray_popup.html").read_text("utf-8")
    # File HTML có <link> để mở thử trực tiếp bằng trình duyệt; khi hiển thị thì nhúng CSS vào luôn
    for name in ("tray_fonts.css", "tray_style.css"):
        css = (AGENT_DIR / "templates" / name).read_text("utf-8")
        page = page.replace(f'<link rel="stylesheet" href="{name}">', f"<style>{css}</style>")
    s = status or {}
    blocked = s.get("last_blocked")
    big, unit = remaining_text(status)
    values = {
        "state_class": s.get("state", "offline"),
        "state_text": STATE_TEXT[s.get("state")],
        "big": big,
        "unit": unit,
        "note": rounding_note(status),
        "used_percent": min(100, round(100 * s.get("used_sec", 0) / (s.get("limit_sec") or 1))),
        "used": int(s["used_sec"]) // 60 if status else "--",
        "limit": f"{int(s['limit_sec']) // 60} phút" if status else "--",
        "reason": reason_text(status),
        "blocked": (f"{blocked['name']} - {blocked['reason']} (lúc {blocked['time']})"
                    if blocked else "Chưa có gì bị chặn."),
        "online": ("Đã kết nối máy chủ của bố mẹ." if s.get("online")
                   else "Chưa kết nối máy chủ, đang dùng quy tắc đã lưu trên máy."),
    }
    # html.escape: tên miền lạ không thể chèn thẻ HTML vào popup
    values = {k: html.escape(str(v)) for k, v in values.items()}
    values["sun"] = sun_svg(status)  # SVG tự vẽ, không chứa dữ liệu từ ngoài nên không escape
    values["groups"] = groups_html(status)  # đã escape bên trong
    return Template(page).safe_substitute(values)


def make_icon(state):
    """Biểu tượng khay: ông mặt trời, đổi màu theo trạng thái. Vẽ to gấp 4 rồi thu nhỏ cho nét mịn."""
    image = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    color = COLORS[state]
    for i in range(8):
        sin, cos = math.sin(i * math.pi / 4), math.cos(i * math.pi / 4)
        draw.line((128 + 92 * sin, 128 - 92 * cos, 128 + 120 * sin, 128 - 120 * cos), fill=color, width=26)
    draw.ellipse((46, 46, 210, 210), fill=color, outline=INK, width=14)
    if state in ("ok", "warning"):
        draw.ellipse((90, 98, 112, 120), fill=INK)
        draw.ellipse((144, 98, 166, 120), fill=INK)
        draw.arc((90, 100, 166, 170), 25, 155, fill=INK, width=14)
    else:  # mặt ngủ
        draw.line((84, 112, 112, 112), fill=INK, width=14)
        draw.line((144, 112, 172, 112), fill=INK, width=14)
        draw.line((108, 158, 148, 158), fill=INK, width=14)
    return image.resize((64, 64), Image.LANCZOS)


SESSION = session_id()  # không đổi trong suốt thời gian Tray UI chạy


class TrayApp:
    def __init__(self):
        self.status = None
        self.last_notice_id = None
        self.color = None
        self.popup_page = None  # nội dung popup đang mở, None nếu popup đang ẩn
        self.window = webview.create_window("BeDuyAI", html=render_popup(None), width=380, height=660,
                                            resizable=False, hidden=True)
        self.window.events.closing += self.on_closing
        self.icon = pystray.Icon("BeDuyAI", make_icon(None), "BeDuyAI", menu=pystray.Menu(
            pystray.MenuItem("Xem chi tiết", self.show_popup, default=True),
            pystray.MenuItem("Xin thêm giờ", self.ask_for_time)))

    def on_closing(self):
        # Bấm X chỉ ẩn popup; Tray UI vẫn chạy để biểu tượng công khai luôn hiện
        self.popup_page = None
        threading.Thread(target=self.window.hide, daemon=True).start()
        return False

    def show_popup(self):
        self.popup_page = render_popup(self.status)
        self.window.load_html(self.popup_page)
        self.window.show()

    def refresh_popup(self):
        """Popup đang mở thì cập nhật số. Chỉ nạp lại khi nội dung đổi (khoảng 1 phút/lần), để không nháy."""
        if self.popup_page is None:
            return
        page = render_popup(self.status)
        if page != self.popup_page:
            self.popup_page = page
            self.window.load_html(page)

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
        self.refresh_popup()
        state = status["state"] if status else None
        if COLORS[state] != self.color:
            self.color = COLORS[state]
            self.icon.icon = make_icon(state)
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
