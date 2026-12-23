"""pipeline - orchestration: video intake, frame sampling, filtering,
per-frame reading, validation, and Excel output. The back-end is called per
frame; the validation post-pass runs after all frames are read. This module
owns no model logic itself - it composes the back-end and validation behind
their interfaces.

The selected filter is applied at SAMPLE time: the image written to all_frames/
is exactly what the model reads, so every filter is auditable on disk. All
results of a run live under Outputs/<video>_<time>_<model>[_<run name>]/ (resolved against the
project root, so the location does not depend on the launch directory). Each run gets its
own folder, never overwritten (see intake).
"""
from __future__ import annotations

import hashlib
import json
import queue
import re
import shutil
import struct
import subprocess
import threading
import time
import traceback
from collections import deque
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from dataclasses import asdict, dataclass
from datetime import datetime
from itertools import islice
from pathlib import Path

import cv2
import numpy as np
from openpyxl import Workbook
from openpyxl.chart import LineChart, Reference
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Font, PatternFill

from config import Config, FilterParams
from engine import Engine, ChatEngine, ReadResult
from runtime import LlamaServer
from validation import FrameValidation, validate
from models import model_files

# Project root = the modules/ directory's parent (the repo root). Output paths resolve against
# this so results land in Outputs/ at the repo root regardless of where the script is launched.
_ROOT = Path(__file__).resolve().parent.parent


_SERVER: LlamaServer | None = None  # the one bundled server; the app stops it after each scan


def make_engine(cfg: Config, role: str) -> ChatEngine:
    """Reader or judge engine for cfg.backend. Local: starts (or swaps) the bundled
    llama-server to that model; endpoint: LM Studio or a hosted API, key optional."""
    global _SERVER
    if cfg.backend == "local":
        name = cfg.local_reader if role == "reader" else cfg.local_judge
        weights, mmproj = model_files(cfg.models_dir, name)
        if not (weights.is_file() and mmproj.is_file()):
            raise FileNotFoundError(f"Model {name} is not in {weights.parent.parent}; "
                                    "download it under Settings > Models.")
        if _SERVER is None:
            _SERVER = LlamaServer(_outputs_root(cfg) / "_logs")
        url = _SERVER.start(weights, mmproj, name)
        engine = ChatEngine(url, name, cfg.system_prompt, cfg.temperature, cfg.top_k, structured="grammar")
        engine.in_flight = 2  # see read_frames; other servers get one request at a time
        return engine
    model = cfg.backend_model_id if role == "reader" else cfg.judge_model_id
    return ChatEngine(cfg.base_url, model, cfg.system_prompt, cfg.temperature, cfg.top_k,
                      api_key=cfg.api_key or None)


_ROLES = {"reader": "reader", "judge": "second opinion"}  # as the timeline names them


def _holds(cfg: Config, name: str) -> bool:
    """Whether the bundled server is running with model `name` already loaded."""
    s = _SERVER
    return bool(s is not None and s.proc is not None and s.proc.poll() is None
                and s.model == model_files(cfg.models_dir, name)[0])


def loaded_model(cfg: Config) -> str | None:
    """"reader: <id>" or "second opinion: <id>" for what the bundled server holds now, else None."""
    if cfg.backend == "local":
        for role, name in (("reader", cfg.local_reader), ("judge", cfg.local_judge)):
            if _holds(cfg, name):
                return f"{_ROLES[role]}: {name}"
    return None


def _ready(cfg: Config, role: str, engine: Engine | None, timeline, on_loading) -> tuple[Engine, bool]:
    """The engine for `role`, made (loading its model) if none was passed in, and checked. Says so when a
    local model has to load; the second value is whether one did."""
    name = cfg.local_reader if role == "reader" else cfg.local_judge
    loads = engine is None and cfg.backend == "local" and not _holds(cfg, name)
    if loads:
        other = "judge" if role == "reader" else "reader"
        # The judge always follows the reader; the reader follows a judge only if the last video left it loaded.
        swap = role == "judge" and name != cfg.local_reader or role == "reader" and _holds(cfg, cfg.local_judge)
        verb = f"Unloading {_ROLES[other]}, loading" if swap else "Loading"
        timeline(f"{verb} {_ROLES[role]}: {name}")
        if on_loading is not None:
            on_loading(role, name)
    t0 = time.perf_counter()
    if engine is None:
        engine = make_engine(cfg, role)
    # verify_model_available is ChatEngine-specific (not part of the Engine
    # protocol), so guard with hasattr to keep other engines pluggable.
    if hasattr(engine, "verify_model_available"):
        engine.verify_model_available()
    if loads:
        timeline(f"{_ROLES[role].capitalize()} ready ({_took(time.perf_counter() - t0)})")
    return engine, loads


def _outputs_root(cfg: Config) -> Path:
    """Resolve the configured output root against the project root."""
    root = Path(cfg.outputs_dir)
    return root if root.is_absolute() else _ROOT / root


def _check_writable(root: Path) -> None:
    """Fail before a model loads, not after, when results can't be saved."""
    try:
        root.mkdir(parents=True, exist_ok=True)
        probe = root / ".write-test"  # not tempfile: on Windows it retries for ages in a folder it may not write to
        probe.touch()
        probe.unlink()
    except OSError as e:
        raise RuntimeError(f"Can't write to the output folder {root}. Choose another one under Settings. ({e})") from e


def _fmt_hms(seconds: float) -> str:
    """Humanize a DURATION as HH:MM:SS.mmm (milliseconds dropped at >= 1 hour).

    For runtime/elapsed display only - never used for the spreadsheet's per-frame
    video timestamps, which stay integer seconds.
    """
    s = max(0.0, float(seconds))
    h = int(s // 3600)
    m = int((s % 3600) // 60)
    sec = s % 60
    if h >= 1:
        return f"{h:02d}:{m:02d}:{int(sec):02d}"  # ms negligible at hour scale
    return f"{h:02d}:{m:02d}:{sec:06.3f}"


def _took(seconds: float) -> str:
    """A duration for the timeline: "10 s", "2:09", "1:02:05"."""
    s = round(max(0.0, seconds))
    if s < 60:
        return f"{s} s"
    return f"{s // 60}:{s % 60:02d}" if s < 3600 else f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


class Timeline:
    """The scan's story, one "HH:MM:SS  text" line at a time: shown at once, and appended to a run's run.log.
    Lines from before the run folder exists are held back and written when attach() names the file."""

    def __init__(self, show=None) -> None:
        self.show, self.file, self._held = show, None, []
        self._lock = threading.Lock()  # sampling and reading both report

    def __call__(self, text: str) -> None:
        line = f"{datetime.now():%H:%M:%S}  {text}"
        with self._lock:
            if self.show is not None:
                self.show(line)
            self._held.append(line)
            self._write()

    def attach(self, file: Path) -> None:
        with self._lock:
            self.file = file
            self._write()

    def _write(self) -> None:
        if self.file is None or not self._held:
            return
        with suppress(OSError), self.file.open("a", encoding="utf-8") as f:  # a lost log line must not end a scan
            f.write("".join(line + "\n" for line in self._held))
            self._held.clear()


@dataclass
class SampledFrame:
    second: float      # where the sample's window starts in the video, in seconds (whole numbers as int)
    frame_path: Path   # saved sampled frame (already filtered) in all_frames/


@dataclass
class PartialRun:
    """Snapshot of a cancelled run - enough to optionally write a partial Excel."""
    cfg: Config
    base: Path
    settings_path: Path
    frames: list[SampledFrame]
    results: list[ReadResult]
    judge_results: list[ReadResult] | None
    stage: str
    of: str = ""  # how many frames the whole video has: "97", or "about 97" when cancelled while sampling


class VideoError(Exception):
    """This video can't be read (not found, won't open, no frame rate, no frames): a queue skips it and goes
    on. `kind` is the error type named in front of the message when it was the only video."""
    def __init__(self, message: str, kind: str = "RuntimeError") -> None:
        super().__init__(message)
        self.kind = kind


class Cancelled(Exception):
    """Raised when the user cancels a run; carries a PartialRun for optional save."""
    def __init__(self, partial: PartialRun | None = None):
        super().__init__("Run cancelled by user")
        self.partial = partial
        self.expected: int | None = None  # frames in the whole video, estimated, if sampling was cut short


# --------------------------------------------------------------------------
# Filtering
# --------------------------------------------------------------------------
def _adaptive_factor(h: int, w: int, p: FilterParams) -> float:
    """Scale factor: enlarge small frames toward target, clamp to the ceiling.

    Small crops are upscaled (capped) to give the reader more pixels; large
    frames are left alone; anything above the ceiling is clamped down so the
    encoded image never blows past the model context (which yields empty reads).
    """
    long = max(h, w)
    if long < p.upscale_target_long_side:
        factor = min(p.upscale_target_long_side / long, p.upscale_max_factor)
    else:
        factor = 1.0
    if long * factor > p.upscale_max_long_side:
        factor = p.upscale_max_long_side / long
    return factor


def _resize_adaptive(img: np.ndarray, p: FilterParams) -> np.ndarray:
    h, w = img.shape[:2]
    f = _adaptive_factor(h, w, p)
    if abs(f - 1.0) < 1e-3:
        return img
    interp = cv2.INTER_CUBIC if f > 1.0 else cv2.INTER_AREA
    return cv2.resize(img, None, fx=f, fy=f, interpolation=interp)


def apply_filter(img: np.ndarray, filter_name: str, p: FilterParams) -> np.ndarray:
    """Apply the named filter to a BGR frame, returning a BGR image to save/read.

    'unfiltered' is the original frame untouched. Every other variant converts
    to grayscale, applies its transform, then adaptively upscales (capped).
    """
    if filter_name == "unfiltered":
        return img  # original frame, untouched (intentionally not size-capped)

    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    if filter_name == "greyscale":
        out = g
    elif filter_name == "contrast":
        clahe = cv2.createCLAHE(
            clipLimit=p.contrast_clip_limit,
            tileGridSize=(p.contrast_tile_grid, p.contrast_tile_grid),
        )
        out = clahe.apply(g)
    elif filter_name == "black_and_white":
        if p.binary_threshold is None:
            _, out = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        else:
            _, out = cv2.threshold(g, p.binary_threshold, 255, cv2.THRESH_BINARY)
    elif filter_name == "adaptive":
        method = (
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C
            if p.adaptive_method == "gaussian"
            else cv2.ADAPTIVE_THRESH_MEAN_C
        )
        out = cv2.adaptiveThreshold(
            g, 255, method, cv2.THRESH_BINARY, p.adaptive_block_size, p.adaptive_c
        )
    else:
        raise ValueError(f"Unknown filter: {filter_name!r}")

    out_bgr = cv2.cvtColor(out, cv2.COLOR_GRAY2BGR)
    return _resize_adaptive(out_bgr, p)


# --------------------------------------------------------------------------
# Intake
# --------------------------------------------------------------------------
def _short(stem: str) -> str:
    """A video's name for its run folder and spreadsheet: Windows allows 255 characters, with the time and model."""
    return stem[:100]


def _safe(text: str) -> str:
    """Make text safe to use in a folder name."""
    return re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-")


def intake(
    video_path: str | Path, cfg: Config, run_name: str | None = None,
) -> tuple[Path, Path, Path]:
    """Verify the video exists and create a fresh run folder.

    The folder is Outputs/<video stem>_<YYYYmmdd-HHMMSS>_<model id>[_<run name>]/
    holding {all_frames,flagged_frames}, the xlsx, settings.txt and run.log. It is
    never overwritten: if the name is taken, -2, -3 ... is appended. The video is
    read in place (no copy). Returns (base_dir, frames_dir, flagged_dir).
    """
    video_path = Path(video_path)
    if not video_path.is_file():
        raise VideoError(f"Video not found: {video_path}", "FileNotFoundError")
    model = cfg.local_reader if cfg.backend == "local" else cfg.backend_model_id
    name = f"{_short(video_path.stem)}_{datetime.now():%Y%m%d-%H%M%S}_{_safe(model)}"
    if run_name and _safe(run_name):
        name += f"_{_safe(run_name)}"
    root = _outputs_root(cfg)
    base, n = root / name, 1
    while True:
        try:
            base.mkdir(parents=True)
            break
        except FileExistsError:
            n += 1
            base = root / f"{name}-{n}"
    frames_dir = base / "all_frames"
    flagged_dir = base / "flagged_frames"
    frames_dir.mkdir()
    flagged_dir.mkdir()
    return base, frames_dir, flagged_dir


# --------------------------------------------------------------------------
# Sampling (no AI) - the selected filter is applied here, at save time
# --------------------------------------------------------------------------
def _sharpness(frame: np.ndarray) -> float:
    """Variance of the Laplacian at full size, 64-bit. meanStdDev gives numpy's .var() 6x faster."""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    return float(cv2.meanStdDev(cv2.Laplacian(gray, cv2.CV_64F))[1][0, 0] ** 2)


def _glance(frame: np.ndarray) -> np.ndarray:
    """A small, slightly blurred grey copy, to see whether the display changed between two frames."""
    small = cv2.resize(frame, (160, max(1, round(160 * frame.shape[0] / frame.shape[1]))), interpolation=cv2.INTER_AREA)
    return cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (0, 0), 1)


def _score(frame: np.ndarray) -> tuple[float, np.ndarray]:
    return _sharpness(frame), _glance(frame)


def _sharpest(window, scorers: ThreadPoolExecutor) -> np.ndarray | None:
    """The sharpest frame of `window` (an iterator) that was not caught while the display changed: of every 16
    frames, only the third that differs least from its neighbours counts, plus those that differ by no more than
    camera noise does (up to 3 grey levels; a digit that changes makes 14 or more). Two numbers on top of each
    other look sharp too, and can read as a number that was never shown. The first one on a tie; None if the window
    is empty. Scored on several threads while the next frame decodes, with at most 17 frames in memory."""
    best_sharp, best, last = -1.0, None, None
    window = iter(window)
    while batch := [(frame, scorers.submit(_score, frame)) for frame in islice(window, 16)]:
        sharp, looks = zip(*(score.result() for _, score in batch))
        before = (last if last is not None else looks[0], *looks)
        steps = [float(np.percentile(cv2.absdiff(a, b), 99)) for a, b in zip(before, looks)] + [0.0]
        change = [max(pair) for pair in zip(steps, steps[1:])]  # to the frame before and the one after
        limit = max(sorted(change)[(len(batch) - 1) // 3], 3)
        for i, (frame, _) in enumerate(batch):
            if change[i] <= limit and sharp[i] > best_sharp:
                best_sharp, best = sharp[i], frame
        last = looks[-1]
        del batch  # or it stays in memory while the next one fills
    return best


def _mp4_seconds(path: str | Path) -> float | None:
    """How long an mp4 or mov plays, from its header; None for other files. A trimmed clip can hold more frames
    than it plays, and OpenCV counts them all."""
    try:
        with open(path, "rb") as f:
            while len(head := f.read(8)) == 8:
                (size, kind), used = struct.unpack(">I4s", head), 8
                if size == 1:  # the real size follows, 64-bit
                    size, used = struct.unpack(">Q", f.read(8))[0], 16
                if kind == b"mvhd":
                    layout = ">3x16xIQ" if f.read(1) == b"\1" else ">3x8xII"  # version 1 has 64-bit times
                    scale, length = struct.unpack(layout, f.read(struct.calcsize(layout)))
                    return length / scale
                if kind == b"moov":
                    continue  # its parts come next
                if size < used:
                    return None
                f.seek(size - used, 1)
    except (OSError, struct.error, ZeroDivisionError):
        pass
    return None


def sample_frames(
    video_path: str | Path, cfg: Config, frames_dir: Path,
    progress=None, cancel=None, sink=None, on_frame=None, on_short=None,
) -> list[SampledFrame]:
    """Sample one frame per window (1/samples_per_second), filter it, and save it.

    laplacian (default): pick the sharpest frame in each window by variance of
    the Laplacian, leaving out frames caught while the display changed. first_frame: take the first frame of each window. The saved
    image is the SELECTED FILTER applied to the chosen frame - i.e. exactly what
    the model will read. `progress`, if given, is called as
    progress(stage, current, total). If a `cancel` Event is set, raise Cancelled
    at the next window boundary. `sink`, if given, is the list to append into (so
    a caller still holds the partial frames after a cancellation). `on_frame`, if
    given, is called with each frame as soon as it is saved. `on_short(message)`, if
    given, is called when clearly fewer frames came out than the file says it holds.
    """
    frames: list[SampledFrame] = sink if sink is not None else []
    # FFmpeg only: when it finds no video, OpenCV would try Windows' own reader, which hangs on a sound-only file
    cap = cv2.VideoCapture(str(video_path), cv2.CAP_FFMPEG)
    if not cap.isOpened():
        raise VideoError(f"Cannot open video: {video_path}")
    scorers = ThreadPoolExecutor(8)
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        if not fps or fps <= 0:
            raise VideoError(f"Invalid FPS ({fps}) for video: {video_path}")
        window = max(1, int(round(fps / cfg.samples_per_second)))  # frames per sample
        promised = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        if seconds := _mp4_seconds(video_path):
            promised = min(promised, seconds * fps)
        est_total = max(1, int(promised) // window)
        # Seconds per sample. Windows are whole frames, so a rate that doesn't divide the frame rate (0.7,
        # 7) or exceeds it steps by the window's real length. A 29.97 fps video counts as 30, so one per
        # second is still labelled 0, 1, 2 (0.1% off the clock).
        step, nominal = window / fps, max(1, round(fps))
        if abs(fps / nominal - 1) < 0.005 and abs(window * cfg.samples_per_second - nominal) < 1e-6:
            step = 1 / cfg.samples_per_second
        method = cfg.sampling_method
        if method not in ("laplacian", "first_frame"):
            raise ValueError(f"Unknown sampling method: {method!r}")
        n = decoded = 0

        def grab():
            nonlocal decoded
            ok, frame = cap.read()
            decoded += bool(ok)
            return ok, frame

        # Walk the video one window at a time, keeping exactly one frame per window.
        # The final window may be short (partial trailing second) - still sampled.
        while True:
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            # read every frame in the window so capture stays positioned
            shots = (fr for ok, fr in (grab() for _ in range(window)) if ok)
            if method == "first_frame":
                best_frame = next(shots, None)
                for _ in shots:
                    pass
            else:
                best_frame = _sharpest(shots, scorers)
            if best_frame is None:
                break
            # Apply the selected filter now: the file on disk IS the model input.
            filtered = apply_filter(best_frame, cfg.filter_name, cfg.filter_params)
            h, w = filtered.shape[:2]
            if cfg.frame_long_side and max(h, w) > cfg.frame_long_side:  # shrink only, never enlarge
                k = cfg.frame_long_side / max(h, w)
                filtered = cv2.resize(filtered, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA)
            t = round(n * step, 3)
            frame_path = frames_dir / f"t{n:04d}.png"  # the sample's number, not its time
            frame_path.write_bytes(cv2.imencode(".png", filtered)[1])  # imwrite fails on a path with ° or é
            frames.append(SampledFrame(second=int(t) if t == int(t) else t, frame_path=frame_path))
            n += 1
            if on_frame is not None:
                on_frame(frames[-1])
            if progress is not None:
                progress("sampling", n, est_total)
        # OpenCV gives no error for a damaged file: it just stops early. Short means under 95% of the promised
        # frames and two windows or more, so a slightly wrong count in a healthy file says nothing.
        if on_short is not None and decoded and decoded < 0.95 * promised and promised - decoded >= 2 * window:
            digits = 0 if promised / fps >= 10 else 1
            on_short(f"Only {decoded / fps:.{digits}f} of about {promised / fps:.{digits}f} seconds could be read from "
                     f"{Path(video_path).name}. The file may be damaged or cut short, or its stated length may be wrong: "
                     "check that the last reading matches the end of the video. The readings that were made are kept.")
        return frames
    finally:
        scorers.shutdown()
        cap.release()


# --------------------------------------------------------------------------
# Reading (per frame, stateless via the engine)
# --------------------------------------------------------------------------
CACHE_NAME = "read_cache.jsonl"
_KEY_ATTRS = ("engine_name", "system_prompt", "temperature", "top_k", "seed", "max_tokens", "structured", "logprobs",
              "level")


def _cache_key(frame_path: Path, engine: Engine) -> str:
    """Hash of the frame bytes plus every engine setting that changes the answer."""
    h = hashlib.sha256(frame_path.read_bytes()).hexdigest()
    cfg = json.dumps([getattr(engine, a, None) for a in _KEY_ATTRS])
    return f"{h}|{cfg}"


def read_frames(
    frames: Iterable[SampledFrame], engine: Engine,
    progress=None, stage: str = "reading", cancel=None, sink=None, cache: Path | None = None, total=None,
    on_reading=None,
) -> list[ReadResult]:
    """Read each saved (already-filtered) frame through the engine.

    The frame on disk is already the filtered model input (see sample_frames), so
    no filtering happens here. `progress`, if given, is called as
    progress(stage, current, total). If a `cancel` Event is set, raise Cancelled
    at the next frame boundary. `sink`, if given, is the list to append into (so a
    caller still holds the partial reads after a cancellation). `total`, a function,
    replaces len(frames) when more frames are still coming. `on_reading(frame, result)`,
    if given, is called after each read. `cache`, if given,
    is a jsonl file of earlier reads: a frame with the same bytes and engine
    settings reuses its stored ReadResult (reads are deterministic), and every new
    read is appended at once, so a killed run resumes where it stopped.

    An engine with `in_flight` = 2 gets the next frame while it still reads this one,
    so the bundled server never waits for the next request. It still reads one frame
    at a time: the readings and their confidence are exactly the same.
    """
    results: list[ReadResult] = sink if sink is not None else []
    done: dict[str, ReadResult] = {}
    if cache is not None and cache.is_file():
        text = cache.read_text(encoding="utf-8")
        if text and not text.endswith("\n"):  # torn last line: end it so the next append is not glued on
            with cache.open("a", encoding="utf-8") as f:
                f.write("\n")
        for line in text.splitlines():
            try:
                rec = json.loads(line)
                done[rec["k"]] = ReadResult(**rec["r"])
            except (ValueError, KeyError, TypeError):
                continue  # a half-written last line from a killed run
    total = total or (lambda: len(frames))
    in_flight = getattr(engine, "in_flight", 1)
    cancelled = False
    asked: deque = deque()  # (frame, cache key, stored result or None, read in progress or None), oldest first

    def settle() -> None:
        sf, key, r, reading = asked.popleft()
        if r is None:
            r = reading.result()
            if cache is not None:
                cache.parent.mkdir(parents=True, exist_ok=True)
                with cache.open("a", encoding="utf-8") as f:
                    f.write(json.dumps({"k": key, "r": asdict(r)}) + "\n")
                done[key] = r
        results.append(r)
        if on_reading is not None:
            on_reading(sf, r)
        if progress is not None:
            progress(stage, len(results), total())

    with ThreadPoolExecutor(in_flight) as readers:
        for sf in frames:
            if cancel is not None and cancel.is_set():
                cancelled = True
                break
            key = _cache_key(sf.frame_path, engine) if cache is not None else None
            r = done.get(key)
            # engine.read accepts a path and fails fast if the file is missing.
            asked.append((sf, key, r, readers.submit(engine.read, sf.frame_path) if r is None else None))
            if len(asked) >= in_flight:
                settle()
        while asked:  # also on cancel: a read already asked for is kept
            settle()
    if cancelled:
        raise Cancelled()
    return results


def _sample_and_read(video_path, cfg, frames_dir, engine, frames, results, cache, progress, cancel, log,
                     timeline, short, on_reading=None) -> None:
    """Sample on a second thread and read each frame as soon as it is saved; fills `frames` and `results`."""
    saved: queue.SimpleQueue = queue.SimpleQueue()  # frames in order, then None
    stop = threading.Event()  # reading failed: no point in sampling on
    expected = 0
    t0 = time.perf_counter()
    timeline("Picking frames and first read started")

    def hand_over(frame: SampledFrame) -> None:
        if stop.is_set():
            raise Cancelled()
        saved.put(frame)

    def sampled(stage: str, cur: int, total: int) -> None:
        nonlocal expected
        expected = total
        if progress is not None:
            progress(stage, cur, total)

    def sample() -> None:
        try:
            sample_frames(video_path, cfg, frames_dir, progress=sampled, cancel=cancel, sink=frames,
                          on_frame=hand_over, on_short=short.append)
            log(f"sampling: {_fmt_hms(time.perf_counter() - t0)}  ({len(frames)} frames, read meanwhile)")
            if frames:
                timeline(f"Picking frames finished: {len(frames)} frames ({_took(time.perf_counter() - t0)})")
        finally:
            saved.put(None)

    with ThreadPoolExecutor(1) as ex:  # leaving the block waits for the sampler, so `frames` is final
        sampler = ex.submit(sample)

        def arriving():
            while (frame := saved.get()) is not None:
                yield frame

        try:
            read_frames(arriving(), engine, progress=progress, cancel=cancel, sink=results, cache=cache, on_reading=on_reading,
                        total=lambda: len(frames) if sampler.done() else max(expected, len(frames)))
            sampler.result()  # raises what stopped the sampler, if anything did
        except Cancelled as c:
            if not sampler.done() or sampler.exception() is not None:
                c.expected = max(expected, len(frames))
            raise
        finally:
            stop.set()
    if not frames:
        raise VideoError(f"No frames sampled from video: {video_path}")
    log(f"reading: {_fmt_hms(time.perf_counter() - t0)}")
    timeline(f"First read finished: {len(results)} frames ({_took(time.perf_counter() - t0)})")


# --------------------------------------------------------------------------
# Excel output
# --------------------------------------------------------------------------
EXCEL_HEADERS = [
    "time_s", "frame", "raw_reading", "judge_reading", "parsed_value",
    "format_check", "range_check", "temporal_check", "judge", "flagged",
    "flag_reason", "confidence", "read_confidence", "flagged_value",
]
_FLAG_FILL = PatternFill("solid", fgColor="FFC7CE")
_HEAD_FILL = PatternFill("solid", fgColor="D9E1F2")


def _add_chart(ws) -> None:
    """The readings-over-time chart: parsed values as a line, flagged ones as red markers."""
    n = ws.max_row
    col = EXCEL_HEADERS.index("read_confidence") + 1
    chart = LineChart()
    chart.title, chart.x_axis.title, chart.y_axis.title = "Readings over time", "time_s", "reading"
    chart.add_data(Reference(ws, min_col=5, min_row=1, max_row=n), titles_from_data=True)
    chart.add_data(Reference(ws, min_col=col + 1, min_row=1, max_row=n), titles_from_data=True)
    chart.set_categories(Reference(ws, min_col=1, min_row=2, max_row=n))
    chart.series[1].marker.symbol = "circle"
    chart.series[1].marker.size = 8
    chart.series[1].marker.graphicalProperties.solidFill = "C00000"
    chart.series[1].graphicalProperties.line.noFill = True  # markers only
    chart.x_axis.delete = chart.y_axis.delete = False
    chart.width, chart.height = 24, 11
    ws.add_chart(chart, f"{ws.cell(1, col + 3).column_letter}2")


def write_excel(
    video_name: str,
    frames: list[SampledFrame],
    results: list[ReadResult],
    validations: list[FrameValidation],
    out_path: str | Path,
) -> Path:
    """Write one row per sampled frame from the validation results.

    parsed_value is written as a real number (float) so the column charts cleanly
    and avoids Excel's "number stored as text" warning. raw_reading and
    judge_reading are kept as the models' verbatim text - never altered or coerced.
    The check columns are empty when their check is off.
    """
    wb = Workbook()
    ws = wb.active
    title = re.sub(r"[\[\]]", "_", video_name)[:31].strip("'")  # Excel: no brackets, 31 characters, no ' at the ends
    ws.title = title if title.lower() not in ("", "history") else "video"  # and it keeps "History" for itself
    ws.append(EXCEL_HEADERS)
    for c in ws[1]:
        c.font, c.fill = Font(bold=True), _HEAD_FILL
    ws.freeze_panes = "A2"
    for sf, r, fv in zip(frames, results, validations):
        parsed_num = float(fv.parsed_value) if fv.parsed_value is not None else ""
        ws.append([
            sf.second,
            sf.frame_path.name,
            r.raw_text,                                        # verbatim back-end read
            fv.judge_raw if fv.judge_raw is not None else "",  # verbatim judge read
            parsed_num,                                        # numeric (float) or blank
            fv.format_check,
            fv.range_check,
            fv.temporal_check,
            fv.judge,
            "yes" if fv.flagged else "no",
            ";".join(fv.flag_reasons),
            "N/A" if fv.confidence is None else fv.confidence,
            # the engine's measured min token probability (not the judge confidence above)
            "N/A" if r.confidence is None else r.confidence,
            # same value, only on flagged rows: the chart's marker-only series
            parsed_num if fv.flagged and parsed_num != "" else None,
        ])
        if fv.flagged:
            for c in ws[ws.max_row]:
                c.fill = _FLAG_FILL
    n = ws.max_row
    if n > 1:
        col = EXCEL_HEADERS.index("read_confidence") + 1
        letter = ws.cell(1, col).column_letter
        ws.conditional_formatting.add(f"{letter}2:{letter}{n}", ColorScaleRule(
            start_type="num", start_value=0.5, start_color="F8696B",
            end_type="num", end_value=1, end_color="63BE7B"))
        _add_chart(ws)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return out_path


# --------------------------------------------------------------------------
# Hardware (which GPU does the model run on?)
# --------------------------------------------------------------------------
def _nvidia_smi_query() -> list[tuple[int, int, str]] | None:
    """One-shot nvidia-smi snapshot: [(mem_used_MiB, util_pct, name), ...] or None.

    Returns None when nvidia-smi is absent or errors (e.g. no NVIDIA driver).
    """
    try:
        out = subprocess.run(
            ["nvidia-smi",
             "--query-gpu=memory.used,utilization.gpu,name",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),  # no console flash in the windowed exe
        )
    except (FileNotFoundError, OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    rows: list[tuple[int, int, str]] = []
    for line in out.stdout.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 3:
            try:
                rows.append((int(parts[0]), int(parts[1]), parts[2]))
            except ValueError:
                continue
    return rows or None


def check_gpu(cfg: Config) -> str:
    """Probe whether the reader model runs on the NVIDIA dGPU.

    Fires a few tiny reads at the configured back-end model while polling
    nvidia-smi GPU utilisation. A util spike during our probe means the dGPU is
    doing the work (green); a flat dGPU means the model is on the Intel iGPU/CPU
    (yellow). Returns a human-readable verdict for the GUI. It cannot name the
    Intel device specifically - "not the dGPU" is the actionable signal.
    """
    base = _nvidia_smi_query()
    if base is None:
        return "⚠️ nvidia-smi unavailable - cannot detect GPU (NVIDIA driver missing?)."
    gpu_name = base[0][2]

    try:
        engine = make_engine(cfg, "reader")
        engine.verify_model_available()
    except Exception as e:  # surface clearly, never crash the GUI
        return f"⚠️ The reader model could not be reached: {e}"

    probe = np.full((64, 128, 3), 30, np.uint8)
    cv2.putText(probe, "8.8", (10, 46), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 2)
    ok, buf = cv2.imencode(".png", probe)
    if not ok:
        return "⚠️ Could not build a probe image."
    img = buf.tobytes()

    util_peak = 0
    polling = True

    def _poll() -> None:
        nonlocal util_peak
        while polling:
            snap = _nvidia_smi_query()
            if snap:
                util_peak = max(util_peak, max(r[1] for r in snap))
            time.sleep(0.15)

    t = threading.Thread(target=_poll, daemon=True)
    t.start()
    try:
        for _ in range(3):  # a few reads so the poller catches the util spike
            engine.read(img)
    except Exception as e:
        return f"⚠️ Probe read failed: {e}"
    finally:
        polling = False
        t.join(timeout=1)

    after = _nvidia_smi_query()
    mem_after = max(r[0] for r in after) if after else base[0][0]
    if util_peak >= 15:  # the dGPU clearly did our probe's compute
        return (f"🟢 dGPU in use - {gpu_name} "
                f"(VRAM {mem_after} MiB, peak util {util_peak}% during probe).")
    return (f"🟡 NOT on dGPU - {gpu_name} stayed idle during the probe "
            f"(peak util {util_peak}%). Model is likely on the Intel iGPU/CPU. "
            "Check the model server's GPU settings, then check again.")


# --------------------------------------------------------------------------
# Settings / run log
# --------------------------------------------------------------------------
def _write_settings_header(path: Path, video_path: Path, cfg: Config) -> None:
    """Write the settings used for this run; timing lines are appended later."""
    v = cfg.validation
    lines = [
        "Video OCR Software - run settings (Steady try-out build)",
        f"video: {video_path.name}",
        f"timestamp: {datetime.now().isoformat(timespec='seconds')}",
        "",
        "[sampling]",
        f"samples_per_second: {cfg.samples_per_second}",
        f"sampling_method: {cfg.sampling_method}",
        "",
        "[filtering]",
        f"filter_name: {cfg.filter_name}",
        f"frame_long_side: {cfg.frame_long_side or 'full size'}",
        "",
        "[reading/format]",
        f"format_mask: {cfg.format_mask}",
        f"allow_negative: {cfg.allow_negative}",
        f"system_prompt: {cfg.system_prompt}",
        "",
        "[connection]",
        f"backend: {cfg.backend}",
        f"local_reader: {cfg.local_reader}",
        f"local_judge: {cfg.local_judge}",
        f"base_url: {cfg.base_url}",
        f"backend_model_id: {cfg.backend_model_id}",
        f"judge_model_id: {cfg.judge_model_id}",
        f"temperature: {cfg.temperature}",
        f"top_k: {cfg.top_k}",
        "",
        "[validation]",
        f"enabled: {v.enabled}",
        f"format_check: {v.format_check}",
        f"range_check: {v.range_check}",
        f"range_min: {v.range_min}",
        f"range_max: {v.range_max}",
        f"temporal_check: {v.temporal_check}",
        f"temporal_window: {v.temporal_window}",
        f"temporal_cutoff: {v.temporal_cutoff}",
        f"judge: {v.judge}",
        f"judge_swap_mode: {v.judge_swap_mode}",
        "",
        "[hardware]",
    ]
    # Passive snapshot (no probe inference) of what the NVIDIA GPU shows at start.
    smi = _nvidia_smi_query()
    if smi:
        for mem, util, name in smi:
            lines.append(f"nvidia_gpu: {name} (VRAM in use {mem} MiB, util {util}%)")
    else:
        lines.append("nvidia_gpu: nvidia-smi unavailable")
    lines += ["", "[timing]"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------
# Partial finalize (after a cancellation, on user request)
# --------------------------------------------------------------------------
def finalize_partial(partial: PartialRun) -> Path:
    """Write a clearly-stamped PARTIAL Excel from a cancelled run's completed reads.

    Keeps every frame the reader finished; frames the second opinion had not reached
    have blank judge columns. The file is named <name>_PARTIAL.xlsx and both the sheet
    and settings.txt are stamped, so a partial is never mistaken for a full run.
    """
    cfg = partial.cfg
    results = partial.results
    frames = partial.frames[:len(results)]  # only frames actually read
    jr = partial.judge_results
    if jr is not None:
        jr = jr + [None] * (len(results) - len(jr))
    validations = validate(results, jr, cfg)

    flagged_dir = partial.base / "flagged_frames"
    flagged_dir.mkdir(parents=True, exist_ok=True)
    for sf, fv in zip(frames, validations):
        if fv.flagged:
            shutil.copy2(sf.frame_path, flagged_dir / sf.frame_path.name)

    stamp = f"CANCELLED - PARTIAL ({len(results)} of {partial.of} frames read"
    stamp += f", {len(partial.judge_results)} with a second opinion)" if jr is not None else ")"
    with partial.settings_path.open("a", encoding="utf-8") as f:
        f.write(stamp + "\n")

    out_path = partial.base / f"{partial.base.name}_PARTIAL.xlsx"
    write_excel(f"{partial.base.name} (PARTIAL)", frames, results, validations, out_path)
    return out_path


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------
def process_video(
    video_path: str | Path,
    cfg: Config,
    engine: Engine | None = None,
    judge_engine: Engine | None = None,
    on_manual_swap=None,
    progress=None,
    on_flagged=None,
    log=None,
    cancel=None,
    run_name: str | None = None,
    on_reading=None,
    on_loading=None,
    on_warning=None,
    place: str = "",
) -> Path:
    """Full pipeline: intake -> sample+filter, reading meanwhile -> validate -> Excel.

    Each stage is wall-clock timed; timing lines (humanized HH:MM:SS.mmm) are
    appended to settings.txt. The timeline (see Timeline; `place` is " (1 of 2)"
    in a queue) goes to `log(line)`, the front-end console pane, and to run.log;
    `log` may be a Timeline the caller goes on using. `on_loading(role, model)` is
    called before a local model loads, `on_warning(message)` when the video is
    done but something is doubtful. The back-end pass completes fully, then (if the judge is enabled) the
    judge pass runs as an independent second read pass. Validation flags readings
    and flagged frames are COPIED (never moved/altered) into flagged_frames/.
    Fails fast if a model is unavailable. If a `cancel` Event is set mid-run, the
    sample/read loops raise Cancelled (carrying a PartialRun) at the next frame
    boundary, which the caller may finalize via finalize_partial(). Each run gets a
    new folder (see intake), optionally tagged with `run_name`; its run.log holds the
    timeline and any traceback. Reads are cached under the outputs root, so
    re-running a killed video re-reads only the missing frames.
    """
    video_path = Path(video_path)
    started = time.perf_counter()
    timeline = log if isinstance(log, Timeline) else Timeline(log)
    _check_writable(_outputs_root(cfg))
    timeline(f"{video_path.name}{place} started")
    engine, _ = _ready(cfg, "reader", engine, timeline, on_loading)

    base, frames_dir, flagged_dir = intake(video_path, cfg, run_name)
    settings_path = base / "settings.txt"
    _write_settings_header(settings_path, video_path, cfg)

    def _log(line: str, *also: Path) -> None:
        """Append a timing/summary line to settings.txt (and to any other file given)."""
        for path in (settings_path, *also):
            with path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")

    timeline.attach(base / "run.log")
    short: list[str] = []  # warnings from sampling, told once the video is done

    run_t0 = time.perf_counter()
    frames: list[SampledFrame] = []
    results: list[ReadResult] = []
    judge_list: list[ReadResult] = []
    judge_results: list[ReadResult] | None = None
    stage = "reading"
    cache = _outputs_root(cfg) / CACHE_NAME
    try:
        # --- sampling and reading (back-end pass), overlapped ---
        _sample_and_read(video_path, cfg, frames_dir, engine, frames, results, cache, progress, cancel, _log,
                         timeline, short, on_reading)

        # --- judging (separate model, after the back-end pass) ---
        if cfg.validation.enabled and cfg.validation.judge:
            stage = "judging"
            if cfg.backend == "endpoint" and cfg.validation.judge_swap_mode == "manual" \
                    and on_manual_swap is not None:
                on_manual_swap()  # block until the user loads the judge model
                if cancel is not None and cancel.is_set():  # cancelled instead: the judge may not be there
                    raise Cancelled()
            judge_engine, loaded = _ready(cfg, "judge", judge_engine, timeline, on_loading)  # local: swaps the server
            if not loaded:
                timeline("Second opinion started")
            t0 = time.perf_counter()
            read_frames(frames, judge_engine, progress=progress, stage="judging",
                        cancel=cancel, sink=judge_list, cache=cache)
            judge_results = judge_list
            _log(f"judging: {_fmt_hms(time.perf_counter() - t0)}")
            timeline(f"Second opinion finished: {len(judge_list)} frames ({_took(time.perf_counter() - t0)})")

        # --- validation ---
        if progress is not None:
            progress("validating", 0, 1)  # switch the status label off the read stage
        t0 = time.perf_counter()
        validations = validate(results, judge_results, cfg)
        _log(f"validation: {_fmt_hms(time.perf_counter() - t0)}")

        # Copy (never move) flagged frames for human review, counting as we go.
        flagged_n = 0
        for sf, fv in zip(frames, validations):
            if fv.flagged:
                shutil.copy2(sf.frame_path, flagged_dir / sf.frame_path.name)
                flagged_n += 1
        # Report the count structurally (the GUI tally must not depend on parsing a
        # human-readable log line); the log line below is for the file/console only.
        if on_flagged is not None:
            on_flagged(flagged_n)
        _log(f"flagged: {flagged_n}")
        timeline(f"Flagged: {flagged_n}")
        for message in short:
            timeline(f"Warning: {message}")
            if on_warning is not None:
                on_warning(message)

        out_path = base / f"{_short(video_path.stem)}.xlsx"
        write_excel(video_path.stem, frames, results, validations, out_path)
        _log(f"total: {_fmt_hms(time.perf_counter() - run_t0)}")
        timeline(f"Spreadsheet saved, total {_took(time.perf_counter() - started)}")
        return out_path
    except Cancelled as c:
        of = f"about {c.expected}" if c.expected else str(len(frames) or "an unknown number of")
        partial = PartialRun(
            cfg=cfg, base=base, settings_path=settings_path,
            frames=list(frames), results=list(results),
            judge_results=(list(judge_list) if judge_list else None), stage=stage, of=of,
        )
        _log(f"CANCELLED during {stage} ({len(results)} of {of} frames read)")
        during = "second opinion" if stage == "judging" else "first read"
        timeline(f"Cancelled during {during} ({len(results)} of {of} frames read)")
        raise Cancelled(partial) from None
    except Exception:
        _log(traceback.format_exc(), base / "run.log")
        raise
