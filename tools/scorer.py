"""scorer - compare a run's readings with values known to be right.

Usage (from the repo root):
  python tools/scorer.py RUN TRUTH [--list]   score a finished run (its folder or .xlsx). TRUTH is a validated
                                                video folder, or a .csv (time_s,reading: one row per change).
                                                --list prints every row that isn't right and unflagged
  python tools/scorer.py                      only the old readings saved in the validated sheets, against their
                                                Actual column. Does not run or test the app

Every second with a known value lands in exactly one of: right and not flagged, right but flagged, wrong but
flagged, wrong and not flagged (nobody would catch those), missed (no value). Right is exact, in the same second.

Sheet headers vary between versions, so columns are found by name. Rows whose
Actual cell is empty are not validated and are skipped.
"""
from __future__ import annotations

import csv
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
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    rows = list(wb.worksheets[0].iter_rows(values_only=True))
    wb.close()  # read_only keeps the file open, and Windows then refuses to delete it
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


def run_sheet(run: Path) -> Path:
    """The spreadsheet of a run folder (or the .xlsx itself)."""
    sheets = [run] if run.is_file() else [p for p in run.glob("*.xlsx") if not p.name.startswith("~$")]
    if len(sheets) != 1:
        raise SystemExit(f"{run}: expected one spreadsheet, found {len(sheets)}")
    return sheets[0]


def load_truth(path: Path) -> dict[int, set[float]]:
    """{second: the values the display showed during it}: one from a validated sheet, one or more from a .csv,
    whose rows say from when each value was shown (the last row only ends the video: its reading is empty)."""
    if path.is_dir():
        return {t: {r["actual"]} for t, r in load_sheet(validated_sheet(path)).items() if r["actual"] is not None}
    with open(path, newline="", encoding="utf-8-sig") as f:  # -sig: Excel writes a mark in front
        changes = [(float(r["time_s"]), _num(r["reading"])) for r in csv.DictReader(f)]
    if changes and changes[-1][1] is not None:
        raise SystemExit(f"{path}: the last row must be the end of the video, with an empty reading.")
    shown: dict[int, set[float]] = {}
    for (start, value), (end, _) in zip(changes, changes[1:]):
        t = int(start)
        while value is not None and t < end:
            shown.setdefault(t, set()).add(value)
            t += 1
    return shown


KINDS = ("right", "right_flagged", "wrong_flagged", "wrong_unflagged", "missed")


def score_run(run: dict[int, dict], truth: dict[int, set[float]]) -> dict:
    """Counts over every second of `truth`, also those the run has no row for. The KINDS add up to rows; the
    others are subsets: last_digit and one_second_off of the wrong ones, missed_unflagged of the missed ones."""
    s = {k: 0 for k in ("rows", *KINDS, "last_digit", "one_second_off", "missed_unflagged")}
    s["cases"] = []  # (second, kind, reading or None, right values), all but the plain right ones
    for t, values in sorted(truth.items()):
        r = run.get(t, {"read": None, "flagged": False})
        read, flagged = r["read"], r["flagged"]
        off = min(abs(read - v) for v in values) if read is not None else None
        if read is None:
            kind = "missed"
            s["missed_unflagged"] += not flagged
        elif off < 1e-6:
            kind = "right_flagged" if flagged else "right"
        else:
            kind = "wrong_flagged" if flagged else "wrong_unflagged"
            s["last_digit"] += off < 0.1 + 1e-6
            s["one_second_off"] += any(abs(read - v) < 1e-6 for n in (t - 1, t + 1) for v in truth.get(n, ()))
        s["rows"] += 1
        s[kind] += 1
        if kind != "right":
            s["cases"].append((t, kind, read, sorted(values)))
    return s


def print_run(name: str, s: dict, cases: bool = False) -> None:
    print(f"{name}: {s['rows']} seconds with a known value")
    for key, text in (("right", "right, not flagged"), ("right_flagged", "right, but flagged"),
                      ("wrong_flagged", "wrong, but flagged"), ("wrong_unflagged", "WRONG AND NOT FLAGGED"),
                      ("missed", "missed (no value)")):
        print(f"  {text:24}{s[key]:5}  {100 * s[key] / max(s['rows'], 1):5.1f}%")
    print(f"  of the wrong ones, {s['last_digit']} are within 0.1 and {s['one_second_off']} are the value of the second "
          f"before or after; {s['missed_unflagged']} of the missed ones are not flagged")
    for t, kind, read, values in s["cases"] if cases else ():
        print(f"    {t:5} s  {kind:16} read {read}, should be {' or '.join(map(str, values))}")


def _print(rows: list[tuple[str, dict]]) -> None:
    print(f"{'video':32} {'rows':>5} {'acc%':>6} {'wrong':>5} {'unflag':>6} {'recall%':>7} {'okflag':>6}")
    for name, s in rows:
        print(f"{name[:32]:32} {s['rows']:5} {100*s['accuracy']:6.1f} {s['wrong']:5} "
              f"{s['wrong_unflagged']:6} {100*s['flag_recall']:7.1f} {s['right_flagged']:6}")


def main(argv: list[str]) -> None:
    paths = [Path(a) for a in argv if a != "--list"]
    if len(paths) == 2:
        sheet = run_sheet(paths[0])
        print_run(sheet.stem, score_run(load_sheet(sheet), load_truth(paths[1])), "--list" in argv)
        return
    if argv:
        raise SystemExit(__doc__)
    print("Old readings saved in the hand-checked sheets. This does NOT test the app: scan a video "
          "(tools/scan.py), then score that run.")
    rows = []
    for d in sorted(p for p in VALIDATED.iterdir() if p.is_dir() and not p.name.startswith("_")):
        sheet = load_sheet(validated_sheet(d))
        rows.append((d.name, score(sheet, sheet)))  # sheet's own reading vs its Actual
    _print(rows)


if __name__ == "__main__":
    main(sys.argv[1:])
