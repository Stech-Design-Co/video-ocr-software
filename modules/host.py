"""host - the engine process behind the Windows app: commands in on stdin, replies and events out on stdout.

One JSON object per line, UTF-8. A command is {"id": n, "cmd": name, ...}; its reply repeats the id and has
"ok": true with the result, or "ok": false with "error" (and "busy": true when a scan or download is in the
way). Events are {"event": name, ...} with no id. Paths must be absolute: this process may live in a
different folder from the app. It exits when stdin closes, so it never outlives the app.
"""
from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path

# Before any other import: keep the real stdin and stdout for messages. Everything else that prints
# (libraries, child processes) goes to stderr, where the app keeps a log: one stray print would break the
# channel. Child processes get an empty stdin: on Windows they freeze at start if they inherit the one
# main() is waiting on.
_IN = os.fdopen(os.dup(0), "r", encoding="utf-8")
os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
_OUT = os.fdopen(os.dup(1), "w", encoding="utf-8", newline="\n")
os.dup2(2, 1)
sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
sys.stdout = sys.stderr

import models  # noqa: E402
import session  # noqa: E402
import uistate  # noqa: E402
from config import LOCAL_MODELS, Config, FilterName  # noqa: E402

PROTOCOL = 1
VERSION = "10.0.0"
SESSION = session.Session()
_LOCK = threading.Lock()
_DOWNLOAD = threading.Lock()  # held while a model downloads


def send(message: dict) -> None:
    line = json.dumps(message, ensure_ascii=False)
    with _LOCK:
        _OUT.write(line + "\n")
        _OUT.flush()


def _abs(path: str) -> str:
    if not Path(path).is_absolute():
        raise ValueError(f"Not a full path: {path!r}")
    return path


def _run_path(path: str) -> Path:
    """A run folder in the form Windows takes at any length (its usual limit is 260 characters)."""
    path = os.path.abspath(_abs(path))
    if path.startswith("\\\\?\\"):
        return Path(path)
    return Path("\\\\?\\UNC" + path[1:] if path.startswith("\\\\") else "\\\\?\\" + path)


def _config(values: dict) -> Config:
    cfg = session.config_from_dict(values)
    _abs(cfg.outputs_dir)
    _abs(cfg.models_dir)
    return cfg


def _defaults() -> dict:
    cfg = Config()
    out = {k: v for k, v in vars(cfg).items() if k not in ("validation", "filter_params")}
    return {**out, **{f"validation.{k}": v for k, v in vars(cfg.validation).items()}}


# --- commands: each takes the message and returns the reply's fields -----------------------------
def hello(m):
    if m.get("protocol") != PROTOCOL:
        raise ValueError(f"The app speaks protocol {m.get('protocol')}, the engine {PROTOCOL}. Unpack the whole zip again.")
    return {"protocol": PROTOCOL, "version": VERSION, "defaults": _defaults(), "models": list(LOCAL_MODELS),
            "filters": list(FilterName.__args__)}


def health(m):
    return {"gpu": session.gpu_name(), "problems": session.health(_abs(m["models_dir"]), m["reader"], m["judge"])}


def scan_start(m):
    videos = [Path(_abs(v)) for v in m["videos"]]
    if not videos:
        raise ValueError("No video selected.")
    SESSION.start(videos, _config(m["config"]), lambda event, data: send({"event": f"scan.{event}", **data}))
    return {}


def scan_cancel(m):
    SESSION.cancel()
    return {}


def scan_continue(m):
    SESSION.resume()
    return {}


def scan_save_partial(m):
    path = SESSION.save_partial()
    return {"sheet": str(path) if path else None}


def scan_discard_partial(m):
    SESSION.discard_partial()
    return {}


def gpu_check(m):
    mark, _, text = SESSION.check_gpu(_config(m["config"])).partition(" ")  # v9.5.9's text starts with a colored emoji; the window draws its own icon
    return {"good": mark == "🟢", "verdict": text}


def models_status(m):
    return {"rows": models.status(_abs(m["models_dir"]))}


def models_download(m):
    folder, name = _abs(m["models_dir"]), m["model"]
    if not _DOWNLOAD.acquire(blocking=False):
        raise session.Busy("Another model is downloading.")
    try:
        models.download(folder, name, lambda done, total: send(
            {"event": "models.progress", "model": name, "done": done, "total": total}))
    finally:
        _DOWNLOAD.release()
    return {"rows": models.status(folder)}


def models_delete(m):
    folder = _abs(m["models_dir"])
    if not _DOWNLOAD.acquire(blocking=False):
        raise session.Busy("A model is downloading.")
    try:
        SESSION.remove_model(folder, m["model"])
    finally:
        _DOWNLOAD.release()
    return {"rows": models.status(folder)}


def runs_list(m):
    return {"runs": [{"name": p.name, "path": str(p)} for p in uistate.list_runs(Path(_abs(m["outputs_dir"])))]}


def runs_open(m):
    """The runs in a folder from anywhere: the folder itself, or those inside it."""
    return {"runs": [{"name": p.name, "path": str(p)} for p in uistate.open_folder(_run_path(m["folder"]))]}


def runs_load(m):
    rows = uistate.run_rows(_run_path(m["run"]))
    there = {p.name for p in (_run_path(m["run"]) / "all_frames").glob("*")}
    return {"rows": [{**r, "frame": str(r["frame"])} for r in rows],
            "missing": sum(r["frame"].name not in there for r in rows)}


def runs_save_corrections(m):
    return {"sheet": str(uistate.save_corrections(_run_path(m["run"]), m["corrections"]))}


COMMANDS = {"hello": hello, "health": health, "scan.start": scan_start, "scan.cancel": scan_cancel,
            "scan.continue": scan_continue, "scan.save_partial": scan_save_partial,
            "scan.discard_partial": scan_discard_partial, "gpu.check": gpu_check, "models.status": models_status,
            "models.download": models_download, "models.delete": models_delete, "runs.list": runs_list, "runs.open": runs_open,
            "runs.load": runs_load, "runs.save_corrections": runs_save_corrections}
# These take seconds to hours: on their own thread, so the others still answer.
SLOW = {"health", "gpu.check", "models.download", "models.delete"}


def _answer(m: dict) -> None:
    try:
        send({"id": m.get("id"), "ok": True, **COMMANDS[m["cmd"]](m)})
    except session.Busy as e:
        send({"id": m.get("id"), "ok": False, "busy": True, "error": str(e)})
    except uistate.RunError as e:
        send({"id": m.get("id"), "ok": False, "error": str(e)})
    except Exception as e:  # every command gets an answer; the app shows the text
        send({"id": m.get("id"), "ok": False, "error": f"{type(e).__name__}: {e}"})


def main() -> None:
    for line in _IN:
        if not line.strip():
            continue
        try:
            m = json.loads(line)
            known = m["cmd"] in COMMANDS or m["cmd"] == "shutdown"
        except (ValueError, KeyError, TypeError) as e:
            send({"id": None, "ok": False, "error": f"Not a command: {type(e).__name__}: {e}"})
            continue
        if m["cmd"] == "shutdown":
            send({"id": m.get("id"), "ok": True})
            break
        if not known:
            send({"id": m.get("id"), "ok": False, "error": f"Unknown command: {m['cmd']}"})
        elif m["cmd"] in SLOW:
            threading.Thread(target=_answer, args=(m,), daemon=True).start()
        else:
            _answer(m)
    if session.pipeline._SERVER is not None:
        session.pipeline._SERVER.stop()
    os._exit(0)  # a scan thread may be mid-read; its reads are already in the cache


if __name__ == "__main__":
    main()
