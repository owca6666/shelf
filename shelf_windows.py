"""Starts Shelf as a Windows app: a private server on this computer plus a window to use it in.

Closing the window stops the app. Opening it again while it is running shows another window.
"""
import ctypes
import json
import os
import socket
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "Shelf"
PORTS = range(8420, 8430)


def message(text: str) -> None:
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(None, text, "Shelf", 0x10)
    else:
        print(text, file=sys.__stderr__)


def running_on(port: int) -> bool:
    """True if Shelf already runs there and will stay up for a new window."""
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    base = f"http://127.0.0.1:{port}/api/"
    try:
        with direct.open(base + "health", timeout=1.5) as r:
            data = json.load(r)
        if data.get("app") != "shelf" or data.get("desktop") is not True:
            return False
        with direct.open(urllib.request.Request(base + "window", method="POST", headers={"X-Shelf": "1"}), timeout=1.5) as r:
            return json.load(r).get("ready") is True
    except (OSError, ValueError, AttributeError):
        return False


def claim(port: int) -> socket.socket | None:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if sys.platform == "win32":
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", port))
        return s
    except OSError:
        s.close()
        return None


def show(port: int) -> None:
    """A clean app window in Edge, which every Windows 11 PC has; otherwise the default browser."""
    url = f"http://127.0.0.1:{port}/"
    if os.environ.get("SHELF_NO_WINDOW"):
        return
    for root in ("ProgramFiles(x86)", "ProgramFiles"):
        edge = Path(os.environ.get(root) or "") / "Microsoft" / "Edge" / "Application" / "msedge.exe"
        if edge.is_file():
            try:
                subprocess.Popen([str(edge), f"--app={url}"], close_fds=True)
                return
            except OSError:
                break
    webbrowser.open(url)


def main() -> None:
    for port in PORTS:
        if running_on(port):
            return show(port)

    HOME.mkdir(parents=True, exist_ok=True)
    log = HOME / "shelf.log"
    if log.exists() and log.stat().st_size > 2_000_000:
        log.replace(HOME / "shelf.old.log")
    # pythonw has no console, so anything printed must go to a file.
    sys.stdout = sys.stderr = open(log, "a", encoding="utf-8", buffering=1)

    os.environ.setdefault("DATA_DIR", str(HOME / "data"))
    os.environ["SHELF_DESKTOP"] = "1"
    os.environ.setdefault("WEB_DIR", str(HERE / "web"))
    sys.path.insert(0, str(HERE))
    import uvicorn

    from app.main import app, windows

    # A copy that is just closing may hold the usual port for a moment. Staying on one port keeps the saved theme.
    port, sock = PORTS[0], claim(PORTS[0])
    for _ in range(20):
        if sock:
            break
        time.sleep(0.25)
        sock = claim(port)
    if not sock:
        port, sock = next(((p, s) for p in PORTS if (s := claim(p))), (0, None))
    if not sock:
        raise RuntimeError("Ports 8420 to 8429 are all in use by other programs.")
    server = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False, timeout_graceful_shutdown=1))
    app.state.server = server

    def open_when_ready():
        while not server.started and not server.should_exit:
            time.sleep(0.1)
        if server.started:
            show(port)
        # If no window ever appears, do not linger unseen.
        time.sleep(120)
        if not windows.ever:
            server.should_exit = True

    def close_promptly():
        while not server.should_exit:
            time.sleep(0.25)
        # Give running work a moment. Saved data is safe either way: every change is one complete transaction.
        time.sleep(4)
        os._exit(0)

    threading.Thread(target=open_when_ready, daemon=True).start()
    threading.Thread(target=close_promptly, daemon=True).start()
    server.run(sockets=[sock])
    if not server.started:
        raise RuntimeError("The app could not start.")


if __name__ == "__main__":
    try:
        main()
    except BaseException as e:
        if isinstance(e, SystemExit) and not e.code:
            raise
        traceback.print_exc()
        message(f"Shelf could not start.\n\n{e}\n\nDetails are in {HOME / 'shelf.log'}")
        sys.exit(1)
