"""app - thin Gradio GUI over the interfacing module.

Collects videos and settings, hands off to process_video, shows progress, lets a person review
the readings next to their frames and type corrections. Contains NO processing logic of its own
(HARD RULE #7) - it only builds a Config from the widgets and calls the orchestrator. What it
remembers and reads back (settings file, run listing, corrections) lives in uistate.py.

Pages (sidebar): Scan a video, Live progress, Review results; Settings from the sidebar footer.
Design: design/ui-mock.html.

Progress is shown as ONE static bar, refreshed only when a frame actually completes (event-driven
via a queue). There is deliberately no animated `gr.Progress` widget and `show_progress="hidden"`
on every event - an earlier version's animated bar painted an overlay on every output box,
flickered, and hammered the iGPU (which slowed the dGPU model reads).
"""

# Started by launcher.py, which opens the app window and quits with it.

from __future__ import annotations

import base64
import functools
import html
import os
import queue
import re
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import gradio as gr
import numpy as np

from config import LOCAL_MODELS, Config
import models
import pipeline
import runtime
import uistate
from pipeline import process_video, finalize_partial, check_gpu, Cancelled, _fmt_hms

VERSION = "v9.5.6"

# Module-level coordination (single local user, one run at a time).
_SWAP = threading.Event()        # manual judge-swap gate
_CANCEL = threading.Event()      # cancel flag for the active run
_PARTIAL: dict[str, object] = {"val": None}  # last cancelled run's PartialRun
_SESSION: dict[str, object] = {"run": None}  # run folder (Path) of this session's latest scan
_BUSY = threading.Lock()         # held while a scan or GPU check uses the one model server
_BUSY_MSG = "A scan or GPU check is running. Try again when it finishes."
_SENTINEL = object()             # "worker finished" marker on the queue

PAGES = ["Scan a video", "Live progress", "Review results"]
VIDEO_TYPES = (".mp4", ".mov", ".avi", ".mkv")
SAMPLING = [("Sharpest frame in each second", "laplacian"), ("First frame in each second", "first_frame")]
FRAME_SIZES = [("Full size: slowest, about 2 s a frame per model", 0),
               ("1024 px (recommended): about 2.7x faster; in tests every reading it changed was flagged", 1024),
               ("768 px: fastest, about 3.4x faster; in tests 1 of the 3 readings it changed was not flagged", 768)]
FILTERS = [("None (recommended)", "unfiltered"), ("Greyscale", "greyscale"), ("Contrast boost", "contrast"),
           ("Black and white", "black_and_white"), ("Adaptive threshold", "adaptive")]

# Friendly stage labels for the status line.
_STAGE_LABEL = {
    "starting": "Starting…",
    "sampling": "Sampling…",
    "reading": "Reading…",
    "judging": "Judging…",
    "validating": "Validating…",
}

_HOST, _PORT = "127.0.0.1", int(os.environ.get("VIDEOOCR_PORT", 7860))

# Palette (dark): background #191919, cards #1F1F1F, lighter grey #303030, blue #517DD9 (actions,
# progress, corrections), yellow #E9B545 (flags), red #C24944 (cancel, remove, missing).
CSS = """
:root, .dark { --color-accent:#517DD9; --button-primary-background-fill:#517DD9;
  --button-primary-background-fill-hover:#6890E6; --button-primary-border-color:#517DD9;
  --button-primary-text-color:#fff; --checkbox-background-color-selected:#517DD9;
  --checkbox-border-color-selected:#517DD9; --slider-color:#517DD9; --color-accent-soft:rgba(81,125,217,.16);
  --button-cancel-background-fill:#C24944; --button-cancel-background-fill-hover:#D25A55;
  --button-cancel-border-color:#C24944; --button-cancel-text-color:#fff; }
.dark { --body-background-fill:#191919; --background-fill-primary:#1F1F1F; --background-fill-secondary:#191919;
  --block-background-fill:#1F1F1F; --panel-background-fill:#1F1F1F; --block-border-color:#303030;
  --border-color-primary:#303030; --input-background-fill:#303030; --input-border-color:#303030;
  --input-background-fill-focus:#303030; --button-secondary-background-fill:#303030;
  --button-secondary-background-fill-hover:#3A3A3A; --button-secondary-border-color:#303030;
  --button-secondary-text-color:#ECECEC; --body-text-color:#ECECEC; --body-text-color-subdued:#9A9A9A;
  --table-odd-background-fill:#1F1F1F; --table-even-background-fill:#1F1F1F; --table-border-color:#303030;
  --neutral-800:#303030; --neutral-700:#303030; }
.nav { justify-content:flex-start !important; text-align:left; background:transparent !important;
  border:none !important; box-shadow:none !important; color:var(--body-text-color-subdued) !important; }
.nav.on { background:var(--input-background-fill) !important; color:var(--body-text-color) !important; font-weight:600; }
.sidebar-content { height:100%; display:flex; flex-direction:column; }
.sidebar-content > .column { flex:1; }
.foot { flex-grow:0 !important; margin-top:auto !important; font-size:12px; color:var(--body-text-color-subdued); }
.ver { font-size:11px; color:var(--body-text-color-subdued); }
.dtext { font-size:13px; color:var(--body-text-color-subdued); margin-bottom:6px; }
.bar { height:8px; background:var(--input-background-fill); border-radius:4px; overflow:hidden; margin-bottom:12px; }
.bar div { height:100%; background:#517DD9; }
.stats { display:grid; grid-template-columns:repeat(3,1fr); gap:10px; }
.stat { background:var(--input-background-fill); border-radius:6px; padding:10px; }
.stat b { display:block; font-size:20px; } .stat b.fl { color:#E9B545; }
.tag { display:inline-block; font-size:11px; padding:1px 6px; border-radius:4px; color:#E9B545;
  border:1px solid #E9B545; margin:1px; }
.tag.no { color:#C24944; border-color:#C24944; }
/* Pages and boxes hide with this class, not visible=: see _box. */
.off { display:none !important; }
.empty { text-align:center; padding:50px 20px; align-items:center; }
.empty p { font-size:20px !important; }
.empty button { width:auto !important; flex-grow:0 !important; padding:8px 28px; }
.note { color:#517DD9; }
.big img { max-width:100%; border-radius:4px; }
/* Review: the reading as big as the digits in the frame, so wrong values stand out */
#rtable .body-cell[data-col="2"], #rtable .body-cell[data-col="2"] *,
#rtable .body-cell[data-col="5"], #rtable .body-cell[data-col="5"] * { font-size:26px !important; font-weight:600; }
.sticky { position:sticky; top:8px; align-self:flex-start; }
.counts { gap:24px; } .counts p { margin:0 !important; }
"""
# System fonts (no web font: the app works offline).
THEME = gr.themes.Base(font=[gr.themes.Font("Segoe UI"), gr.themes.Font("system-ui"), gr.themes.Font("sans-serif")],
                       font_mono=[gr.themes.Font("Consolas"), gr.themes.Font("monospace")])


def _dash(text: str, pct: float = 0.0, read: int = 0, flagged: int = 0, low: str = "-") -> str:
    """Status line, progress bar and the three counts, as one static block."""
    return (f'<div class="dtext">{html.escape(text)}</div>'
            f'<div class="bar"><div style="width:{min(1.0, pct) * 100:.0f}%"></div></div>'
            f'<div class="stats"><div class="stat">Read<b>{read}</b></div>'
            f'<div class="stat">Flagged<b class="fl">{flagged}</b></div>'
            f'<div class="stat">Lowest confidence<b>{low}</b></div></div>')


def _mmss(t: float) -> str:
    """mm:ss, plus the fraction when there is one (9.5 -> 00:09.5): unique for every reading of a run."""
    m, s = divmod(round(t * 1000), 60_000)
    frac = f"{s % 1000:03d}".rstrip("0")
    return f"{m:02d}:{s // 1000:02d}" + (f".{frac}" if frac else "")


def _row_at(rv: dict, label: str) -> dict:
    """The reading shown under a time label."""
    return next(r for r in rv["rows"] if _mmss(r["t"]) == label)


def _chips(flags: list[str]) -> str:
    return "".join(f'<span class="tag">{html.escape(f)}</span>' for f in flags)


def _build_config(
    format_mask, allow_negative, val_enabled, format_check, judge, temporal_check, range_check,
    range_min, range_max, temporal_window, temporal_cutoff, local_reader, local_judge,
    samples_per_second, sampling_method, filter_name, system_prompt,
    remote, base_url, backend_model_id, judge_model_id, api_key, judge_swap_mode,
    outputs_dir, models_dir, frame_long_side,
) -> Config:
    """Map the widget values onto an explicit Config (HARD RULE #5). Same order as `settings` in build_ui."""
    cfg = Config()
    cfg.samples_per_second = float(samples_per_second)
    cfg.sampling_method = sampling_method
    cfg.filter_name = filter_name
    cfg.frame_long_side = int(frame_long_side)
    cfg.format_mask = format_mask
    cfg.allow_negative = bool(allow_negative)
    cfg.system_prompt = system_prompt
    cfg.base_url = base_url
    cfg.backend_model_id = backend_model_id
    cfg.judge_model_id = judge_model_id
    cfg.backend = "endpoint" if remote else "local"
    cfg.local_reader = local_reader
    cfg.local_judge = local_judge
    cfg.models_dir = models_dir
    cfg.outputs_dir = outputs_dir
    cfg.api_key = api_key
    v = cfg.validation
    v.enabled = bool(val_enabled)
    v.format_check = bool(format_check)
    v.range_check = bool(range_check)
    v.temporal_check = bool(temporal_check)
    v.judge = bool(judge)
    v.range_min = float(range_min) if range_min not in (None, "") else None
    v.range_max = float(range_max) if range_max not in (None, "") else None
    v.temporal_window = int(temporal_window)
    v.temporal_cutoff = float(temporal_cutoff)
    v.judge_swap_mode = judge_swap_mode
    return cfg


def _input_videos(in_dir: str) -> list[str]:
    """Video files in the input folder, for the 'pick from your input folder' box."""
    d = Path(in_dir) if in_dir else None
    return sorted(p.name for p in d.iterdir() if p.suffix.lower() in VIDEO_TYPES) if d and d.is_dir() else []


def _videos(files, picked, in_dir) -> list[Path]:
    """Uploaded files plus ones picked from the input folder, each once, in order."""
    vids = [Path(f) for f in files or []] + [Path(in_dir) / n for n in picked or []]
    return list(dict.fromkeys(vids))


def _live_rows(run: Path) -> tuple[list[list], str]:
    """Rows for the live table (t, reading, confidence, flags) and the lowest confidence."""
    rows = uistate.run_rows(run)
    confs = [r["conf"] for r in rows if r["conf"] is not None]
    return ([[_mmss(r["t"]), r["read"], "N/A" if r["conf"] is None else f"{r['conf']:.3f}", "; ".join(r["flags"])]
             for r in rows], f"{min(confs):.2f}" if confs else "-")


def _run(files, picked, in_dir, *settings):
    """Run the pipeline over each video in turn in a worker thread, streaming status to the UI.

    Yields (dash, live table, log, continue_btn, cancel_btn, discard_btn, save_btn, start_btn).
    The worker runs process_video; progress events arrive on a queue and the generator yields
    once per event (no timer, no animated widget). On cancellation the Discard / Save-partial
    buttons appear and the videos still waiting are dropped.
    """
    hide = gr.update(visible="hidden")
    show = gr.update(visible=True)
    cancel_live = gr.update(visible=True, interactive=True, value="Cancel")
    start_off = gr.update(interactive=False)
    start_on = gr.update(interactive=True)

    vids = _videos(files, picked, in_dir)
    if not vids:
        yield (_dash("No video selected. Go to Scan a video and add one."), gr.update(), "",
               hide, hide, hide, hide, start_on)
        return

    cfg = _build_config(*settings)
    if not _BUSY.acquire(blocking=False):  # e.g. started from a second window
        yield (_dash(_BUSY_MSG), gr.update(), gr.update(), hide, hide, hide, hide, start_on)
        return
    state = {"flagged": 0, "log": [], "out": None, "error": None, "cancelled": False, "name": "", "i": 0}
    q: "queue.Queue" = queue.Queue()
    _SWAP.clear()
    _CANCEL.clear()
    _PARTIAL["val"] = None

    def prog(stage, cur, total):
        q.put((stage, cur, total))

    def log_cb(line):
        state["log"].append(line)
        q.put(("__log__", 0, 0))  # wake the generator so the log refreshes

    def flag_cb(n):
        state["flagged"] += n

    def manual_gate():
        q.put(("__await_swap__", 0, 0))
        _SWAP.wait()
        _SWAP.clear()

    def worker():
        try:
            for i, video in enumerate(vids, start=1):
                state["i"], state["name"] = i, video.name
                state["out"] = str(process_video(
                    video, cfg, on_manual_swap=manual_gate, progress=prog,
                    on_flagged=flag_cb, log=log_cb, cancel=_CANCEL))
                _SESSION["run"] = Path(state["out"]).parent
        except Cancelled as c:
            _PARTIAL["val"] = c.partial
            _SESSION["run"] = c.partial.base if c.partial else _SESSION["run"]
            state["cancelled"] = True
        except Exception as exc:  # surface failures loudly (HARD RULE #4)
            state["error"] = f"{type(exc).__name__}: {exc}"
        finally:
            if pipeline._SERVER is not None:
                pipeline._SERVER.stop()  # free the VRAM while idle; the next scan loads the reader anyway
            _BUSY.release()
            q.put(_SENTINEL)

    threading.Thread(target=worker, daemon=True).start()
    yield (_dash(f"Starting: loading the model for {vids[0].name}…"), gr.update(value=[]), "",
           hide, cancel_live, hide, hide, start_off)

    start = time.time()
    cur = total = read = 0
    stage_label = "Starting…"
    await_swap = False
    done = False
    while not done:
        first = q.get()                     # block until something happens
        items = [first]
        try:                                # drain queued events, coalesce to latest
            while True:
                items.append(q.get_nowait())
        except queue.Empty:
            pass
        if any(it is _SENTINEL for it in items):
            done = True
        if any(it == ("__await_swap__", 0, 0) for it in items):
            await_swap = True
        progs = [it for it in items
                 if it is not _SENTINEL and it[0] not in ("__await_swap__", "__log__")]
        if progs:
            st, cur, total = progs[-1]
            stage_label = _STAGE_LABEL.get(st, st)
            read = cur if st == "reading" else read
            await_swap = False              # real progress resumed
        if done:
            break
        where = f"{state['name']} ({state['i']} of {len(vids)})  ·  "
        console = "\n".join(state["log"])
        if await_swap:
            yield (_dash(where + "Back-end pass complete. Load the second-opinion model on the "
                        "server, then click Continue.", 1.0, read, state["flagged"]), gr.update(), console,
                   show, cancel_live, hide, hide, start_off)
        else:
            elapsed = _fmt_hms(time.time() - start)
            yield (_dash(f"{where}{stage_label} {cur} of {total}  ·  {elapsed}",
                         cur / total if total else 0.0, read, state["flagged"]), gr.update(), console,
                   hide, cancel_live, hide, hide, start_off)

    # --- terminal states ---
    elapsed = time.time() - start
    console = "\n".join(state["log"])
    if state["cancelled"]:
        yield (_dash("Cancelled. Keep the partial results, or discard them?", 0, read, state["flagged"]),
               gr.update(), console, hide, hide, show, show, start_on)
    elif state["error"]:
        yield (_dash(f"ERROR - {state['error']}", 0, read, state["flagged"]), gr.update(), console,
               hide, hide, hide, hide, start_on)
    else:
        rows, low = _live_rows(Path(state["out"]).parent)
        yield (_dash(f"Done in {_fmt_hms(elapsed)}.", 1.0, len(rows), state["flagged"], low),
               gr.update(value=rows), console, hide, hide, hide, hide, start_on)


def _continue():
    """Signal the blocked judge-swap gate to proceed."""
    _SWAP.set()
    return gr.update(visible="hidden")


def _cancel():
    """Request cancellation; also release a blocked manual-swap gate."""
    _CANCEL.set()
    _SWAP.set()
    return gr.update(interactive=False, value="Cancelling…")


def _discard():
    """Drop the cancelled run's partial results - no spreadsheet."""
    _PARTIAL["val"] = None
    return ("Discarded. No spreadsheet written.", gr.update(visible="hidden"), gr.update(visible="hidden"))


def _save_partial():
    """Write a clearly-stamped PARTIAL Excel from the cancelled run."""
    p = _PARTIAL["val"]
    if p is None:
        return "Nothing to save.", gr.update(visible="hidden"), gr.update(visible="hidden")
    try:
        msg = f"Saved PARTIAL results -> {finalize_partial(p)}"
    except Exception as e:  # fail loud
        msg = f"ERROR saving partial: {type(e).__name__}: {e}"
    _PARTIAL["val"] = None
    return msg, gr.update(visible="hidden"), gr.update(visible="hidden")


def _open(what: str):
    """Open this session's latest run folder, or its spreadsheet, in Windows (this is a desktop app)."""
    run = _SESSION["run"]
    target = run if what == "folder" else uistate.sheet_of(run) if run else None
    if not target:
        gr.Info("Nothing to open yet. Scan a video first.")
    else:
        os.startfile(target)


def _models_table(models_dir):
    return models.status(models_dir)


def _model_download(models_dir, name):
    """Generator: say it started (downloads are GB-sized), then show the new table."""
    yield f"Downloading {name}... this can take a while; progress shows in the console.", gr.update()
    try:
        models.download(models_dir, name)
        yield f"{name} downloaded.", models.status(models_dir)
    except Exception as e:
        yield f"⚠️ Download failed: {type(e).__name__}: {e} (run it again to resume)", models.status(models_dir)


def _model_delete(models_dir, name):
    if not name:  # the user cancelled the confirm box
        return gr.update(), gr.update()
    if not _BUSY.acquire(blocking=False):
        return _BUSY_MSG, gr.update()
    try:
        models.delete(models_dir, name)
        return f"{name} deleted.", models.status(models_dir)
    except Exception as e:
        return f"⚠️ Delete failed: {type(e).__name__}: {e}", models.status(models_dir)
    finally:
        _BUSY.release()


def _check_gpu(*settings):
    """Probe whether the model server is using the dGPU (green) or iGPU/CPU (yellow)."""
    if not _BUSY.acquire(blocking=False):
        return _BUSY_MSG
    try:
        cfg = _build_config(*settings)
        return check_gpu(cfg)
    except Exception as e:
        return f"⚠️ GPU check failed: {type(e).__name__}: {e}"
    finally:
        if pipeline._SERVER is not None:
            pipeline._SERVER.stop()  # as after a scan: no video memory held while idle
        _BUSY.release()


# --- settings page ---
def _remember(key, value):
    s = uistate.load_settings()
    s[key] = value
    uistate.save_settings(s)


def _save_folders(in_dir, out_dir, models_dir):
    """Clean and save the three folders; say which ones don't exist yet."""
    in_dir, out_dir, models_dir = (uistate.clean_folder(f) for f in (in_dir, out_dir, models_dir))
    uistate.save_settings({**uistate.load_settings(), "input_dir": in_dir, "outputs_dir": out_dir,
                           "models_dir": models_dir})
    msg = "Saved."
    if in_dir and not Path(in_dir).is_dir():
        msg += " Input folder not found: check the path."
    if not (runtime.APP_ROOT / models_dir).is_dir():  # a full path ignores APP_ROOT
        msg += " Model storage folder not found: check the path, or download models below."
    return (in_dir, out_dir, models_dir, msg, gr.update(choices=_input_videos(in_dir)), models.status(models_dir))


def _pick_folder(current):
    """The Windows folder picker, in front of the app window. Cancel keeps the current folder."""
    import tkinter
    from tkinter import filedialog
    root = tkinter.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    start = uistate.clean_folder(current or "")
    chosen = filedialog.askdirectory(parent=root, initialdir=start if start and Path(start).is_dir() else None,
                                     title="Choose a folder")
    root.destroy()
    return str(Path(chosen)) if chosen else current


def _load_folders():
    """On every page load: the saved folders, not the ones the app started with."""
    s = uistate.load_settings()
    return (s["input_dir"], s["outputs_dir"], s["models_dir"], gr.update(choices=_input_videos(s["input_dir"])),
            models.status(s["models_dir"]))


@functools.lru_cache(maxsize=1)  # nvidia-smi takes ~3 s; the GPU doesn't change while the app runs
def _gpu_line() -> str:
    gpus = pipeline._nvidia_smi_query()
    return f"GPU: {gpus[0][2]}" if gpus else "GPU: none found"


def _self_test(models_dir: str, reader: str, judge: str) -> str:
    """Startup check: the bundled model server runs and sees a GPU, and both models are downloaded."""
    problems = []
    try:
        exe, _ = runtime.pick_backend()
        out = subprocess.run([str(exe), "--list-devices"], capture_output=True, text=True, timeout=60,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        if not re.search(r"^\s*(CUDA|Vulkan)\d+:", out, re.M):
            problems.append("The model server found no GPU.")
    except Exception as e:  # missing runtime folder, blocked exe
        problems.append(f"The model server can't start: {e}")
    state = {row[0]: row[1] for row in models.status(models_dir)}
    problems += [f"{m} is not downloaded (Settings > Models)." for m in dict.fromkeys([reader, judge])
                 if state.get(m) != "installed"]
    return "Ready" if not problems else "  \n".join(f'<span class="tag no">{html.escape(p)}</span>' for p in problems)


def _who(reader, judge, remote, bmid, jmid):
    return f"Reader: {bmid if remote else reader}  \nJudge: {jmid if remote else judge}"


# --- review page ---
@functools.lru_cache(maxsize=4096)
def _thumb(path: str) -> str:
    """A small JPEG of a saved frame, inline in the table cell (cached; frames never change)."""
    img = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR) if Path(path).is_file() else None
    if img is None:
        return '<span class="tag no">missing</span>'
    h, w = img.shape[:2]
    small = cv2.resize(img, (110, max(1, round(h * 110 / w))), interpolation=cv2.INTER_AREA)
    jpg = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()
    return f'<img src="data:image/jpeg;base64,{base64.b64encode(jpg).decode()}" width="110">'


def _num(text: str) -> float:
    try:
        return float(text)
    except ValueError:
        return float("inf")


# What each "Sort by" choice orders on (ties keep time order). Flags: flagged rows first.
_SORT = {
    "t": lambda r, corr: r["t"],
    "Model reading": lambda r, corr: _num(r["read"]),
    "Conf": lambda r, corr: 2 if r["conf"] is None else r["conf"],
    "Flags": lambda r, corr: -len(r["flags"]),
    "Correction": lambda r, corr: 0 if corr.get(r["frame"].name) else 1,
}


def _table(rv: dict, only_flagged: bool, sort_by: str, reverse: bool):
    """Review table rows (t, frame, model reading, conf, flags, correction) and the count line."""
    shown = [r for r in rv["rows"] if r["flags"] or not only_flagged]
    shown.sort(key=lambda r: (_SORT[sort_by](r, rv["corr"]), r["t"]), reverse=reverse)
    with ThreadPoolExecutor(8) as ex:  # PNG decode is ~15 ms a frame and releases the GIL: 5 s -> <1 s cold
        thumbs = list(ex.map(_thumb, (str(r["frame"]) for r in shown)))
    rows = [[_mmss(r["t"]), th, r["read"], "N/A" if r["conf"] is None else f"{r['conf']:.3f}",
             _chips(r["flags"]), rv["corr"].get(r["frame"].name, "")] for r, th in zip(shown, thumbs)]
    return gr.update(value=rows), f"{len(rows)} of {len(rv['rows'])} readings"


def _corr_text(rv: dict) -> str:
    return f"{len(rv['corr'])} corrections (model readings are kept as read)"


def _load_run(run, only_flagged, sort_by, reverse):
    rows = uistate.run_rows(Path(run))
    rv = {"run": str(run), "rows": rows, "corr": {r["frame"].name: r["corr"] for r in rows if r["corr"]}}
    return (rv, *_table(rv, only_flagged, sort_by, reverse), _corr_text(rv), PREVIEW_HINT)


def _box(on, *cls):
    """Show or hide a column or group. Gradio 6 ignores visible="hidden" on a column at build time and
    drops updates to a visible=False one it has not mounted yet, so containers stay visible and use a class."""
    return gr.update(elem_classes=[*cls] if on else [*cls, "off"])


def _refresh_inputs(in_dir, picked):
    """A fresh look at the input folder; picked videos that are still there stay picked."""
    names = _input_videos(uistate.clean_folder(in_dir or ""))
    return gr.update(choices=names, value=[p for p in picked or [] if p in names])


def _open_review(out_dir, only_flagged, sort_by, reverse):
    """Fill the Review page from a fresh look at the output folder: the newest run, else 'Nothing to see'."""
    runs = uistate.list_runs(pipeline._outputs_root(Config(outputs_dir=out_dir)))
    if not runs:
        return (_box(True, "empty"), _box(False), gr.update(), None, gr.update(), "", "", PREVIEW_HINT)
    run = runs[0]
    return (_box(False, "empty"), _box(True),
            gr.update(choices=[(p.name, str(p)) for p in runs], value=str(run)),
            *_load_run(run, only_flagged, sort_by, reverse))


def _edited(df, rv):
    """Keep every typed correction (also for rows the filter currently hides)."""
    names = {_mmss(r["t"]): r["frame"].name for r in rv["rows"]}
    for row in df:
        if len(row) != 6:
            continue
        v = row[5]
        text = "" if v is None or v != v else str(v).strip()
        name = names[row[0]]
        if text:
            rv["corr"][name] = text
        else:
            rv["corr"].pop(name, None)
    return rv, _corr_text(rv)


def _enlarge(evt: gr.SelectData, rv):
    """Show the full frame of the clicked row (click in the Frame column)."""
    if evt.index[1] != 1 or not rv:
        return gr.update()
    r = _row_at(rv, evt.row_value[0])
    png = base64.b64encode(Path(r["frame"]).read_bytes()).decode()
    return f'<div class="big"><b>{_mmss(r["t"])}</b>  ·  read {html.escape(r["read"])}<br><img src="data:image/png;base64,{png}"></div>'


def _save_corrections(rv):
    if not rv:
        return "Nothing to save."
    try:
        path = uistate.save_corrections(Path(rv["run"]), rv["corr"])
        gr.Info(f"Saved {len(rv['corr'])} corrections to {path.name}")
        return f"Saved {len(rv['corr'])} corrections to {path}"
    except Exception as e:  # e.g. the sheet is open in Excel
        return f"⚠️ Could not save: {type(e).__name__}: {e}. Close the spreadsheet if it is open."


PREVIEW_HINT = ("Click a frame to enlarge it here. Type a correction in the last column, then Save. "
                "Sort with the box above or a column's menu.")


def build_ui() -> gr.Blocks:
    cfg0 = Config()
    S = uistate.load_settings()
    with gr.Blocks(title="Video OCR", fill_width=True) as demo:  # browser tab title
        with gr.Sidebar(width=230, open=True):
            gr.Markdown("### Video OCR")
            nav = [gr.Button(p, elem_classes=["nav", "on"] if i == 0 else ["nav"]) for i, p in enumerate(PAGES)]
            with gr.Column(elem_classes=["foot"]):
                gpu_md = gr.Markdown("GPU: checking…")  # both checks run after the page shows (3 s at start)
                health = gr.Markdown("Checking…")
                who = gr.Markdown(_who(cfg0.local_reader, cfg0.local_judge, False, "", ""))
                gr.Markdown(VERSION, elem_classes=["ver"])
                settings_btn = gr.Button("⚙ Settings", size="sm")

        # ---------------- Scan a video ----------------
        with gr.Column() as scan_page:
            gr.Markdown("## Scan a video")
            with gr.Group():
                files = gr.File(label="Drop one or more videos here", file_count="multiple",
                                file_types=list(VIDEO_TYPES))
                picked = gr.Dropdown(_input_videos(S["input_dir"]), multiselect=True, value=[],
                                     label="Or pick from your input folder",
                                     info="The folder is set under Settings. The list updates when you open this page.")
                refresh_in_btn = gr.Button("↻ Refresh list", size="sm")
            gr.Markdown("### What the display shows")
            with gr.Group():
                mask = gr.Textbox(value=cfg0.format_mask, label="Reading format",
                                  info="N is a digit. For 24.6, use NN.N.")
                neg = gr.Checkbox(value=cfg0.allow_negative, label="The display can show a minus sign")
            gr.Markdown("### Checks\nDoubtful readings get flagged for you to review. Nothing is ever changed.")
            with gr.Group():
                jcheck = gr.Checkbox(value=True, label="Second opinion: a second model reads every frame too "
                                                       "(about twice as long)")
                tcheck = gr.Checkbox(value=True, label="Sudden jumps: flag a reading that jumps away from its neighbours")
                rcheck = gr.Checkbox(value=False, label="Allowed range: flag readings outside these limits")
                with gr.Row():
                    rmin = gr.Number(value=None, label="Min")
                    rmax = gr.Number(value=None, label="Max")
            gr.Markdown("### Frame size")
            fsize = gr.Radio(FRAME_SIZES, value=cfg0.frame_long_side, label="Shrink each frame before the models read it",
                             info="Smaller is faster. Shrinking changes a reading only on frames caught "
                                  "mid-change between two values, by 0.1 to 0.2.")
            with gr.Accordion("More options", open=False):
                lread = gr.Dropdown(list(LOCAL_MODELS), value=cfg0.local_reader, label="Reader model")
                ljudge = gr.Dropdown(list(LOCAL_MODELS), value=cfg0.local_judge, label="Second-opinion model",
                                     info="Must differ from the reader. Not used with a remote model server.")
                sps = gr.Number(value=cfg0.samples_per_second, label="Frames read per second of video",
                                info="1 = one reading each second.")
                smethod = gr.Radio(SAMPLING, value=cfg0.sampling_method, label="Pick the frame by",
                                   info="Sharpest is best for motion blur; first is faster.")
                fname = gr.Dropdown(FILTERS, value=cfg0.filter_name, label="Image filter",
                                    info="Applied before reading; the saved frame is what the model sees. "
                                         "None is what the confidence cutoffs were calibrated on.")
                with gr.Row():
                    twin = gr.Number(value=cfg0.validation.temporal_window, label="Jump check: neighbours compared")
                    tcut = gr.Number(value=cfg0.validation.temporal_cutoff, label="Jump check: cutoff",
                                     info="Lower flags more, higher flags fewer.")
                ven = gr.Checkbox(value=True, label="Run the checks at all",
                                  info="Off = read only, no flagging.")
                fcheck = gr.Checkbox(value=True, label="Flag readings that do not match the reading format")
                sysp = gr.Textbox(value=cfg0.system_prompt, lines=3, label="Instruction sent to the models",
                                  info="Sent to both models for every frame.")
            start_btn = gr.Button("Start scan", variant="primary", size="lg")

        # ---------------- Live progress ----------------
        with gr.Column(elem_classes=["off"]) as live_page:
            gr.Markdown("## Live progress")
            dash = gr.HTML(_dash("Nothing running. Start a scan first."))
            with gr.Accordion("Readings (filled in when the scan finishes)", open=S["live_open"]) as live_acc:
                live_table = gr.Dataframe(headers=["t", "Reading", "Conf", "Flags"], interactive=False,
                                          datatype="str", max_height=320, value=[])
            console = gr.Textbox(label="Run log", lines=6, interactive=False,
                                 info="Per-stage timing; also saved with the run.")
            note = gr.Markdown("")
            cont_btn = gr.Button("Continue (second-opinion model loaded)", visible="hidden")
            with gr.Row():
                discard_btn = gr.Button("Discard partial", visible="hidden")
                save_btn = gr.Button("Save partial results", visible="hidden")
            with gr.Row():
                cancel_btn = gr.Button("Cancel", variant="stop", visible="hidden")
                open_xlsx_btn = gr.Button("Open spreadsheet")
                open_dir_btn = gr.Button("Open run folder")
                to_review_btn = gr.Button("Review results", variant="primary")

        # ---------------- Review results ----------------
        with gr.Column(elem_classes=["off"]) as review_page:
            gr.Markdown("## Review results")
            with gr.Column(elem_classes=["empty", "off"]) as empty_box:
                gr.Markdown("Nothing to see here!")
                to_scan_btn = gr.Button("Scan a video", variant="primary")
            with gr.Column(elem_classes=["off"]) as body_box:
                with gr.Row(equal_height=True):
                    run_pick = gr.Dropdown([], label="Run", scale=4)
                    sort_by = gr.Dropdown(list(_SORT), value="t", label="Sort by", scale=2)
                    with gr.Column(scale=1, min_width=130):
                        only_flagged = gr.Checkbox(value=True, label="Flagged only")
                        reverse = gr.Checkbox(value=False, label="Reverse")
                    with gr.Column(scale=2, min_width=200):
                        save_corr_btn = gr.Button("Save corrections", variant="primary")
                        refresh_rv_btn = gr.Button("↻ Refresh runs", size="sm")
                with gr.Row(elem_classes=["counts"]):
                    count = gr.Markdown("")
                    corr_count = gr.Markdown("")
                    saved_msg = gr.Markdown("")
                with gr.Row():
                    with gr.Column(scale=3):
                        review_df = gr.Dataframe(
                            headers=["t", "Frame", "Model reading", "Conf", "Flags", "Correction"], value=[],
                            datatype=["str", "html", "str", "str", "html", "str"], type="array",
                            static_columns=[0, 1, 2, 3, 4], interactive=True, max_height=560, elem_id="rtable",
                            column_count=(6, "fixed"),
                            column_widths=["55px", "120px", "100px", "60px", "190px", "110px"], show_search="none")
                    with gr.Column(scale=1, min_width=240, elem_classes=["sticky"]):
                        preview = gr.HTML(PREVIEW_HINT)
        rv = gr.State(None)  # the shown run: folder, its rows, typed corrections

        # ---------------- Settings ----------------
        with gr.Column(elem_classes=["off"]) as settings_page:
            gr.Markdown("## Settings")
            gr.Markdown("### Folders")
            gr.Markdown("Click Browse, or paste a full path such as `D:\\Lab\\Videos`. Saved automatically.")
            folder_rows = []
            for label, key, info in (
                    ("Input folder", "input_dir", "Videos found here can be picked on the Scan page."),
                    ("Output folder", "outputs_dir", "Each scan gets its own folder here, with the spreadsheet inside."),
                    ("Model storage folder", "models_dir", "Models are 7 to 10 GB each.")):
                with gr.Row(equal_height=True):
                    box = gr.Textbox(value=S[key], label=label, info=info, scale=5)
                    folder_rows.append((box, gr.Button("Browse…", scale=1, min_width=110)))
            (in_dir, in_browse), (out_dir, out_browse), (mdir, mdir_browse) = folder_rows
            set_msg = gr.Markdown("")
            gr.Markdown("### Models")
            mtable = gr.Dataframe(models.status(S["models_dir"]), headers=["model", "state", "GB"],
                                  interactive=False)
            with gr.Row():
                mpick = gr.Dropdown(list(LOCAL_MODELS), value=cfg0.local_reader, label="Model")
                mdl_btn = gr.Button("Download")
                mdel_btn = gr.Button("Remove", variant="stop")
                mref_btn = gr.Button("Refresh")
            mmsg = gr.Markdown("")
            gr.Markdown("### Remote model server")
            remote = gr.Checkbox(value=cfg0.backend == "endpoint",
                                 label="Use a remote server instead of the models on this computer",
                                 info="LM Studio or any OpenAI-compatible API.")
            with gr.Group(elem_classes=[] if cfg0.backend == "endpoint" else ["off"]) as remote_box:
                burl = gr.Textbox(value=cfg0.base_url, label="Base URL")
                bmid = gr.Textbox(value=cfg0.backend_model_id, label="Reader model id")
                jmid = gr.Textbox(value=cfg0.judge_model_id, label="Second-opinion model id",
                                  info="Must differ from the reader.")
                akey = gr.Textbox(value=cfg0.api_key, label="API key", type="password",
                                  info="Leave empty for LM Studio.")
                jswap = gr.Radio(["auto", "manual"], value="auto", label="Second-opinion model swap",
                                 info="auto: the server loads it on demand. manual: you load it and click Continue.")
            gr.Markdown("### Look")
            theme = gr.Radio([("Dark", "dark"), ("Light", "light")], value=S["theme"], label="Theme")
            check_btn = gr.Button("Check GPU")
            gpu_status = gr.Markdown("")
            back_btn = gr.Button("Back to Scan a video")

        # ---------------- wiring ----------------
        pages = [scan_page, live_page, review_page, settings_page]  # shown and hidden with _box

        def go(i):
            return [_box(k == i) for k in range(4)] + \
                   [gr.update(elem_classes=["nav", "on"] if k == i else ["nav"]) for k in range(3)]

        view = [only_flagged, sort_by, reverse]
        review_outputs = [empty_box, body_box, run_pick, rv, review_df, count, corr_count, preview]
        for i, b in enumerate(nav):
            b.click(lambda i=i: go(i), None, pages + nav, show_progress="hidden")
        nav[2].click(_open_review, [out_dir] + view, review_outputs, show_progress="hidden")
        refresh_rv_btn.click(_open_review, [out_dir] + view, review_outputs, show_progress="hidden")
        for b in (nav[0], to_scan_btn, back_btn, refresh_in_btn):
            b.click(_refresh_inputs, [in_dir, picked], picked, show_progress="hidden")
        to_review_btn.click(lambda: go(2), None, pages + nav, show_progress="hidden")
        to_review_btn.click(_open_review, [out_dir] + view, review_outputs, show_progress="hidden")
        to_scan_btn.click(lambda: go(0), None, pages + nav, show_progress="hidden")
        back_btn.click(lambda: go(0), None, pages + nav, show_progress="hidden")
        settings_btn.click(lambda: go(3)[:4] + [gr.update(elem_classes=["nav"])] * 3, None, pages + nav,
                           show_progress="hidden")

        # Every setting, in the order _build_config takes them.
        settings = [mask, neg, ven, fcheck, jcheck, tcheck, rcheck, rmin, rmax, twin, tcut, lread, ljudge,
                    sps, smethod, fname, sysp, remote, burl, bmid, jmid, akey, jswap, out_dir, mdir, fsize]
        run_outputs = [dash, live_table, console, cont_btn, cancel_btn, discard_btn, save_btn, start_btn]
        # show_progress="hidden" everywhere: no per-component overlay bars (the
        # source of the flicker / iGPU hog). Our own bar lives in the dash block.
        start_btn.click(lambda: go(1), None, pages + nav, show_progress="hidden")
        start_btn.click(_run, [files, picked, in_dir] + settings, run_outputs, show_progress="hidden")
        cont_btn.click(_continue, None, cont_btn, show_progress="hidden")
        cancel_btn.click(_cancel, None, cancel_btn, show_progress="hidden")
        discard_btn.click(_discard, None, [note, discard_btn, save_btn], show_progress="hidden")
        save_btn.click(_save_partial, None, [note, discard_btn, save_btn], show_progress="hidden")
        open_xlsx_btn.click(lambda: _open("sheet"), None, None, show_progress="hidden")
        open_dir_btn.click(lambda: _open("folder"), None, None, show_progress="hidden")
        live_acc.expand(lambda: _remember("live_open", True), None, None)
        live_acc.collapse(lambda: _remember("live_open", False), None, None)
        gr.on([lread.change, ljudge.change, remote.change, bmid.change, jmid.change], _who,
              [lread, ljudge, remote, bmid, jmid], who, show_progress="hidden")

        run_pick.input(_load_run, [run_pick] + view, [rv, review_df, count, corr_count, preview],
                       show_progress="hidden")
        gr.on([only_flagged.input, sort_by.input, reverse.input],
              lambda rv, *v: _table(rv, *v) if rv else (gr.update(), ""), [rv] + view, [review_df, count],
              show_progress="hidden")
        review_df.input(_edited, [review_df, rv], [rv, corr_count], show_progress="hidden")
        review_df.select(_enlarge, rv, preview, show_progress="hidden")
        save_corr_btn.click(_save_corrections, rv, saved_msg, show_progress="hidden")

        folders = [in_dir, out_dir, mdir]
        save_outputs = folders + [set_msg, picked, mtable]
        gr.on([b.blur for b in folders], _save_folders, folders, save_outputs, show_progress="hidden")
        for box, btn in folder_rows:
            btn.click(_pick_folder, box, box, show_progress="hidden").then(
                _save_folders, folders, save_outputs, show_progress="hidden")
        demo.load(_load_folders, None, [in_dir, out_dir, mdir, picked, mtable], show_progress="hidden")
        demo.load(lambda m, r, j: (_gpu_line(), _self_test(m, r, j)), [mdir, lread, ljudge], [gpu_md, health],
                  show_progress="hidden")
        remote.change(_box, remote, remote_box, show_progress="hidden")
        theme.change(lambda t: _remember("theme", t), theme, None,
                     js="(t) => { document.body.classList.toggle('dark', t === 'dark'); return t; }")
        check_btn.click(_check_gpu, settings, gpu_status, show_progress="hidden")
        # Folder save, refresh, download and remove all rewrite the models table: re-run the self-test then.
        gr.on([mtable.change, lread.change, ljudge.change], _self_test, [mdir, lread, ljudge], health,
              show_progress="hidden")
        mref_btn.click(_models_table, mdir, mtable, show_progress="hidden")
        mdl_btn.click(_model_download, [mdir, mpick], [mmsg, mtable], show_progress="hidden")
        mdel_btn.click(_model_delete, [mdir, mpick], [mmsg, mtable], show_progress="hidden",
                       js="(d, n) => confirm(`Remove ${n} from the model storage folder? You can download it again.`)"
                          " ? [d, n] : [null, null]")
    return demo


# Gradio 6's table starts editing on a key press but creates the edit box after that key has gone by,
# so "23.2" typed into a Correction cell became "3.2" (and "23.24.1" over an old value). Typing on a
# cell that is not being edited starts it fresh with that key, as in a spreadsheet; double-click still
# edits the old value.
KEEP_FIRST_KEY = """
document.addEventListener("keydown", e => {
  const t = document.getElementById("rtable");
  if (!t || !t.contains(e.target) || e.key.length !== 1 || e.ctrlKey || e.altKey || e.metaKey) return;
  if (/^(INPUT|TEXTAREA)$/.test(e.target.tagName)) return;  // already editing: the key lands normally
  setTimeout(() => {
    const box = document.activeElement;
    if (!box || !t.contains(box) || !/^(INPUT|TEXTAREA)$/.test(box.tagName)) return;
    const proto = box.tagName === "INPUT" ? HTMLInputElement.prototype : HTMLTextAreaElement.prototype;
    Object.getOwnPropertyDescriptor(proto, "value").set.call(box, e.key);
    box.dispatchEvent(new Event("input", {bubbles: true}));
  }, 0);
}, true);
"""


def launch(port: int = _PORT) -> None:
    """Start the server and return; launcher.py keeps the process alive while the window is open."""
    # In <head>: Gradio 6 keeps launch(js=...) in its config but never runs it. The saved theme is
    # applied through the window's address (launcher.py adds ?__theme=), Gradio's own switch.
    head = f"<script>{KEEP_FIRST_KEY}</script>"
    build_ui().launch(server_name=_HOST, server_port=port, inbrowser=False, prevent_thread_lock=True,
                      footer_links=[], theme=THEME, css=CSS, head=head)

