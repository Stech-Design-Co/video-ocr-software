"""scorer - compare a run's readings with a hand-checked (validated) sheet.

Usage (from the repo root):
  python tools/scorer.py                      baseline: every validated sheet's own
                                                machine reading vs its Actual column
  python tools/scorer.py RUN.xlsx VIDEO_DIR   score a run sheet against VIDEO_DIR's
                                                validated sheet

Sheet headers vary between versions, so columns are found by name. Rows whose
Actual cell is empty are not validated and are skipped.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import openpyxl

VALIDATED = Path(__file__).resolve().parent.parent / "lab-data-archive" / "validated"


def _col(header: list, *names: str, exclude: str = "") -> int | None:
    """Index of the first header cell containing any of `names` (case-insensitive)."""
    for i, cell in enumerate(header):
        h = str(cell or "").strip().lower()
        if h and any(n in h for n in names) and not (exclude and exclude in h):
            return i
    return None


def _num(v) -> float | None:
    try:
        return None if v is None or str(v).strip() == "" else float(v)
    except ValueError:
        return None


def load_sheet(path: Path) -> dict[int, dict]:
    """{time_s: {read, actual, flagged, conf}} from a V6/V7/V9 or validated sheet."""
    ws = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    hi = next(i for i, r in enumerate(rows) if _col(r, "time") is not None)
    h = rows[hi]
    c_time = _col(h, "time")
    # parsed_value first: app sheets also have judge_reading, which would match "read" earlier
    c_read = _col(h, "parsed_value")
    c_read = _col(h, "temp", "read", exclude="raw") if c_read is None else c_read
    c_act, c_flag, c_conf = _col(h, "actual"), _col(h, "flag", exclude="reason"), _col(h, "conf")
    out = {}
    for r in rows[hi + 1:]:
        t = _num(r[c_time]) if c_time < len(r) else None
        if t is None or int(t) in out:  # V9 sheets repeat Time (s) in a side table
            continue
        get = lambda c: r[c] if c is not None and c < len(r) else None
        flag = str(get(c_flag) or "").strip().lower()
        out[int(t)] = {"read": _num(get(c_read)), "actual": _num(get(c_act)),
                       "flagged": flag in ("flag", "yes", "true", "1"), "conf": _num(get(c_conf))}
    return out


def validated_sheet(video_dir: Path) -> Path:
    """The newest `<video>.validated-vN.xlsx` in a validated video folder."""
    sheets = list(video_dir.glob("*.validated-v*.xlsx"))
    return max(sheets, key=lambda p: int(re.search(r"validated-v(\d+)", p.name).group(1)))


def score(run: dict[int, dict], truth: dict[int, dict]) -> dict:
    """Counts over seconds present in both with a validated Actual value."""
    s = dict(rows=0, right=0, wrong=0, no_read=0, wrong_flagged=0, right_flagged=0)
    for t, tr in truth.items():
        if tr["actual"] is None or t not in run:
            continue
        r = run[t]
        s["rows"] += 1
        ok = r["read"] is not None and abs(r["read"] - tr["actual"]) < 1e-6
        if r["read"] is None:
            s["no_read"] += 1
        s["right" if ok else "wrong"] += 1
        if r["flagged"]:
            s["right_flagged" if ok else "wrong_flagged"] += 1
    s["accuracy"] = s["right"] / s["rows"] if s["rows"] else 0.0
    s["wrong_unflagged"] = s["wrong"] - s["wrong_flagged"]
    s["flag_recall"] = s["wrong_flagged"] / s["wrong"] if s["wrong"] else 1.0
    return s


def _print(rows: list[tuple[str, dict]]) -> None:
    print(f"{'video':32} {'rows':>5} {'acc%':>6} {'wrong':>5} {'unflag':>6} {'recall%':>7} {'okflag':>6}")
    for name, s in rows:
        print(f"{name[:32]:32} {s['rows']:5} {100*s['accuracy']:6.1f} {s['wrong']:5} "
              f"{s['wrong_unflagged']:6} {100*s['flag_recall']:7.1f} {s['right_flagged']:6}")


def main(argv: list[str]) -> None:
    if len(argv) == 2:
        truth = load_sheet(validated_sheet(Path(argv[1])))
        _print([(Path(argv[0]).stem, score(load_sheet(Path(argv[0])), truth))])
        return
    rows = []
    for d in sorted(p for p in VALIDATED.iterdir() if p.is_dir() and not p.name.startswith("_")):
        sheet = load_sheet(validated_sheet(d))
        rows.append((d.name, score(sheet, sheet)))  # sheet's own reading vs its Actual
    _print(rows)


if __name__ == "__main__":
    main(sys.argv[1:])
