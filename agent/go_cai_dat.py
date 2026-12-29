"""Gỡ cài đặt BeDuyAI trên máy của con bằng mật khẩu phụ huynh (đề F4, NÊN CÓ).

Liên quan OSI: gửi HTTP(S) POST /agent/uninstall {"password": "..."} tới server (tầng 7, trong TLS nếu là https),
kèm access token của máy. Server kiểm mật khẩu của tài khoản bố mẹ đã ghép đôi máy này, thu hồi token và ghi
nhật ký "agent_uninstalled" (có giờ và IP). Mật khẩu không lưu lại trên máy của con.

Chạy trong cửa sổ Administrator:  python "C:\\Program Files\\BeDuyAI\\agent\\go_cai_dat.py"

Đúng mật khẩu thì script lần lượt:
  1. trả DNS của các card mạng đang trỏ về agent (127.0.0.1, ::1) về tự động
  2. dừng và xóa Windows Service, đóng biểu tượng khay
  3. xóa khóa Safe Mode và thư mục dữ liệu C:\\ProgramData\\BeDuyAI
Sai mật khẩu hoặc không nối được server thì không đổi gì trên máy.
"""

import ctypes
import getpass
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(AGENT_DIR))

from local_cache import LocalCache  # noqa: E402
from offline_handler import SERVER_ERRORS, NotPairedError, OfflineHandler  # noqa: E402

SERVICE = "BeDuyAIAgent"
SAFEBOOT = r"HKLM\SYSTEM\CurrentControlSet\Control\SafeBoot\Network" + "\\" + SERVICE
# Chỉ đụng tới card đang hỏi DNS ở agent; đặt lại cả IPv4 lẫn IPv6 của card đó
RESET_DNS = ("Get-DnsClientServerAddress | Where-Object { $_.ServerAddresses -contains '127.0.0.1' -or "
             "$_.ServerAddresses -contains '::1' } | Select-Object -ExpandProperty InterfaceIndex -Unique | "
             "ForEach-Object { Set-DnsClientServerAddress -InterfaceIndex $_ -ResetServerAddresses }; "
             "Clear-DnsClientCache")
CLOSE_TRAY = ("Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | "
              "Where-Object { $_.CommandLine -like '*tray_ui.py*' } | "
              "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")


def run(*command):
    """Chạy một lệnh Windows, trả về (mã thoát, chữ in ra)."""
    done = subprocess.run(command, capture_output=True, text=True, errors="replace")
    return done.returncode, done.stdout + done.stderr


def powershell(script):
    return run("powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script)


def approve(link, marker, ask=getpass.getpass):
    """Hỏi mật khẩu rồi nhờ server kiểm. Trả về None nếu được gỡ, ngược lại trả về lý do.

    marker: ghi lại là đã được duyệt. Token đã bị thu hồi ngay lần đầu, nên nếu một bước gỡ bị lỗi
    và phải chạy lại thì không hỏi server được nữa.
    """
    if marker.exists():
        return None
    password = ask("Mật khẩu tài khoản phụ huynh (không hiện khi gõ): ")
    try:
        link.call("POST", "/agent/uninstall", {"password": password})
    except NotPairedError:
        return "Máy này chưa ghép đôi nên không có tài khoản phụ huynh để kiểm mật khẩu."
    except urllib.error.HTTPError as e:
        return {403: "Sai mật khẩu phụ huynh.", 422: "Chưa nhập mật khẩu.",
                429: "Nhập sai quá nhiều lần, đợi 15 phút rồi thử lại."}.get(e.code, f"Server trả lỗi HTTP {e.code}.")
    except SERVER_ERRORS as e:
        return f"Không nối được server để kiểm mật khẩu: {e}"
    marker.write_text("ok", "utf-8")
    return None


def service_gone():
    return run("sc.exe", "query", SERVICE)[0] == 1060  # 1060: service không tồn tại


def remove(data_dir, wait=time.sleep):
    """Gỡ khỏi máy. Trả về danh sách bước bị lỗi (rỗng = xong hết). Chạy lại nhiều lần không sao."""
    failed = []
    if powershell(RESET_DNS)[0] != 0:  # trước khi dừng agent, để máy không mất phân giải tên miền
        failed.append("trả DNS về tự động")
    if not service_gone():
        run("sc.exe", "stop", SERVICE)
        for _ in range(30):
            if "STOPPED" in run("sc.exe", "query", SERVICE)[1]:
                break
            wait(1)
        run("sc.exe", "delete", SERVICE)
        for _ in range(10):
            if service_gone():
                break
            wait(1)
        else:
            failed.append("xóa service (đóng cửa sổ Services rồi chạy lại)")
    powershell(CLOSE_TRAY)
    if run("reg.exe", "query", SAFEBOOT)[0] == 0 and run("reg.exe", "delete", SAFEBOOT, "/f")[0] != 0:
        failed.append("xóa khóa Safe Mode")
    if not failed:  # xóa sau cùng: trong này có dấu đã được duyệt, còn lỗi thì phải giữ lại để chạy tiếp
        try:
            shutil.rmtree(data_dir)
        except FileNotFoundError:
            pass
        except OSError as e:
            failed.append(f"xóa thư mục dữ liệu ({e})")
    return failed


def main():
    if not ctypes.windll.shell32.IsUserAnAdmin():
        sys.exit("Phải mở cửa sổ Administrator rồi chạy lại.")
    from agent_service import make_ssl_context  # cùng cách kiểm chứng chỉ với agent
    config = json.loads((AGENT_DIR / "config.json").read_text("utf-8"))
    data_dir = Path(os.environ.get("BEDUYAI_DATA_DIR", config["data_dir"]))
    private = data_dir / "private"
    if not (private / "agent_cache.db").exists():
        sys.exit(f"Không thấy dữ liệu của BeDuyAI trong {data_dir}.")
    cache = LocalCache(private / "agent_cache.db")
    try:
        link = OfflineHandler(cache, config["server_url"], config["device_id"],
                              make_ssl_context(config.get("server_ca_file")))
        why = approve(link, private / "da_duyet_go")
    finally:
        cache.close()
    if why:
        sys.exit(f"Chưa gỡ. {why}")
    print("Đúng mật khẩu. Đang gỡ...")
    failed = remove(data_dir)
    if failed:
        sys.exit("Còn bước chưa xong: " + "; ".join(failed) + ". Chạy lại lệnh này để làm tiếp.")
    print("Đã gỡ xong: DNS về tự động, service và dữ liệu trên máy đã xóa.")
    print(f"Còn thư mục chương trình, xóa bằng tay sau khi đóng cửa sổ này: {AGENT_DIR}")


if __name__ == "__main__":
    main()
