"""session - one scan at a time, for any front end: start, cancel, judge swap, partial results.

No UI in here. A scan runs on its own thread and reports through emit(event, data); the front end
decides what to show. Everything that uses the one bundled model server (a scan, the GPU check,
removing a model) goes through here, so two of them can never run at once.
"""
from __future__ import annotations

import re
import subprocess
import threading
from pathlib import Path

import models
import pipeline
import runtime
import uistate
from config import Config
from pipeline import Cancelled, PartialRun


class Busy(Exception):
    def __init__(self, message: str = "A scan or GPU check is running. Try again when it finishes.") -> None:
        super().__init__(message)


def config_from_dict(values: dict) -> Config:
    """A Config from {setting: value}; checks are named "validation.<name>". Every value takes the type
    of its default; an unknown name is an error, never ignored."""
    cfg = Config()
    for name, value in values.items():
        part, _, key = name.rpartition(".")
        target = {"": cfg, "validation": cfg.validation}.get(part)
        if target is None or key not in vars(target) or key in ("validation", "filter_params"):
            raise ValueError(f"Unknown setting: {name}")
        if key in ("range_min", "range_max"):
            value = None if value in (None, "") else float(value)
        else:
            value = type(getattr(target, key))(value)
        setattr(target, key, value)
    return cfg


def gpu_name() -> str | None:
    gpus = pipeline._nvidia_smi_query()
    return gpus[0][2] if gpus else None


def health(models_dir: str, reader: str, judge: str) -> list[str]:
    """What is missing (empty = ready): the bundled model server runs and sees a GPU, both models are there."""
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
    return problems + [f"{m} is not downloaded (Settings > Models)." for m in dict.fromkeys([reader, judge])
                       if state.get(m) != "installed"]


class Session:
    """Events, in order: video {name, i, n}, then progress {stage, current, total}, reading {t, frame, read, conf},
    log {line}, waiting_swap {} and flagged {count} as they happen, video_done {sheet}; the last event is always
    one of done {}, cancelled {partial: bool} or error {message}."""

    def __init__(self) -> None:
        self.partial: PartialRun | None = None  # the last cancelled run, until saved or discarded
        self.run: Path | None = None            # run folder of the latest scan
        self._busy = threading.Lock()
        self._swap = threading.Event()
        self._cancel = threading.Event()

    def _claim(self) -> None:
        if not self._busy.acquire(blocking=False):
            raise Busy()

    def _free(self) -> None:
        """Stop the model server (no video memory held while idle), then let the next user in."""
        try:
            if pipeline._SERVER is not None:
                pipeline._SERVER.stop()
        finally:
            self._busy.release()

    def start(self, videos: list[Path], cfg: Config, emit) -> None:
        """Scan the videos in turn on a worker thread. Raises Busy if the model server is in use."""
        self._claim()
        self._swap.clear()
        self._cancel.clear()
        self.partial = None
        threading.Thread(target=self._work, args=(videos, cfg, emit), daemon=True).start()

    def _work(self, videos, cfg, emit) -> None:
        def swap_gate() -> None:
            emit("waiting_swap", {})
            self._swap.wait()
            self._swap.clear()

        last = "error", {"message": "The scan stopped unexpectedly."}
        try:
            for i, video in enumerate(videos, start=1):
                emit("video", {"name": video.name, "i": i, "n": len(videos)})
                sheet = pipeline.process_video(
                    video, cfg, on_manual_swap=swap_gate, cancel=self._cancel,
                    progress=lambda stage, cur, total: emit("progress", {"stage": stage, "current": cur, "total": total}),
                    on_reading=lambda sf, r: emit("reading", {
                        "t": sf.second, "frame": str(sf.frame_path), "read": uistate._reading(r.raw_text, None),
                        "conf": r.confidence}),
                    on_flagged=lambda n: emit("flagged", {"count": n}),
                    log=lambda line: emit("log", {"line": line}))
                self.run = Path(sheet).parent
                emit("video_done", {"sheet": str(sheet)})
            last = "done", {}
        except Cancelled as c:
            self.partial = c.partial
            self.run = c.partial.base if c.partial else self.run
            last = "cancelled", {"partial": c.partial is not None}
        except Exception as exc:  # surface failures loudly (HARD RULE #4)
            last = "error", {"message": f"{type(exc).__name__}: {exc}"}
        finally:
            try:
                self._free()
            finally:
                emit(*last)  # always: the front end waits for it

    def resume(self) -> None:
        """The user has loaded the second-opinion model: go on."""
        self._swap.set()

    def cancel(self) -> None:
        """Stop at the next frame; also releases a scan waiting for the model swap."""
        self._cancel.set()
        self._swap.set()

    def discard_partial(self) -> None:
        self.partial = None

    def save_partial(self) -> Path | None:
        """Write the cancelled run's PARTIAL spreadsheet; None if there is nothing to save."""
        path = pipeline.finalize_partial(self.partial) if self.partial else None
        self.partial = None  # only now: a save that failed can be tried again
        return path

    def check_gpu(self, cfg: Config) -> str:
        self._claim()
        try:
            return pipeline.check_gpu(cfg)
        finally:
            self._free()

    def remove_model(self, models_dir: str, name: str) -> None:
        self._claim()
        try:
            models.delete(models_dir, name)
        finally:
            self._free()
