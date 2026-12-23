"""scan - run the app's engine over videos without the window, for accuracy checks.

  python tools/scan.py OUT VIDEO [VIDEO ...] [--engine EXE] [--models DIR] [--set NAME=VALUE ...]

Speaks to the engine exactly as the window does (modules/host.py). Default settings unless --set changes one.
--engine is a packaged VideoOCR.Engine.exe or another copy of host.py; without it, this checkout's code runs.
OUT must be new or empty: the engine reuses the readings cached in an output folder, and a check must read again.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def scan(videos: list[Path], out: Path, engine: Path | None = None, models: Path | None = None,
         settings: dict | None = None) -> list[Path]:
    """Scan the videos one after the other; returns their run folders. Raises if any video fails."""
    out = out.resolve()
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} is not empty: choose a new folder.")
    out.mkdir(parents=True, exist_ok=True)
    engine = engine or ROOT / "modules" / "host.py"
    cmd = [sys.executable, str(engine)] if engine.suffix == ".py" else [str(engine)]
    config = {**(settings or {}), "outputs_dir": str(out), "models_dir": str((models or ROOT / "models").resolve())}
    runs = []
    with open(out / "engine.log", "w", encoding="utf-8") as log, subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, encoding="utf-8") as p:
        def ask(i: int, cmd: str, **fields) -> None:
            p.stdin.write(json.dumps({"id": i, "cmd": cmd, **fields}) + "\n")
            p.stdin.flush()

        try:
            ask(1, "hello", protocol=1)
            ask(2, "scan.start", videos=[str(v.resolve()) for v in videos], config=config)
            for line in p.stdout:
                m = json.loads(line)
                event = m.get("event", "")
                if m.get("ok") is False or event in ("scan.video_failed", "scan.error", "scan.cancelled"):
                    raise RuntimeError(m.get("error") or m.get("message") or event)
                if event == "scan.warning":
                    print("warning:", m["message"], flush=True)
                if event == "scan.video_done":
                    runs.append(Path(m["sheet"]).parent)
                    print(runs[-1], flush=True)
                if event == "scan.done":
                    return runs
            raise RuntimeError(f"The engine stopped before the scan was done; see {log.name}")
        finally:
            p.stdin.close()  # the engine stops its model server and exits
            p.stdout.close()


def setting(text: str) -> tuple[str, object]:
    """NAME=VALUE with the value as a number or true/false where it is one: as text, "0" would switch a setting on."""
    name, value = text.split("=", 1)
    try:
        return name, json.loads(value)
    except ValueError:
        return name, value


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("out", type=Path)
    a.add_argument("videos", type=Path, nargs="+")
    a.add_argument("--engine", type=Path)
    a.add_argument("--models", type=Path)
    a.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="for example allow_negative=true")
    args = a.parse_args()
    scan(args.videos, args.out, args.engine, args.models, dict(setting(s) for s in args.set))
