"""Agent Service - Windows Service chạy nền dưới tài khoản SYSTEM.

Liên quan OSI:
  - Ghép đôi: HTTP POST /enroll bằng mã 8 ký tự bố mẹ tạo trên web -> nhận token thiết bị.
  - Heartbeat: HTTP GET /agent/policy là tầng Application (tầng 7), gửi qua TCP (tầng 4)
    tới địa chỉ IP của server (tầng 3). Nếu server_url là https:// thì có thêm
    TLS mã hóa (tầng 6) trước khi xuống TCP.
  - Gửi sự kiện: HTTP POST /agent/events theo lô, có mạng lại thì gửi bù (xem offline_handler.py).
  - Lệnh khẩn: WebSocket, kết nối TCP luôn mở để server đẩy lệnh xuống (xem websocket_client.py).
  - API nội bộ cho Tray UI: HTTP server tại 127.0.0.1 (loopback, gói tin không ra khỏi máy).
  - DNS proxy: DNS qua UDP cổng 53 (xem dns_proxy.py).
Giao thức: HTTP/HTTPS (tới server và tới Tray UI), WebSocket (lệnh khẩn), DNS/UDP (qua dns_proxy.py).
Chức năng: tải policy, nhận lệnh khẩn -> áp dụng cho DNS proxy, bộ đếm giờ, giám sát ứng dụng
-> báo trạng thái cho Tray UI, ghi log DNS và sự kiện vào SQLite.

Cách chạy:
  python agent_service.py pair K7M2QX4P   ghép đôi với tài khoản bố mẹ (chạy 1 lần, mã lấy trên web)
  python agent_service.py console    chạy thử trong cửa sổ dòng lệnh (Ctrl+C để dừng)
  python agent_service.py install    cài thành Windows Service (cần quyền Administrator)
  python agent_service.py start | stop | remove
"""

import ctypes
import hashlib
import hmac
import itertools
import json
import logging
import os
import secrets
import sqlite3
import ssl
import sys
import threading
import time
import urllib.error
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

AGENT_DIR = Path(__file__).resolve().parent
# Service do Windows khởi động từ thư mục System32 -> chỉ cho Python chỗ tìm các file bên cạnh
sys.path.insert(0, str(AGENT_DIR))

import win32service  # noqa: E402  (pywin32)
import win32con  # noqa: E402
import win32process  # noqa: E402
import win32profile  # noqa: E402
import win32serviceutil  # noqa: E402
import win32ts  # noqa: E402

from app_monitor import AppMonitor  # noqa: E402
from dns_proxy import DnsProxy, build_rules, second_level  # noqa: E402
from group_budget import LABELS, GroupBudget  # noqa: E402
from local_cache import LocalCache  # noqa: E402
from offline_handler import SERVER_ERRORS, NotPairedError, OfflineHandler  # noqa: E402
from quota_manager import QuotaManager, ServerClock, in_schedule  # noqa: E402
from websocket_client import WsClient, ws_url  # noqa: E402

log = logging.getLogger("agent")
IDLE_LIMIT = 300        # không chạm chuột/phím quá 5 phút -> không tính giờ
UI_TIMEOUT = 15         # Tray UI im lặng quá 15 giây -> coi như Tray UI không chạy
NOTICE_REPEAT = 60      # cùng 1 miền bị chặn chỉ báo lại sau 60 giây (1 trang web hỏi DNS rất nhiều lần)
APP_SCAN_SEC = 2        # quét tiến trình mỗi 2 giây
PRUNE_SEC = 3600        # mỗi giờ xóa dữ liệu cũ 1 lần
KEEP_DAYS = 90          # đề F3: lưu hoạt động 90 ngày rồi tự xóa
DONE_COMMANDS = 5000    # nhớ 5000 mã lệnh khẩn gần nhất để không làm lại (server giữ lệnh 90 ngày: ~55 lệnh/ngày)
QUERY_REPEAT = 600      # 1 trang web hỏi DNS hàng chục lần -> mỗi tên miền chỉ ghi domain_query 1 lần / 10 phút
CLOCK_WARN_SEC = 300    # đồng hồ Windows lệch giờ server quá 5 phút -> cảnh báo (đề M6)
REQUEST_REPEAT = 300    # trẻ bấm "Xin thêm giờ" liên tục -> chỉ gửi 1 yêu cầu / 5 phút
TRAY_RESTART_SEC = 30   # Tray UI bị tắt -> service mở lại, tối đa 1 lần / 30 giây (Tray UI cần vài giây để khởi động)
OS_LOCK_REPEAT = 10     # đang khóa mà không có Tray UI -> khóa Windows, trẻ mở khóa thì 10 giây sau khóa lại
RUNDLL32 = Path(os.environ.get("SystemRoot", "C:/Windows"), "System32", "rundll32.exe")  # đường dẫn đầy đủ, không tìm theo PATH
LOCK_COMMAND = f'"{RUNDLL32}" user32.dll,LockWorkStation'
# Service chạy bằng pythonservice.exe nên sys.executable không phải python; tìm pythonw.exe (không mở cửa sổ đen)
PYTHONW = next((p for p in (Path(sys.prefix, "Scripts", "pythonw.exe"), Path(sys.prefix, "pythonw.exe"),
                            Path(sys.base_prefix, "pythonw.exe")) if p.exists()), Path("pythonw.exe"))
TRAY_COMMAND = f'"{PYTHONW}" "{AGENT_DIR / "tray_ui.py"}"'


def canonical_json(policy):
    """Chuỗi JSON 'chuẩn' (sắp xếp khóa, không khoảng trắng) để server và agent ký ra cùng 1 kết quả."""
    return json.dumps(policy, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def check_new_policy(body, key, current_version, current=None):
    """Kiểm tra policy server gửi về.

    Trả về policy mới nếu cần áp dụng, None nếu không đổi phiên bản.
    current = policy đang áp dụng, chỉ dùng để so nội dung ở phiên bản 0. Phiên bản 0 là mặc định của server
    khi bố mẹ chưa lưu luật lần nào: nội dung đổi theo bản server mà số vẫn là 0, nên khác nội dung thì phải
    nhận, nếu không agent chạy số phút khác số Dashboard hiện. Từ phiên bản 1, server tăng số sau mỗi lần
    bố mẹ lưu: cùng số mà khác nội dung chỉ có thể là gói của gia đình khác bị gửi lại -> bỏ qua.
    Ném ValueError nếu policy không hợp lệ -> giữ nguyên policy cũ.
    Toàn vẹn: server ký HMAC-SHA256(khóa bí mật, policy). Ai sửa policy trên đường truyền
    mà không có khóa thì không tạo được chữ ký đúng.
    """
    policy = body.get("policy") if isinstance(body, dict) else None
    if not isinstance(policy, dict) or not isinstance(policy.get("policy_version"), int):
        raise ValueError("thiếu policy hoặc policy_version")
    new_default = policy["policy_version"] == current_version == 0 and current is not None and policy != current
    if policy["policy_version"] <= current_version and not new_default:
        return None  # cùng phiên bản, hoặc cũ hơn (có thể là gói cũ bị gửi lại) -> giữ nguyên
    verify_hmac(policy, body.get("signature"), key)
    quota = policy.get("quota_minutes")
    if not isinstance(quota, dict) or not all(isinstance(quota.get(k), int) for k in ("weekday", "weekend")):
        raise ValueError("quota_minutes thiếu weekday/weekend")
    return policy


def flush_dns_cache():
    """Xóa bộ nhớ DNS của Windows (giống `ipconfig /flushdns`), để lần mở trang sau phải hỏi lại proxy."""
    try:
        ctypes.WinDLL("dnsapi").DnsFlushResolverCache()
    except (OSError, AttributeError) as e:
        log.warning("Không xóa được cache DNS của Windows: %s", e)


def verify_hmac(data, signature, key):
    """Ném ValueError nếu chữ ký HMAC-SHA256(khóa bí mật, data) không khớp."""
    if not key:
        raise ValueError("chưa đặt biến môi trường BEDUYAI_POLICY_KEY nên không kiểm tra được chữ ký")
    expected = hmac.new(key, canonical_json(data), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, str(signature or "")):
        raise ValueError("chữ ký HMAC sai - dữ liệu có thể đã bị sửa trên đường truyền")


def check_command(body, key):
    """Kiểm tra lệnh khẩn server đẩy xuống qua WebSocket. Ký HMAC giống policy:
    nếu server_url là http:// (chưa mã hóa), máy khác trong LAN có thể chen vào giả lệnh
    "cộng giờ"; không có khóa bí mật thì không tạo được chữ ký đúng."""
    command = body.get("command") if isinstance(body, dict) else None
    if not isinstance(command, dict) or not command.get("command_id"):
        raise ValueError("thiếu command hoặc command_id")
    verify_hmac(command, body.get("signature"), key)
    return command


def make_ssl_context(ca_file):
    """Cấu hình TLS (tầng 6) dùng chung cho HTTPS (heartbeat, sự kiện, ghép đôi) và WSS (lệnh khẩn).

    Bắt tay TLS xảy ra NGAY SAU khi mở TCP (tầng 4) và TRƯỚC byte HTTP đầu tiên (tầng 7):
    chứng chỉ sai thì bắt tay hỏng -> token, mã ghép đôi không bao giờ được gửi đi.
    Kiểm 3 thứ: CA nào ký, địa chỉ IP/tên trong server_url có nằm trong chứng chỉ (SAN) không, còn hạn không.
    """
    # HTTPS: chỉ chấp nhận TLS 1.2 trở lên. Nếu có server_ca_file thì CHỈ tin chứng chỉ đó
    # (ghim chứng chỉ - pinning), máy lạ giả làm server sẽ bị từ chối.
    # Đường dẫn tương đối tính từ thư mục agent: service chạy từ System32, không theo thư mục hiện tại.
    context = ssl.create_default_context(cafile=str(AGENT_DIR / ca_file) if ca_file else None)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context


def user_logged_on():
    """Có người đang đăng nhập ở màn hình chính không? (màn hình đăng nhập Windows thì không tính giờ)"""
    session_id = win32ts.WTSGetActiveConsoleSessionId()
    if session_id == 0xFFFFFFFF:
        return False
    return bool(win32ts.WTSQuerySessionInformation(
        win32ts.WTS_CURRENT_SERVER_HANDLE, session_id, win32ts.WTSUserName))


def run_in_user_session(command):
    """Service (SYSTEM, phiên 0, không có màn hình) chạy 1 lệnh trong phiên của người đang ngồi trước máy.

    Lệnh chạy bằng quyền của chính người đó (token của phiên), không phải SYSTEM.
    Chỉ gọi được khi là SYSTEM: WTSQueryUserToken cần quyền SeTcbPrivilege.
    """
    token = win32ts.WTSQueryUserToken(win32ts.WTSGetActiveConsoleSessionId())
    try:
        startup = win32process.STARTUPINFO()
        startup.lpDesktop = "winsta0\\default"  # màn hình tương tác, nơi người dùng nhìn thấy cửa sổ
        env = win32profile.CreateEnvironmentBlock(token, False)  # APPDATA, TEMP... của người đó, không phải SYSTEM
        handles = win32process.CreateProcessAsUser(token, None, command, None, None, False,
                                                   win32con.CREATE_UNICODE_ENVIRONMENT, env, str(AGENT_DIR), startup)
        handles[0].Close()
        handles[1].Close()
    finally:
        token.Close()


class Agent:
    def __init__(self):
        self.config = json.loads((AGENT_DIR / "config.json").read_text("utf-8"))
        self.data_dir = Path(os.environ.get("BEDUYAI_DATA_DIR", self.config["data_dir"]))
        self.data_dir.mkdir(parents=True, exist_ok=True)
        # private/: token thiết bị + dữ liệu hoạt động, chỉ SYSTEM và Administrators đọc được (README mục 5).
        # Ngoài private/ chỉ còn local_token cho Tray UI (chạy bằng tài khoản của trẻ) đọc.
        self.private_dir = self.data_dir / "private"
        self.private_dir.mkdir(exist_ok=True)
        old_cache = self.data_dir / "agent_cache.db"
        if old_cache.exists() and not (self.private_dir / "agent_cache.db").exists():
            old_cache.replace(self.private_dir / "agent_cache.db")  # bản cũ để ngoài: chuyển vào, giữ token đã ghép đôi
        # Mỗi nửa đêm sang file log mới, giữ 90 file (đề F3: lưu hoạt động 90 ngày) - log có tên miền bị chặn
        handlers = [TimedRotatingFileHandler(self.private_dir / "agent.log", when="midnight",
                                             backupCount=KEEP_DAYS, encoding="utf-8")]
        if sys.stderr:  # chạy dạng service thì không có cửa sổ dòng lệnh
            handlers.append(logging.StreamHandler())
        logging.basicConfig(level=logging.INFO, handlers=handlers,
                            format="%(asctime)s %(name)s %(levelname)s %(message)s")

        lists = json.loads((AGENT_DIR / "blocked_domains.json").read_text("utf-8"))
        self.categories = lists["categories"]  # đúng 6 nhóm bố mẹ bật/tắt
        self.bypass = lists["bypass"]          # DoH, proxy, VPN: luôn chặn (M3 mục 2, 4)
        self.cache = LocalCache(self.private_dir / "agent_cache.db")
        # Có policy đã lưu thì dùng (kể cả khi mất mạng), chưa có thì dùng mặc định 6-11 tuổi
        self.policy = self.cache.get("policy") or self.config["default_policy"]
        self.quota = QuotaManager(self.cache)
        self.budget = GroupBudget(self.cache)  # bộ đếm riêng của từng nhóm ứng dụng
        self.clock = ServerClock()
        self._clock_off = False  # đồng hồ Windows đang lệch quá ngưỡng (đã báo rồi thì không báo lại mỗi phút)
        self.dns = DnsProxy(self.config["dns_upstream"], self.config["dns_port"], self.on_domain_blocked)
        self.dns.set_rules(*build_rules(self.policy, self.categories, self.bypass["domains"]))
        self.apps = AppMonitor()

        # HTTPS/WSS: TLS 1.2+, chỉ tin CA của nhóm (xem make_ssl_context)
        self.ssl_context = make_ssl_context(self.config.get("server_ca_file"))
        self.policy_key = os.environ.get("BEDUYAI_POLICY_KEY", "").encode("utf-8")
        # Mọi request HTTP tới server đi qua đây; nó biết đang online hay offline
        self.link = OfflineHandler(self.cache, self.config["server_url"], self.config["device_id"], self.ssl_context)

        self.token = secrets.token_hex(16)  # token cục bộ, Tray UI phải gửi kèm khi hỏi trạng thái
        self.stop_event = threading.Event()
        self.ws = WsClient(ws_url(self.config["server_url"], self.config["device_id"]),
                           self.ssl_context, self.handle_command, self.stop_event, self.link.access_token,
                           self.sync_clock)
        self._notice_ids = itertools.count(1)
        self.notice = {"id": 0, "text": ""}
        self.last_blocked = None
        self._last_notice_by_rule = {}
        self.ui_seen = None   # lần cuối Tray UI hỏi trạng thái (monotonic)
        self.ui_idle = 0.0    # số giây trẻ không chạm chuột/phím (Tray UI báo)
        self.ui_pid = 0       # tiến trình của cửa sổ đang ở trước mặt trẻ (Tray UI báo)
        # Service chạy ở phiên 0; chạy console (thử nghiệm) thì ở phiên của người dùng -> không tự khóa máy
        self.as_service = win32ts.ProcessIdToSessionId(os.getpid()) == 0
        self._os_locked_at = self._tray_started_at = float("-inf")
        self._last_query = {}      # tên miền cấp hai -> lần cuối ghi domain_query (monotonic)
        self._last_request = None  # lần cuối trẻ xin thêm giờ (monotonic)
        self._scan_lock = threading.Lock()  # đang quét app: wipe_data phải chờ quét và ghi xong
        self._api = None

    # ---------- tiện ích ----------
    def notify(self, text):
        """Đặt 1 thông báo mới; Tray UI thấy id đổi sẽ hiện thông báo cho trẻ."""
        self.notice = {"id": next(self._notice_ids), "text": text}

    def add_event(self, event_type, subject, duration_sec=0, ts=None):
        self.cache.add_event(self.config["device_id"], self.policy, event_type, subject, duration_sec, ts)

    def status(self):
        return {
            **self.quota.status(),
            "policy_version": self.policy.get("policy_version"),
            "online": self.link.online,
            "notice": self.notice,
            "last_blocked": self.last_blocked,
            "groups": self.budget.status(self.policy),
        }

    # ---------- DNS proxy gọi khi chặn 1 miền ----------
    # dns_proxy.py đang giữ activity_lock khi gọi hàm này, nên không chen ngang wipe_data được
    def on_domain_blocked(self, domain, rule, category):
        now = time.monotonic()
        if now - self._last_notice_by_rule.get(rule, -NOTICE_REPEAT) < NOTICE_REPEAT:
            return  # vừa báo miền này rồi, không báo dồn dập
        self._last_notice_by_rule[rule] = now
        group = self.bypass if category == "bypass" else self.categories.get(category, {})
        label = group.get("label", "Bố mẹ tự thêm")
        self.last_blocked = {"name": domain, "reason": f"trang web nhóm {label}", "time": time.strftime("%H:%M")}
        self.notify(f"Trang {domain} bị chặn (nhóm: {label}).")
        self.add_event("blocked_domain", rule)  # subject = tên miền trong luật, không phải URL

    def log_domain_queries(self, rows, now=None):
        """Ghi sự kiện domain_query (cho báo cáo top 10 tên miền) từ các truy vấn DNS vừa qua proxy.

        rows = [(ts, domain, qtype, action)]. subject = tên miền cấp hai, vd "youtube.com".
        """
        now = time.monotonic() if now is None else now
        for ts, domain, _, action in rows:
            # Miền bị chặn đã có sự kiện blocked_domain; bỏ tên nội bộ (không có dấu chấm) và tra ngược IP
            if action == "block" or "." not in domain or domain.endswith(".arpa"):
                continue
            site = second_level(domain)
            if now - self._last_query.get(site, -QUERY_REPEAT) >= QUERY_REPEAT:
                self._last_query[site] = now
                # Giờ lúc hỏi DNS, không phải lúc ghi: bố mẹ bấm xóa ở giữa thì server vẫn nhận ra là dữ liệu cũ
                self.add_event("domain_query", site, ts=ts)

    def request_time(self):
        """Trẻ bấm "Xin thêm giờ" ở Tray UI -> sự kiện unlock_request, bố mẹ thấy trên web."""
        now = time.monotonic()
        with self.dns.activity_lock:
            if self._last_request is not None and now - self._last_request < REQUEST_REPEAT:
                return "Con vừa xin rồi, đợi bố mẹ trả lời nhé."
            self._last_request = now
            self.add_event("unlock_request", "Xin thêm 15 phút")
        return "Đã gửi lời xin thêm giờ cho bố mẹ (tới nơi trong khoảng 1 phút)."

    # ---------- giám sát ứng dụng ----------
    def scan_apps(self):
        """Đóng ứng dụng bị chặn và giải thích cho trẻ vì sao; ghi lại app mở/tắt cho báo cáo."""
        with self._scan_lock:
            self._scan_apps()

    def _scan_apps(self):
        self.apps.over = self.budget.over
        closed, started, stopped = self.apps.scan(self.policy)
        if self.tray_visible():  # không thấy biểu tượng thì không ghi app trẻ dùng (vẫn chặn app bên dưới)
            for name in started:
                self.add_event("app_start", name)
            for name, seconds in stopped:
                self.add_event("app_stop", name, seconds)  # duration_sec = tổng số giây của lần chạy đó
        for app in closed:
            reason = "ứng dụng bố mẹ chưa cho phép dùng"
            if app.get("out_of_budget"):
                reason = f"hôm nay đã dùng hết giờ của nhóm {LABELS[app['out_of_budget']]}"
            if app["renamed"]:
                reason += f" (file đã đổi tên thành {app['name']} nhưng vẫn nhận ra nhờ mã SHA-256)"
            log.info("Đóng ứng dụng %s (khớp theo %s)", app["name"], app["matched_by"])
            self.last_blocked = {"name": app["label"], "reason": reason, "time": time.strftime("%H:%M")}
            self.notify(f"Đã đóng {app['label']}: {reason}.")
            self.add_event("blocked_app", app["name"])  # subject = tên ứng dụng

    # ---------- đếm giờ ----------
    def tray_visible(self):
        """Tray UI (biểu tượng công khai) có đang chạy không: nó hỏi trạng thái 2 giây/lần."""
        return self.ui_seen is not None and time.monotonic() - self.ui_seen < UI_TIMEOUT

    def on_tray_poll(self, idle, pid=0, session=None):
        """Tray UI vừa hỏi trạng thái, kèm số giây rảnh tay và cửa sổ đang ở trước.

        session: phiên đăng nhập của Tray UI đó. Chuyển tài khoản mà không đăng xuất thì Tray UI của tài khoản cũ
        vẫn chạy ngầm. Tin nó thì tài khoản đang dùng không được mở biểu tượng, và giờ rảnh tay bị tính sai.
        """
        if session is not None and session != win32ts.WTSGetActiveConsoleSessionId():
            return
        self.ui_idle, self.ui_pid, self.ui_seen = idle, pid, time.monotonic()

    def log_dns(self, queries):
        """Ghi truy vấn DNS vừa qua proxy vào dns_log + sự kiện domain_query.

        Đề: không chạy chế độ ẩn. Trẻ không thấy biểu tượng (tắt Tray UI) -> không ghi lại trang web
        trẻ vào. Việc CHẶN vẫn giữ (dns_proxy.py), nếu không thì tắt Tray UI là thoát hết luật.
        """
        if self.tray_visible():
            self.cache.add_dns_log(queries)
            self.log_domain_queries(queries)

    def save_dns_queries(self):
        """Lấy truy vấn đang chờ trong RAM rồi ghi SQLite, liền 1 mạch: wipe_data không chen vào giữa được."""
        with self.dns.activity_lock:
            self.log_dns(self.dns.drain_queries())

    def child_is_active(self):
        """Trẻ có đang dùng máy không? Quyết định có cộng giờ hay không."""
        if self.tray_visible():
            return self.ui_idle < IDLE_LIMIT
        # Tray UI không chạy (có thể bị tắt) -> có người đăng nhập thì vẫn tính giờ
        return user_logged_on()

    def active_groups(self):
        """Nhóm ứng dụng trẻ đang dùng ngay lúc này, để cộng vào ngân sách của nhóm đó."""
        if self.quota.state not in ("ok", "warning") or not self.child_is_active():
            return set()
        groups = self.apps.groups
        if self.tray_visible():
            return {groups[self.ui_pid]} if self.ui_pid in groups else set()
        # Không có Tray UI thì không biết cửa sổ nào ở trước: tính mọi nhóm đang mở, để tắt Tray UI không thành cách né
        return set(groups.values())

    def guard_tray(self):
        """M3 mục 8: Tray UI là bên khóa Windows (LockWorkStation 2 giây/lần khi agent báo "locked"),
        nên trẻ End task Tray UI là hết khóa.

        Tray UI im lặng (không hỏi /status) mà có người đăng nhập -> service mở lại Tray UI.
        Nếu lúc đó máy đang khóa -> khóa luôn Windows (về màn hình đăng nhập) cho tới khi Tray UI chạy lại.
        Đề: luôn có biểu tượng công khai -> Tray UI mở cho cả tài khoản bố mẹ (giờ tính chung cho cả máy).
        """
        if not self.as_service or self.tray_visible() or not user_logged_on():
            return
        now = time.monotonic()
        if self.quota.state == "locked" and now - self._os_locked_at >= OS_LOCK_REPEAT:
            self._os_locked_at = now
            log.warning("Máy đang khóa mà Tray UI không chạy -> khóa Windows")
            run_in_user_session(LOCK_COMMAND)
        if now - self._tray_started_at >= TRAY_RESTART_SEC:
            self._tray_started_at = now
            log.warning("Tray UI không chạy -> mở lại")
            run_in_user_session(TRAY_COMMAND)

    def tick(self):
        with self.dns.activity_lock:  # sự kiện quota_warning, locked cũng là dữ liệu hoạt động
            self._tick()

    def _tick(self):
        old_state = self.quota.state
        for event_type, subject, duration in self.quota.tick(self.policy, self.child_is_active(), self.clock.now()):
            self.add_event(event_type, subject, duration)
            if event_type == "quota_warning":
                self.notify(f"Còn khoảng {round(duration / 60)} phút dùng máy hôm nay.")
        for group, left in self.budget.tick(self.policy, self.active_groups(), self.quota.day):
            self.add_event("quota_warning", LABELS[group], left)
            self.notify(f"Nhóm {LABELS[group]} còn khoảng {max(round(left / 60), 1)} phút hôm nay." if left
                        else f"Đã hết giờ của nhóm {LABELS[group]} hôm nay. Con vẫn dùng máy cho việc khác được.")
        state = self.quota.state
        if state != old_state and state == "grace":
            self.notify("Đã hết giờ hôm nay. Máy sẽ khóa sau 60 giây, con lưu bài lại nhé!")
        elif state != old_state and state == "locked":
            why = {"schedule": "ngoài khung giờ được dùng",
                   "parent": "bố mẹ vừa khóa máy từ xa"}.get(self.quota.reason, "đã hết giờ hôm nay")
            self.notify(f"Máy đã khóa: {why}.")

    # ---------- heartbeat tới server ----------
    def heartbeat(self):
        """Gửi HTTP GET /agent/policy tới server (mặc định 60 giây/lần).

        Request : GET /agent/policy?device_id=win-01&applied_version=3
                  Header: Authorization: Bearer <access token thiết bị, có được sau khi ghép đôi>
                  (applied_version cho server biết agent đang áp dụng phiên bản nào)
        Response: 200 + JSON {"policy": {...}, "signature": "<HMAC-SHA256 dạng hex>"}
        Đóng gói khi gửi: HTTP (tầng 7) -> [TLS mã hóa, tầng 6, nếu https]
          -> TCP tới cổng của server (tầng 4) -> IP của server (tầng 3)
          -> Ethernet/Wi-Fi (tầng 2, 1) -> switch/router trong LAN.
        Heartbeat thành công = có mạng -> gửi luôn các sự kiện đang xếp hàng (POST /agent/events).
        """
        # Đọc TRƯỚC khi hỏi server: ghép đôi xong giữa chừng thì gói đang về vẫn là của gia đình cũ
        just_paired = self.cache.get("just_paired", False)
        try:
            body = self.fetch_policy()
        except SERVER_ERRORS as e:
            # có kết nối TCP nhưng server báo lỗi (vd 401). Chưa ghép đôi thì offline_handler đã báo rồi.
            if self.link.online and not isinstance(e, NotPairedError):
                log.warning("Heartbeat bị server từ chối: %s", e)
            return  # offline: offline_handler đã ghi log, tiếp tục dùng policy trong cache
        self.check_clock()
        try:
            # Vừa ghép đôi: gói đầu tiên có chữ ký đúng được nhận dù phiên bản thấp hơn (policy của gia đình cũ)
            version = -1 if just_paired else self.policy.get("policy_version", 0)
            new_policy = check_new_policy(body, self.policy_key, version, self.policy)
        except ValueError as e:
            log.error("Từ chối policy từ server: %s", e)
        else:
            if new_policy:
                self.apply_policy(new_policy, just_paired)
                # Lần GET vừa rồi còn báo applied_version cũ -> hỏi lại ngay để server (và web
                # bố mẹ) biết đã áp bản mới, không phải chờ 60 giây tới heartbeat sau
                try:
                    self.fetch_policy()
                except SERVER_ERRORS:
                    pass  # lỗi thì heartbeat sau sẽ báo
        try:
            self.link.flush_events()
        except SERVER_ERRORS as e:
            log.warning("Gửi sự kiện lỗi: %s -> vẫn giữ trong hàng đợi, lần sau gửi lại", e)

    def check_clock(self):
        """Đề M6: mỗi nhịp tim đối chiếu đồng hồ Windows với giờ server."""
        self.sync_clock(self.link.server_date)

    def sync_clock(self, date_header):
        """Đặt lại mốc giờ server. Nhịp tim gọi (qua check_clock) và websocket_client.py gọi lúc vừa kết nối.

        Giờ server lấy ở header "Date" của HTTP response (tầng 7), chính xác tới giây. Quota và lịch dùng
        giờ này (ServerClock), nên trẻ đổi giờ Windows cũng không được thêm giờ.
        Header Date không có chữ ký HMAC: chạy http:// thì máy khác trong LAN sửa được, chạy https:// thì không.
        """
        try:
            server_utc = parsedate_to_datetime(date_header).replace(tzinfo=timezone.utc)  # HTTP luôn ghi giờ GMT
        except (TypeError, ValueError):
            return  # không có hoặc sai dạng -> giữ mốc cũ
        self.clock.sync(server_utc)
        skew = (datetime.now(timezone.utc) - server_utc).total_seconds()
        off = abs(skew) > CLOCK_WARN_SEC
        if off and not self._clock_off:
            log.warning("Đồng hồ Windows lệch %+.0f giây so với server -> tính quota và lịch theo giờ server", skew)
            self.notify(f"Đồng hồ máy đang lệch {round(abs(skew) / 60)} phút. Giờ dùng máy vẫn tính theo giờ máy chủ.")
        self._clock_off = off

    def fetch_policy(self):
        """GET /agent/policy, kèm applied_version = phiên bản agent ĐANG áp dụng và số giây đã dùng hôm nay."""
        path = (f"/agent/policy?device_id={quote(self.config['device_id'])}"
                f"&applied_version={self.policy.get('policy_version', 0)}")
        # Đề mục 4.3: nhịp tim gửi kèm quota đã dùng. usage_day là ngày bộ đếm đang đếm (giờ Việt Nam).
        day, used = self.quota.usage()
        if day:
            path += f"&used_sec={int(used)}&usage_day={day}"
        return self.link.call("GET", path)

    def apply_policy(self, policy, just_paired=False):
        self.policy = policy
        save = {"policy": policy}  # lưu lại để dùng khi mất mạng hoặc khởi động lại
        if just_paired:  # đã nhận gói đầu tiên của gia đình mới -> từ đây lại so phiên bản như thường
            save["just_paired"] = False
        self.cache.set_many(save)
        self.dns.set_rules(*build_rules(policy, self.categories, self.bypass["domains"]))
        flush_dns_cache()  # quên địa chỉ các trang vừa bị chặn
        log.info("Đã áp dụng policy phiên bản %s", policy["policy_version"])
        self.notify("Bố mẹ vừa cập nhật quy tắc dùng máy.")

    # ---------- lệnh khẩn qua WebSocket ----------
    def handle_command(self, message):
        """websocket_client.py gọi khi server đẩy lệnh xuống. Trả về mô tả kết quả, ném ValueError nếu thất bại."""
        command = check_command(message, self.policy_key)
        done = self.cache.get("done_commands", [])
        if command["command_id"] in done:
            # Server gửi lại lệnh cũ (vd sau khi kết nối lại) -> không cộng giờ 2 lần
            return "lệnh này đã áp dụng trước đó"
        mark_done = {"done_commands": (done + [command["command_id"]])[-DONE_COMMANDS:]}
        if command.get("type") == "lock_now":
            # tick() kế tiếp (<= 1 giây) chuyển sang "locked", Tray UI khóa màn hình
            self.quota.lock_now(self.clock.now(), mark_done)
            detail = "đã khóa máy"
        elif command.get("type") == "add_time":
            minutes = command.get("minutes", 15)
            if not isinstance(minutes, int) or not 1 <= minutes <= 240:
                raise ValueError("minutes phải là số nguyên từ 1 đến 240")
            self.quota.add_time(minutes * 60, self.clock.now(), mark_done)
            try:
                self.add_event("override_granted", "add_time", minutes * 60)
            except sqlite3.Error:  # giờ đã cộng rồi: báo "failed" thì bố mẹ bấm lại, thành cộng 2 lần
                log.exception("Đã cộng giờ nhưng không ghi được sự kiện override_granted")
            self.notify(f"Bố mẹ vừa cho thêm {minutes} phút.")
            detail = f"đã cộng {minutes} phút"
            if not in_schedule(self.policy, self.clock.now()):
                detail += " nhưng đang ngoài khung giờ được dùng nên máy vẫn khóa"
        elif command.get("type") == "wipe_data":
            # Bố mẹ bấm "Xóa dữ liệu của con" trên web: server đã xóa phần của server, agent xóa bộ đệm trên máy
            events, dns_rows = self.wipe_activity(mark_done)
            detail = f"đã xóa {events} sự kiện và {dns_rows} dòng nhật ký DNS trên máy"
        else:
            raise ValueError(f"không hỗ trợ lệnh {command.get('type')!r}")
        return detail

    def wipe_activity(self, mark_done):
        """Xóa dữ liệu hoạt động ở cả 3 chỗ: RAM, SQLite, agent.log. Trả về (số sự kiện, số dòng DNS) đã xóa.

        Các luồng khác đang cầm dữ liệu cũ thì phải ghi/gửi xong trước (chờ khóa), hoặc bị bỏ (forget_queries).
        Nhờ vậy khi hàm này trả về, không còn đường nào để dữ liệu cũ quay lại SQLite, RAM hay server.
        Luôn lấy khóa theo thứ tự gửi sự kiện -> quét app -> ghi hoạt động, nên không kẹt lẫn nhau (deadlock).
        SQLite xóa sau cùng, chung giao dịch với mark_done: có mã lệnh trong danh sách là mọi thứ đã xóa xong.
        Giữ nguyên: token, policy, bộ đếm quota, danh sách lệnh đã làm (bảng kv).
        """
        with self.link.flush_lock, self._scan_lock, self.dns.activity_lock:
            self.dns.forget_queries()
            self.apps.forget()
            self.last_blocked = None
            self._last_request = None
            self._last_query.clear()
            self._last_notice_by_rule.clear()
            self.clear_log()
            counts = self.cache.wipe_activity(mark_done)
            self.notify("Bố mẹ vừa xóa lịch sử dùng máy (sự kiện, nhật ký DNS) trên máy này.")
        return counts

    def clear_log(self):
        """wipe_data: agent.log có dòng "CHẶN <tên miền>" và tên app đã đóng -> xóa cùng dữ liệu hoạt động."""
        for handler in logging.getLogger().handlers:
            if isinstance(handler, logging.FileHandler) and Path(handler.baseFilename).parent == self.private_dir:
                with handler.lock:  # luồng khác đang ghi log thì chờ ghi xong rồi mới cắt file
                    if handler.stream:
                        handler.stream.seek(0)
                        handler.stream.truncate()
        for old_log in self.private_dir.glob("agent.log.*"):  # file log các ngày trước
            old_log.unlink(missing_ok=True)
        log.info("Đã xóa nhật ký theo lệnh wipe_data của bố mẹ")

    def _repeat(self, interval, func):
        """Chạy func mỗi `interval` giây (trong 1 luồng riêng) cho tới khi agent dừng."""
        while True:
            try:
                func()
            except Exception:
                log.exception("Lỗi không mong đợi trong %s", func.__name__)
            if self.stop_event.wait(interval):
                return

    def prune(self):
        self.cache.prune(KEEP_DAYS)

    # ---------- chạy / dừng ----------
    def run(self):
        """Chạy cho tới khi stop() được gọi (hoặc Ctrl+C ở chế độ console)."""
        log.info("BeDuyAI agent khởi động, policy phiên bản %s", self.policy.get("policy_version"))
        self.dns.start()
        (self.data_dir / "local_token").write_text(self.token, "utf-8")  # Tray UI đọc token ở đây
        # API nội bộ chỉ nghe trên 127.0.0.1 -> máy khác trong LAN không gọi vào được
        self._api = ThreadingHTTPServer(("127.0.0.1", self.config["local_api_port"]), LocalApiHandler)
        self._api.agent = self
        threading.Thread(target=self._api.serve_forever, daemon=True).start()
        for interval, func in ((self.config["heartbeat_interval"], self.heartbeat),
                               (APP_SCAN_SEC, self.scan_apps),
                               (PRUNE_SEC, self.prune)):
            threading.Thread(target=self._repeat, args=(interval, func), daemon=True).start()
        threading.Thread(target=self.ws.run_forever, daemon=True).start()
        try:
            while not self.stop_event.wait(1):  # mỗi giây: đếm giờ + ghi log DNS theo lô
                try:
                    self.tick()
                    self.guard_tray()
                    self.save_dns_queries()
                except Exception:
                    log.exception("Lỗi không mong đợi khi đếm giờ / ghi log DNS")
        finally:
            self.stop_event.set()
            self.quota.save()
            self.budget.save()
            self.save_dns_queries()
            self._api.shutdown()
            self.dns.stop()
            self.cache.close()
            log.info("BeDuyAI agent đã dừng")

    def stop(self):
        self.stop_event.set()


class LocalApiHandler(BaseHTTPRequestHandler):
    """API nội bộ cho Tray UI, chạy tại http://127.0.0.1:<local_api_port>.

    Request : GET /status?idle=12&pid=4321&session=2   (idle = số giây trẻ không chạm chuột/phím,
              pid = tiến trình của cửa sổ đang ở trước, chỉ dùng để đếm giờ theo nhóm,
              session = phiên đăng nhập của Tray UI)
              Header X-Agent-Token: <nội dung file local_token>
    Response: 200 + JSON trạng thái (giờ còn lại, đang khóa?, miền vừa bị chặn...)
    Request : POST /unlock-request   (trẻ bấm "Xin thêm giờ")
    Response: 200 + JSON {"message": "..."} để Tray UI hiện cho trẻ
    Token giúp chặn trang web lạ: JavaScript trên web có thể gọi tới 127.0.0.1
    nhưng không đọc được file local_token nên không có token đúng.
    """

    def token_ok(self):
        return hmac.compare_digest(self.headers.get("X-Agent-Token", "").encode(), self.server.agent.token.encode())

    def do_GET(self):
        agent = self.server.agent
        url = urlsplit(self.path)
        if not self.token_ok():
            return self.send_error(403)
        if url.path != "/status":
            return self.send_error(404)
        try:
            query = parse_qs(url.query)
            idle, pid = float(query.get("idle", ["0"])[0]), int(query.get("pid", ["0"])[0])
            session = int(query["session"][0]) if "session" in query else None
        except ValueError:
            return self.send_error(400)
        agent.on_tray_poll(idle, pid, session)
        self.send_json(agent.status())

    def do_POST(self):
        if not self.token_ok():
            return self.send_error(403)
        if self.path != "/unlock-request":
            return self.send_error(404)
        self.send_json({"message": self.server.agent.request_time()})

    def send_json(self, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass  # Tray UI hỏi 2 giây/lần, không ghi log từng request


class BeDuyAIService(win32serviceutil.ServiceFramework):
    _svc_name_ = "BeDuyAIAgent"
    _svc_display_name_ = "BeDuyAI Agent"
    _svc_description_ = ("Quản lý thời gian dùng máy và lọc web cho trẻ (BeDuyAI). "
                         "Luôn có biểu tượng công khai ở khay hệ thống.")

    def __init__(self, args):
        win32serviceutil.ServiceFramework.__init__(self, args)
        self.agent = Agent()

    def SvcStop(self):
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
        self.agent.stop()

    def SvcDoRun(self):
        self.agent.run()


def pair(code):
    """Ghép đôi máy này với tài khoản bố mẹ. Token lưu vào agent_cache.db, service đang chạy tự dùng."""
    agent = Agent()
    try:
        agent.link.enroll(code)
    except urllib.error.HTTPError as e:
        why = {400: "mã sai, hết hạn (10 phút) hoặc đã dùng -> nhờ bố mẹ tạo mã mới",
               409: "device_id này đã ghép đôi rồi -> nhờ bố mẹ gỡ máy cũ trên web"}
        print("Ghép đôi thất bại:", why.get(e.code, f"server trả lỗi HTTP {e.code}"))
    except SERVER_ERRORS as e:
        print("Không kết nối được server:", e)
    else:
        print("Ghép đôi thành công. Token đã lưu trong", agent.private_dir / "agent_cache.db")
    finally:
        agent.cache.close()


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "pair":
        pair(sys.argv[2])
    elif sys.argv[1:] == ["console"]:
        try:
            Agent().run()
        except KeyboardInterrupt:
            pass
    else:
        win32serviceutil.HandleCommandLine(BeDuyAIService)
