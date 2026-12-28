"""MatDuel native desktop application launcher.

Serves the Stitch-designed MatDuel frontend (`web/`) backed by the FastAPI
math/agent server (`server.py`) inside a native OS window via pywebview
(Microsoft Edge WebView2 on Windows).

Run with:
    python desktop.py
"""

from __future__ import annotations

import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

APP_TITLE = "MatDuel — Material Selection & Adversarial Simulation"
WINDOW_WIDTH = 1440
WINDOW_HEIGHT = 920
MIN_WIDTH = 1024
MIN_HEIGHT = 680
STARTUP_TIMEOUT_S = 15.0
HOST = "127.0.0.1"


def find_free_port(host: str = HOST) -> int:
    """Ask the OS for an unused TCP port on localhost."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def wait_for_server(url: str, timeout_s: float = STARTUP_TIMEOUT_S) -> bool:
    """Poll the FastAPI health endpoint until the server accepts requests."""
    health_url = f"{url}/api/health"
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(health_url, timeout=1.0) as resp:
                if resp.status == 200:
                    return True
        except (urllib.error.URLError, TimeoutError, OSError):
            time.sleep(0.1)
    return False


def start_api_server_thread(port: int) -> tuple[object, threading.Thread]:
    """Start uvicorn hosting server:app on a background daemon thread."""
    import uvicorn

    from server import app as fastapi_app

    uv_config = uvicorn.Config(
        fastapi_app,
        host=HOST,
        port=port,
        log_level="warning",
        access_log=False,
    )
    uv_server = uvicorn.Server(uv_config)
    thread = threading.Thread(target=uv_server.run, name="matduel-api", daemon=True)
    thread.start()
    return uv_server, thread


def main() -> int:
    try:
        import webview  # type: ignore
    except ImportError:
        print("Error: pywebview is not installed. Run: pip install pywebview", file=sys.stderr)
        return 1

    port = find_free_port()
    url = f"http://{HOST}:{port}"
    uv_server, thread = start_api_server_thread(port)

    if not wait_for_server(url):
        uv_server.should_exit = True
        print(f"Error: MatDuel backend did not start within {STARTUP_TIMEOUT_S:.0f}s.", file=sys.stderr)
        return 1

    def _shutdown() -> None:
        uv_server.should_exit = True

    window = webview.create_window(
        title=APP_TITLE,
        url=url,
        width=WINDOW_WIDTH,
        height=WINDOW_HEIGHT,
        min_size=(MIN_WIDTH, MIN_HEIGHT),
        resizable=True,
        confirm_close=False,
    )
    window.events.closed += _shutdown

    try:
        webview.start(debug=False)
    finally:
        _shutdown()
        thread.join(timeout=3.0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
