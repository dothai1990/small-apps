"""Khởi động UI: dọn server cũ, chạy server mới ẩn, mở trình duyệt.

Bấm shortcut hai lần liên tiếp là chuyện thường, và server cũ giữ cổng khiến bản
mới chết ngay lúc bind — im lặng, không thấy cửa sổ nào báo. Nên phải dọn trước.

Dọn theo hai nấc: xin nghỉ tử tế qua /api/shutdown trước, còn cứng đầu thì mới
kết liễu theo PID. CHỈ giết tiến trình đang giữ đúng cổng của mình.
"""
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PORT = 8765
HOST = "127.0.0.1"
BASE = f"http://{HOST}:{PORT}"

_NETSTAT_LINE = re.compile(r"^\s*TCP\s+\S+:(\d+)\s+\S+\s+LISTENING\s+(\d+)\s*$")


def pids_on_port(netstat_output: str, port: int) -> list:
    """Lọc PID đang LISTENING đúng cổng. Tách riêng để test được không cần mạng."""
    out = []
    for line in netstat_output.splitlines():
        m = _NETSTAT_LINE.match(line)
        if m and int(m.group(1)) == port:
            pid = int(m.group(2))
            if pid and pid not in out:
                out.append(pid)
    return out


def _listening_pids(port: int) -> list:
    try:
        res = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True,
                             text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        return []
    return pids_on_port(res.stdout or "", port)


def _ask_to_quit() -> bool:
    try:
        req = urllib.request.Request(f"{BASE}/api/shutdown", data=b"", method="POST")
        urllib.request.urlopen(req, timeout=3).read()
        return True
    except (urllib.error.URLError, OSError):
        return False


def stop_existing(port: int = PORT) -> list:
    """Trả danh sách PID đã phải kết liễu (rỗng nghĩa là không có gì chạy)."""
    if not _listening_pids(port):
        return []
    _ask_to_quit()
    for _ in range(10):                       # cho tối đa 2 giây để tự thoát
        time.sleep(0.2)
        if not _listening_pids(port):
            return []

    killed = []
    for pid in _listening_pids(port):
        subprocess.run(["taskkill", "/F", "/PID", str(pid)],
                       capture_output=True, text=True)
        killed.append(pid)
    time.sleep(0.5)
    return killed


def start_server() -> subprocess.Popen:
    env_python = Path(sys.executable)
    # pythonw = không cửa sổ console. Không có thì dùng python kèm cờ ẩn cửa sổ.
    pythonw = env_python.with_name("pythonw.exe")
    exe = str(pythonw if pythonw.exists() else env_python)

    flags = 0
    if hasattr(subprocess, "CREATE_NO_WINDOW"):
        flags |= subprocess.CREATE_NO_WINDOW
    if hasattr(subprocess, "DETACHED_PROCESS"):
        flags |= subprocess.DETACHED_PROCESS

    import os
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    return subprocess.Popen([exe, "-m", "newsradio.ui", "--host", HOST,
                             "--port", str(PORT)],
                            cwd=str(ROOT), env=env, creationflags=flags,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def wait_until_up(timeout: float = 25.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{BASE}/api/status", timeout=2) as r:
                json.loads(r.read().decode("utf-8"))
                return True
        except (urllib.error.URLError, OSError, ValueError):
            time.sleep(0.4)
    return False


def main() -> int:
    killed = stop_existing()
    if killed:
        print(f"đã dừng server cũ (PID {', '.join(map(str, killed))})")
    start_server()
    if not wait_until_up():
        print("server không lên sau 25 giây — chạy tay để xem lỗi:\n"
              f'  cd "{ROOT}" && PYTHONPATH=src python -m newsradio.ui')
        return 1
    webbrowser.open(BASE)
    print(f"NewsRadio UI: {BASE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
