"""Lanzador de escritorio nativo (pywebview) y servidor FastAPI para Benchline Geophys."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from typing import Any

import uvicorn

from geophys import __version__
from geophys.api.server import create_app

_DEVNULL_STREAMS: list[Any] = []


def ensure_stdio() -> bool:
    has_console = sys.stdout is not None and sys.stderr is not None
    if sys.stdout is None:
        so = open(os.devnull, "w", encoding="utf-8")
        _DEVNULL_STREAMS.append(so)
        sys.stdout = so
    if sys.stderr is None:
        se = open(os.devnull, "w", encoding="utf-8")
        _DEVNULL_STREAMS.append(se)
        sys.stderr = se
    return has_console


def resolve_uvicorn_log_config(has_console: bool | None = None) -> dict[str, Any] | None:
    if has_console is None:
        has_console = sys.stdout is not None and sys.stderr is not None
    if not has_console or not hasattr(sys.stderr, "isatty"):
        return None
    return uvicorn.config.LOGGING_CONFIG


def _find_free_port(preferred: int = 8774) -> int:
    for p in [preferred, 0]:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", p))
                return int(s.getsockname()[1])
            except OSError:
                continue
    return 8774


def _wait_health(url: str, timeout_s: float = 15.0) -> None:
    deadline = time.time() + timeout_s
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    while time.time() < deadline:
        try:
            with opener.open(url + "api/health", timeout=1.0) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.15)


def _open_browser_app(url: str) -> None:
    _wait_health(url)
    if sys.platform == "darwin":
        for app_name in ("Google Chrome", "Microsoft Edge", "Safari"):
            try:
                args = ["open", "-a", app_name, "--args", f"--app={url}"] if app_name != "Safari" else ["open", url]
                if subprocess.run(["open", "-Ra", app_name], capture_output=True).returncode == 0:
                    subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return
            except OSError:
                pass
    webbrowser.open(url)


def main() -> None:
    has_console = ensure_stdio()
    no_window = "--no-window" in sys.argv or os.environ.get("GEOPHYS_NO_WINDOW") == "1"
    port = _find_free_port(8774)
    url = f"http://127.0.0.1:{port}/"
    app = create_app()

    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        log_config=resolve_uvicorn_log_config(has_console),
    )
    server = uvicorn.Server(config)

    if no_window:
        server.run()
        return

    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    _wait_health(url)

    try:
        import webview

        webview.create_window(
            f"Benchline Geophys v{__version__} — Geofísica Aplicada (SEV · ERT · Sísmica · MASW)",
            url,
            width=1420,
            height=890,
            min_size=(1060, 680),
        )
        webview.start()
    except Exception:
        _open_browser_app(url)
        try:
            while th.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
    finally:
        server.should_exit = True


if __name__ == "__main__":
    main()
