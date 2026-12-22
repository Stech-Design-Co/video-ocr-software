"""compare_runs - do two run folders hold the same result?

    python tools/compare_runs.py RUN_A RUN_B [--noise 0.0]

Compares contents, not bytes (a spreadsheet stores its save time): every cell, the saved frames, the
flagged copies, settings.txt and the sheet's formatting. read_confidence may differ by up to --noise,
measured by comparing two runs of the same version. Prints each difference; exits 1 if there is any.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

from openpyxl import load_workbook

# Differs between any two runs, or says where files are rather than what was read.
IGNORED = re.compile(r"^(timestamp|nvidia_gpu|sampling|reading|judging|validation|total): ")


def _sheet(run: Path):
    sheets = sorted(p for p in run.glob("*.xlsx") if not p.name.startswith("~$"))
    if len(sheets) != 1:
        raise SystemExit(f"{run}: expected one spreadsheet, found {len(sheets)}")
    return load_workbook(sheets[0]).active


def _files(folder: Path) -> dict[str, str]:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.glob("*"))}


def _settings(run: Path) -> list[str]:
    lines = (run / "settings.txt").read_text(encoding="utf-8").splitlines()
    return [line for line in lines if not IGNORED.match(line)]


def compare(a: Path, b: Path, noise: float = 0.0) -> list[str]:
    """Every difference between two run folders, as readable lines."""
    diffs = []
    wa, wb = _sheet(a), _sheet(b)
    ra, rb = (list(w.iter_rows(values_only=True)) for w in (wa, wb))
    if ra[0] != rb[0]:
        return [f"columns: {ra[0]} vs {rb[0]}"]
    if len(ra) != len(rb):
        diffs.append(f"rows: {len(ra) - 1} vs {len(rb) - 1}")
    for n, (x, y) in enumerate(zip(ra[1:], rb[1:]), start=2):
        for name, u, v in zip(ra[0], x, y):
            close = (name == "read_confidence" and isinstance(u, (int, float)) and isinstance(v, (int, float))
                     and abs(u - v) <= noise)
            if u != v and not close:
                diffs.append(f"row {n} {name}: {u!r} vs {v!r}")
        if wa.cell(n, 1).fill.fgColor.rgb != wb.cell(n, 1).fill.fgColor.rgb:
            diffs.append(f"row {n}: fill differs")
    for what, get in (("charts", lambda w: len(w._charts)), ("colour scales", lambda w: len(w.conditional_formatting)),
                      ("frozen panes", lambda w: w.freeze_panes)):
        if get(wa) != get(wb):
            diffs.append(f"{what}: {get(wa)} vs {get(wb)}")
    fa, fb = _files(a / "all_frames"), _files(b / "all_frames")
    diffs += [f"all_frames/{k} differs" for k in sorted(fa.keys() | fb.keys()) if fa.get(k) != fb.get(k)]
    ga, gb = set(_files(a / "flagged_frames")), set(_files(b / "flagged_frames"))
    diffs += [f"flagged_frames/{k} is in one run only" for k in sorted(ga ^ gb)]
    sa, sb = _settings(a), _settings(b)
    diffs += [f"settings.txt: {line!r} is in one run only" for line in dict.fromkeys(sa + sb)
              if (line in sa) != (line in sb)]
    return diffs


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("a", type=Path)
    p.add_argument("b", type=Path)
    p.add_argument("--noise", type=float, default=0.0)
    args = p.parse_args()
    diffs = compare(args.a, args.b, args.noise)
    print("\n".join(diffs) or "Same.")
    return 1 if diffs else 0


if __name__ == "__main__":
    sys.exit(main())
