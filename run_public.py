"""Mở Bình An Mart qua Cloudflare Quick Tunnel trên Windows."""

import io
import os
from pathlib import Path
from queue import Empty, Queue
import re
import shutil
import signal
import subprocess
import sys
from threading import Thread
from time import monotonic, sleep
from urllib.request import ProxyHandler, build_opener, urlopen

from colorama import just_fix_windows_console
import qrcode


ROOT = Path(__file__).resolve().parent
VENV_PYTHON = ROOT / "venv" / "Scripts" / "python.exe"
URL_FILE = ROOT / "public_url.txt"
ORIGIN = "http://127.0.0.1:8000"
QUICK_URL = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com\b")
LOCAL_HTTP = build_opener(ProxyHandler({}))


def find_cloudflared():
    on_path = shutil.which("cloudflared")
    if on_path:
        return Path(on_path)

    for variable in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        base = os.environ.get(variable)
        if not base:
            continue
        for install_dir in ("cloudflared", "WinGet/Links", "Microsoft/WinGet/Links"):
            candidate = Path(base) / install_dir / "cloudflared.exe"
            if candidate.is_file():
                return candidate
    raise FileNotFoundError("Không tìm thấy cloudflared. Hãy cài gói Cloudflare.cloudflared bằng WinGet.")


def check_health(base_url, open_url):
    try:
        with open_url(f"{base_url}/health", timeout=3) as response:
            return response.status == 200, f"HTTP {response.status}"
    except OSError as error:
        return False, str(error)


def wait_for_health(base_url, open_url, timeout, process):
    deadline = monotonic() + timeout
    while True:
        if process.poll() is not None:
            raise RuntimeError(f"Tiến trình đã thoát với mã {process.returncode}.")
        ok, detail = check_health(base_url, open_url)
        if ok or monotonic() >= deadline:
            return ok, detail
        sleep(0.5)


def read_tunnel_log(stream, urls):
    found_url = False
    with stream:
        for line in stream:
            print(line.rstrip(), file=sys.stderr, flush=True)
            if not found_url and (match := QUICK_URL.search(line)):
                urls.put(match.group())
                found_url = True
    if not found_url:
        urls.put(None)


def wait_for_tunnel_url(urls):
    deadline = monotonic() + 60
    while monotonic() < deadline:
        try:
            url = urls.get(timeout=0.25)
        except Empty:
            continue
        if url is None:
            raise RuntimeError("cloudflared đã đóng nhật ký trước khi cấp địa chỉ HTTPS.")
        return url
    raise RuntimeError("Cloudflare chưa trả về địa chỉ HTTPS sau 60 giây.")


def show_qr(url):
    qr = qrcode.QRCode()
    qr.add_data(url)
    if sys.stdout.isatty():
        output = io.StringIO()
        # Ghi một lần để tránh xen mã QR với nhật ký của tunnel.
        qr.print_ascii(out=output, invert=True)
        print("\x1b[97;40m" + output.getvalue() + "\x1b[0m", flush=True)
    else:
        qr.print_ascii(invert=True)


def stop_process(process):
    if process is None or process.poll() is not None:
        return
    try:
        process.send_signal(signal.CTRL_BREAK_EVENT)
        process.wait(timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        process.terminate()
        process.wait()


def main():
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    sys.stderr.reconfigure(encoding="utf-8", line_buffering=True)
    just_fix_windows_console()
    signal.signal(signal.SIGBREAK, signal.default_int_handler)
    backend = None
    tunnel = None
    child_options = {"cwd": ROOT, "creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}

    try:
        cloudflared = find_cloudflared()
        URL_FILE.unlink(missing_ok=True)
        if check_health(ORIGIN, LOCAL_HTTP.open)[0]:
            print("Dùng lại FastAPI đang chạy trên cổng 8000.")
        else:
            print("Đang khởi động FastAPI trên cổng 8000…")
            backend = subprocess.Popen(
                [str(VENV_PYTHON), "-B", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
                **child_options,
            )
            ok, detail = wait_for_health(ORIGIN, LOCAL_HTTP.open, 30, backend)
            if not ok:
                raise RuntimeError(f"FastAPI chưa trả lời /health ({detail}).")

        print("Đang mở Cloudflare Quick Tunnel…")
        tunnel = subprocess.Popen(
            [str(cloudflared), "tunnel", "--url", ORIGIN, "--no-autoupdate"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            **child_options,
        )
        urls = Queue()
        Thread(target=read_tunnel_log, args=(tunnel.stdout, urls), daemon=True).start()
        url = wait_for_tunnel_url(urls)

        URL_FILE.write_text(url + "\n", encoding="utf-8")
        print(f"\nĐịa chỉ HTTPS của Bình An Mart\n{url}\n")
        show_qr(url)
        print("Đã lưu địa chỉ vào public_url.txt. Nhấn Ctrl+C để dừng.")
        ok, detail = wait_for_health(url, urlopen, 30, tunnel)
        result = "hoạt động" if ok else "chưa hoạt động"
        print(f"Kiểm tra /health qua HTTPS: {result} ({detail}).")

        while tunnel.poll() is None and (backend is None or backend.poll() is None):
            sleep(0.5)
        raise RuntimeError("Cloudflare Tunnel hoặc FastAPI đã dừng. Xem nhật ký ở trên.")
    except KeyboardInterrupt:
        print("\nĐang đóng Cloudflare Quick Tunnel…")
        return 0
    except (OSError, RuntimeError) as error:
        print(f"Lỗi: {error}", file=sys.stderr)
        return 1
    finally:
        try:
            stop_process(tunnel)
        finally:
            stop_process(backend)


if __name__ == "__main__":
    raise SystemExit(main())
