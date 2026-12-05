"""Disposable Windows permission and real Tray termination probes; no service install/reboot."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time

import psutil

ROOT = Path(__file__).resolve().parent
SOURCE = Path(r"D:\BeDuyAI\repo\agent")
sys.path.insert(0, str(SOURCE))
os.environ["BEDUYAI_DATA_DIR"] = str(ROOT / "tray-data")
(ROOT / "tray-data").mkdir(exist_ok=True)
from agent_service import Agent
from dns_proxy import build_rules
from measure_dns import ask
from websocket_client import ws_url

output = {"mode": "Technical Support filtered medium token, not a separate child account", "cases": {}}


def save(case, data):
    output["cases"][str(case)] = data
    (ROOT / "local-results.json").write_text(json.dumps(output, ensure_ascii=False, indent=2), "utf-8")
    print(json.dumps({"case": case, **data}, ensure_ascii=False), flush=True)


def powershell(script):
    result = subprocess.run(["powershell.exe", "-NoProfile", "-Command", script], capture_output=True,
                            text=True, encoding="utf-8", errors="replace", timeout=20)
    return {"exit_code": result.returncode, "stdout": result.stdout.strip(), "stderr": result.stderr.strip()}


save("environment", {"is_admin": bool(ctypes.windll.shell32.IsUserAnAdmin()),
                     "identity": subprocess.check_output(["whoami"], text=True).strip(),
                     "service_present": powershell("Get-Service -Name BeDuyAIAgent -ErrorAction SilentlyContinue | Select-Object Name,Status | ConvertTo-Json")})

# Opening a write handle proves access without altering hosts or the user's source file.
for case, target in ((10, Path(os.environ["SystemRoot"]) / "System32/drivers/etc/hosts"),
                     (12, SOURCE / "blocked_domains.json")):
    before = hashlib.sha256(target.read_bytes()).hexdigest()
    error = None
    try:
        with target.open("r+b"):
            pass
        can_write = True
    except OSError as exc:
        can_write, error = False, repr(exc)
    after = hashlib.sha256(target.read_bytes()).hexdigest()
    assert before == after
    save(case, {"write_handle_opened": can_write, "path": str(target), "unchanged": True, "error": error,
                "limit": "Actual access check using current filtered token, not a dedicated child account"})

# Ask for a write handle to the real adapter's TCP/IP config; make no network change.
save(1, powershell("$ErrorActionPreference='Stop'; $a=Get-NetAdapter -Name 'Wi-Fi'; "
                   "$p='SYSTEM\\CurrentControlSet\\Services\\Tcpip\\Parameters\\Interfaces\\'+([guid]$a.InterfaceGuid).ToString('B'); "
                   "try {$k=[Microsoft.Win32.Registry]::LocalMachine.OpenSubKey($p,$true); "
                   "if($null -eq $k){throw 'No write handle'}; $k.Close(); 'WRITE_ALLOWED'} "
                   "catch { 'WRITE_DENIED: '+$_.Exception.Message; exit 1 }"))


def desktop_name():
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.OpenInputDesktop.restype = ctypes.c_void_p
    user32.GetUserObjectInformationW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p,
                                                ctypes.c_uint, ctypes.POINTER(ctypes.c_uint)]
    user32.CloseDesktop.argtypes = [ctypes.c_void_p]
    handle = user32.OpenInputDesktop(0, False, 1)
    if not handle:
        return f"unavailable:{ctypes.get_last_error()}"
    try:
        text, needed = ctypes.create_unicode_buffer(256), ctypes.c_uint()
        if not user32.GetUserObjectInformationW(handle, 2, text, ctypes.sizeof(text), ctypes.byref(needed)):
            return f"error:{ctypes.get_last_error()}"
        return text.value
    finally:
        user32.CloseDesktop(handle)


def kill_owned(process):
    try:
        children = psutil.Process(process.pid).children(recursive=True)
    except psutil.NoSuchProcess:
        children = []
    for child in reversed(children):
        try:
            child.kill()
        except psutil.NoSuchProcess:
            pass
    if process.poll() is None:
        process.kill()
    process.wait(timeout=10)
    psutil.wait_procs(children, timeout=5)


agent = Agent()
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
    sock.bind(("127.0.0.1", 0))
    agent.dns.port = sock.getsockname()[1]
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 47800))  # fail before starting anything if this port is already in use
agent.link.server_url = "http://127.0.0.1:47999"
agent.ws.url = ws_url(agent.link.server_url, "win-m3-isolated")
agent.policy = dict(agent.policy, quota_minutes={"weekday": 1440, "weekend": 1440}, schedule=None)
worker = threading.Thread(target=agent.run, daemon=True)
worker.start()
tray = None
try:
    deadline = time.monotonic() + 10
    while not (agent.data_dir / "local_token").exists() and time.monotonic() < deadline:
        time.sleep(0.2)
    # Only add a fresh, reserved .test name; restore our exact bytes in finally.
    domain = f"m3-{os.urandom(5).hex()}.beduyai.test"
    hosts_path = Path(os.environ["SystemRoot"]) / "System32/drivers/etc/hosts"
    hosts_before = hosts_path.read_bytes()
    marker = f"\r\n# BeDuyAI M3 disposable test\r\n127.0.0.1 {domain}\r\n".encode("ascii")
    policy = dict(agent.policy, extra_blocked_domains=[domain])
    agent.dns.set_rules(*build_rules(policy, agent.categories))
    hosts_added = False
    try:
        blocked_rcode = ask(("127.0.0.1", agent.dns.port), domain)[1]
        assert blocked_rcode == 3
        with hosts_path.open("ab") as stream:
            stream.write(marker)
        hosts_added = True
        resolved = socket.gethostbyname(domain)
        assert resolved == "127.0.0.1"
        save(10, {"status": "hosts_bypass_confirmed_on_this_machine", "is_admin": False,
                  "test_domain": domain, "agent_rcode": blocked_rcode, "windows_resolved": resolved,
                  "limit": "Reserved .test name; current filtered token, not a dedicated child account; Users has FullControl on hosts"})
    finally:
        if hosts_added:
            current = hosts_path.read_bytes()
            assert current.count(marker) == 1, "Hosts test marker unexpectedly changed"
            with hosts_path.open("wb") as stream:
                stream.write(current.replace(marker, b"", 1))
            restored = hosts_path.read_bytes()
            assert marker not in restored and restored == hosts_before, "Hosts content was not restored exactly"
            ctypes.windll.dnsapi.DnsFlushResolverCacheEntry_W(ctypes.c_wchar_p(domain))
            output["hosts_restored"] = True
        agent.dns.set_rules(*build_rules(agent.policy, agent.categories))
    tray_log = open(ROOT / "tray-process.log", "wb")
    tray = subprocess.Popen([sys.executable, str(SOURCE / "tray_ui.py")], env=os.environ.copy(),
                            stdout=tray_log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
    deadline = time.monotonic() + 30
    while agent.ui_seen is None and tray.poll() is None and time.monotonic() < deadline:
        time.sleep(0.5)
    was_seen = agent.ui_seen is not None
    before = desktop_name()
    tray_pid = tray.pid
    kill_owned(tray)
    tray = None
    # Only request locking after every Tray process launched by this probe has exited.
    if was_seen:
        agent.quota.lock_now()
        time.sleep(5)
    value = {"real_tray_polled_agent": was_seen, "tray_launcher_pid": tray_pid,
             "tray_terminated": True, "agent_state_after_lock": agent.status()["state"],
             "desktop_before": before, "desktop_after": desktop_name(),
             "dns_rcode_after_tray_killed": ask(("127.0.0.1", agent.dns.port), "facebook.com")[1],
             "limit": "Real Agent console + real Tray in current session; SYSTEM service termination not tested"}
    if was_seen:
        assert value["agent_state_after_lock"] == "locked"
        assert value["desktop_before"].lower() == value["desktop_after"].lower() == "default"
        assert value["dns_rcode_after_tray_killed"] == 3
    save(8, value)
finally:
    if tray is not None:
        kill_owned(tray)
    agent.stop()
    worker.join(timeout=15)
    assert not worker.is_alive(), "Agent worker did not stop"
    print("cleanup: agent stopped, owned Tray processes terminated", flush=True)
