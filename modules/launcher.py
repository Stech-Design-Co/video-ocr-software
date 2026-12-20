"""Start Video OCR as a desktop app: its own window, no terminal, and the app quits when the window closes.

The window is Microsoft Edge in app mode (no tabs or address bar; Edge ships with Windows 10/11), so
nothing extra is installed. It opens at once on a "Starting" page and switches to the app when the
server answers. Without Edge the default browser opens instead and the app keeps running.

    python modules/launcher.py      (VIDEOOCR_PORT changes the port; VIDEOOCR_NO_BROWSER=1 opens no window)
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

HOST, PORT = "127.0.0.1", int(os.environ.get("VIDEOOCR_PORT", 7860))
URL = f"http://{HOST}:{PORT}"
HOME = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "VideoOCR"  # window profile, splash page, log

SPLASH = """<!doctype html><meta charset="utf-8"><title>Video OCR</title>
<body style="margin:0;height:100vh;display:grid;place-items:center;background:#0b0f19;color:#e5e7eb;
font:20px system-ui,sans-serif;text-align:center">
<div>Starting Video OCR…<br><span style="font-size:15px;color:#9ca3af">This takes about half a minute.</span></div>
<script>(function poll(){fetch("URL",{mode:"no-cors"}).then(()=>location.replace("URL"),()=>setTimeout(poll,500))})()
</script>"""


def _in_use() -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex((HOST, PORT)) == 0


def _edge() -> str | None:
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        exe = Path(base or "") / "Microsoft" / "Edge" / "Application" / "msedge.exe"
        if base and exe.is_file():
            return str(exe)
    return None


def open_window(url: str) -> subprocess.Popen | None:
    """The app window. Its own Edge profile, with background mode off, so its process ends with the window.
    InPrivate and sync off: otherwise Edge signs the profile in to the Windows account and syncs that
    person's passwords, bookmarks and history into it."""
    edge = _edge()
    if edge is None:
        webbrowser.open(url)
        return None
    return subprocess.Popen([edge, f"--app={url}", f"--user-data-dir={HOME / 'window'}", "--inprivate",
                             "--disable-sync", "--no-first-run", "--no-default-browser-check", "--disable-background-mode",
                             "--disable-features=msEdgeStartupBoost", "--window-size=1280,880"])


def _error_box(text: str) -> None:
    import ctypes
    ctypes.windll.user32.MessageBoxW(None, text, "Video OCR", 0x10)


def _app_url() -> str:
    """The app's address with the saved light/dark theme (Gradio applies ?__theme= on load)."""
    from runtime import APP_ROOT  # light: no Gradio import
    try:
        theme = json.loads((APP_ROOT / "ui_settings.json").read_text(encoding="utf-8")).get("theme", "dark")
    except (OSError, ValueError, AttributeError):
        theme = "dark"
    return f"{URL}/?__theme={'light' if theme == 'light' else 'dark'}"


def main() -> None:
    HOME.mkdir(parents=True, exist_ok=True)
    if sys.stdout is None:  # the windowed exe has no console: keep the output in a log instead
        sys.stdout = sys.stderr = open(HOME / "app.log", "w", encoding="utf-8", buffering=1)
    show = not os.environ.get("VIDEOOCR_NO_BROWSER")
    if _in_use():  # already running: just show it
        if show:
            open_window(_app_url())
        return
    win = None
    if show:
        splash = HOME / "starting.html"
        splash.write_text(SPLASH.replace("URL", _app_url()), encoding="utf-8")
        win = open_window(splash.as_uri())
    try:
        import app
        app.launch(PORT)
    except Exception as e:
        _error_box(f"Video OCR could not start:\n{e}\n\nDetails: {HOME / 'app.log'}")
        raise
    if win is None:  # no window to watch: run until the process is stopped
        while True:
            time.sleep(3600)
    win.wait()
    os._exit(0)  # closes the server; the model runner dies with the app (job object)


if __name__ == "__main__":
    main()
