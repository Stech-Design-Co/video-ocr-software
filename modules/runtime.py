"""runtime - the bundled llama.cpp llama-server, started and stopped by the app.

One server at a time: start(model) launches it on a free local port and waits for
/health; start() with another model swaps; stop() ends it. The child is tied to a
Windows job object, so it dies with the app even if the app is killed.
"""
from __future__ import annotations

import atexit
import json
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

BUILD = "b13360"
# Repo root when run from source; the exe's folder when packaged (PyInstaller onedir).
APP_ROOT = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
RUNTIME = APP_ROOT / "runtime" / "llama" / BUILD
# Read settings the bench calibrated on (see the build plan): one slot, ~4k context, all layers on GPU.
# --load-mode none: no memory-mapped copy of the weights left in system RAM (user rule: VRAM only).
# --fit off: never quietly shrink settings to fit; fail instead.
SERVER_ARGS = ["-ngl", "99", "-c", "4096", "-np", "1", "--jinja", "--load-mode", "none", "--fit", "off"]


def pick_backend(root: Path = RUNTIME) -> tuple[Path, list[str]]:
    """CUDA build when an NVIDIA driver is present, else Vulkan on the best device.
    Returns (llama-server.exe, extra args)."""
    cuda, vulkan = root / "cuda" / "llama-server.exe", root / "vulkan" / "llama-server.exe"
    if cuda.is_file() and shutil.which("nvidia-smi"):
        return cuda, ["--device", "CUDA0"]  # the NVIDIA card only, never a CPU or integrated GPU
    if not vulkan.is_file():
        raise RuntimeError(f"No llama-server found under {root}")
    out = subprocess.run([str(vulkan), "--list-devices"], capture_output=True, text=True, timeout=60,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    return vulkan, vulkan_device_args(out)


def vulkan_device_args(list_devices_output: str) -> list[str]:
    """Pick the discrete GPU: Vulkan also lists integrated GPUs (e.g. Intel Arc), which
    are far slower and would be chosen by default on some laptops."""
    devices = re.findall(r"^\s*(Vulkan\d+): (.+)$", list_devices_output, re.M)
    for want in ("NVIDIA", "AMD", "Radeon"):
        for dev, name in devices:
            if want in name:
                return ["--device", dev]
    return []


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _kill_with_parent(proc: subprocess.Popen) -> None:
    """Put the child in a job object that kills it when our last handle closes (app exit or crash)."""
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("Basic", Basic), ("Io", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    job = k32.CreateJobObjectW(None, None)
    info = Extended()
    info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    ok = (job and k32.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(info), ctypes.sizeof(info))
          and k32.AssignProcessToJobObject(wintypes.HANDLE(job), wintypes.HANDLE(int(proc._handle))))
    if not ok:
        raise OSError(ctypes.get_last_error(), "could not tie llama-server to the app's lifetime")
    proc._job = job  # keep the handle open for as long as the process lives


class LlamaServer:
    """The one local model server. base_url is ready for ChatEngine(structured="grammar")."""

    def __init__(self, log_dir: Path, cmd: list[str] | None = None, ready_timeout: float = 300.0) -> None:
        """cmd: the server command and its device args; default picks the bundled build."""
        self.log_dir = log_dir
        if cmd is None:
            exe, extra = pick_backend()
            cmd = [str(exe), *extra]
        self.cmd = cmd
        self.ready_timeout = ready_timeout
        self.proc: subprocess.Popen | None = None
        self.model: Path | None = None
        self.base_url = ""
        atexit.register(self.stop)

    def start(self, model: Path, mmproj: Path, alias: str) -> str:
        """Serve `model` under the id `alias`; swaps out whatever was running. Returns base_url."""
        if self.proc and self.proc.poll() is None and self.model == model:
            return self.base_url
        self.stop()
        for f in (model, mmproj):
            if not Path(f).is_file():
                raise FileNotFoundError(f"Model file not found: {f}")
        port = _free_port()
        self.log_dir.mkdir(parents=True, exist_ok=True)
        log_path = self.log_dir / "llama-server.log"
        with open(log_path, "w", encoding="utf-8") as log:
            self.proc = subprocess.Popen(
                [*self.cmd, "-m", str(model), "--mmproj", str(mmproj), "--alias", alias,
                 "--host", "127.0.0.1", "--port", str(port), *SERVER_ARGS],
                stdout=log, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        _kill_with_parent(self.proc)
        self.model, self.base_url = model, f"http://127.0.0.1:{port}/v1"
        deadline = time.monotonic() + self.ready_timeout
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                self.proc = None
                if re.search(r"out of memory|(failed|unable) to allocate", log_path.read_text("utf-8", "replace"), re.I):
                    raise RuntimeError(f"Not enough free video memory to load {Path(model).name}. Close other programs "
                                       f"that use the GPU, then scan again. Details: {log_path}")
                raise RuntimeError(f"llama-server exited while loading {Path(model).name}; see {log_path}")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as r:
                    if json.load(r).get("status") == "ok":
                        return self.base_url
            except OSError:
                pass
            time.sleep(0.5)
        self.stop()
        raise RuntimeError(f"llama-server did not become ready in {self.ready_timeout:.0f} s; see {log_path}")

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(10)
        self.proc, self.model, self.base_url = None, None, ""
