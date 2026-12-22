"""uistate - what the GUI remembers and reads back: user settings, finished runs, corrections.

No Gradio in here, so it runs under the standard-library tests. Corrections go in their own
column of the run's spreadsheet; the model's reading columns are never touched (readings are
evidence: a person corrects, the app never does).
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Font

from config import Config
from pipeline import _HEAD_FILL, _add_chart
from runtime import APP_ROOT


class RunError(Exception):
    """A run that can't be opened or saved; the text is a full sentence for the user."""


SETTINGS_FILE = APP_ROOT / "ui_settings.json"
DEFAULTS = {"input_dir": "", "outputs_dir": Config().outputs_dir, "models_dir": Config().models_dir,
            "theme": "dark", "live_open": True}


def load_settings(path: Path = SETTINGS_FILE) -> dict:
    """The saved settings over the defaults; a missing or broken file gives the defaults."""
    try:
        saved = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    if not isinstance(saved, dict):
        saved = {}
    return {**DEFAULTS, **{k: v for k, v in saved.items() if k in DEFAULTS}}


def save_settings(settings: dict, path: Path = SETTINGS_FILE) -> None:
    Path(path).write_text(json.dumps({k: settings[k] for k in DEFAULTS if k in settings}, indent=2),
                          encoding="utf-8")


def clean_folder(text: str) -> str:
    """A folder as typed or pasted: spaces and the quotes of Windows' "Copy as path" dropped,
    ~ and %VARIABLES% expanded. A full path stays as it is."""
    return os.path.expanduser(os.path.expandvars(text.strip().strip('"').strip("'").strip()))


def sheet_of(run: Path) -> Path | None:
    """The run's spreadsheet: the full one if there is one, else the PARTIAL one."""
    sheets = [p for p in Path(run).glob("*.xlsx") if not p.name.startswith("~$")]
    return min(sheets, key=lambda p: (p.stem.endswith("_PARTIAL"), p.name), default=None)


def list_runs(root: Path) -> list[Path]:
    """Run folders in the output folder (a spreadsheet plus all_frames/), newest first."""
    runs = [d for d in Path(root).glob("*") if d.is_dir() and (d / "all_frames").is_dir() and sheet_of(d)]
    return sorted(runs, key=lambda d: sheet_of(d).stat().st_mtime, reverse=True)


def _sheet(run: Path) -> Path:
    """The run's spreadsheet, or a RunError that says what is wrong."""
    if not Path(run).is_dir():
        raise RunError(f"The folder {Path(run).name} is not there any more. If it is on a removable or network drive, "
                       "connect it again.")
    if (sheet := sheet_of(run)) is None:
        raise RunError(f"The spreadsheet is missing from {Path(run).name}.")
    return sheet


def _is_result(sheet: Path) -> bool:
    """A spreadsheet of readings, by its first row."""
    try:
        wb = load_workbook(sheet, read_only=True)
    except Exception:  # not a spreadsheet at all
        return False
    try:
        head = next(wb.active.iter_rows(max_row=1, values_only=True), ())
        return {"time_s", "frame"} <= set(head)
    finally:
        wb.close()


def open_folder(folder: Path) -> list[Path]:
    """The runs in a folder the user picked: the folder itself if it is a run, else the runs inside it, newest
    first. Only reads."""
    sheet, frames = sheet_of(folder), (Path(folder) / "all_frames").is_dir()
    if sheet and (frames or _is_result(sheet)):
        return [Path(folder)]
    if frames:
        _sheet(folder)  # says it is missing
    if runs := list_runs(folder):
        return runs
    if not Path(folder).is_dir():
        _sheet(folder)
    raise RunError(f"There are no results in {Path(folder).name}. Pick the folder that holds the spreadsheet and all_frames.")


def _text(v) -> str:
    return "" if v is None else f"{v:.15g}" if isinstance(v, float) else str(v)


def _reading(raw: str, parsed) -> str:
    """The reading as the model wrote it ("24.0", not the float 24): the "reading" field of its JSON
    reply, else the parsed value, else the raw reply as is."""
    try:
        return str(json.loads(raw)["reading"])
    except (ValueError, TypeError, KeyError):
        return _text(parsed) or raw


def run_rows(run: Path) -> list[dict]:
    """One dict per reading: t, frame (path), read, conf (float or None), flags, corr."""
    wb = load_workbook(_sheet(run), read_only=True, data_only=True)
    try:
        rows = list(wb.active.iter_rows(values_only=True))
    finally:
        wb.close()
    head = list(rows[0]) if rows else []
    at = lambda name, row: row[head.index(name)] if name in head and head.index(name) < len(row) else None
    out = []
    for r in rows[1:]:
        t = at("time_s", r)
        if t is None:
            continue
        conf = at("read_confidence", r)
        out.append({
            "t": int(t) if t == int(t) else t,  # Excel hands whole numbers back as int or float
            "frame": Path(run) / "all_frames" / _text(at("frame", r)),
            "read": _reading(_text(at("raw_reading", r)), at("parsed_value", r)),
            "conf": conf if isinstance(conf, (int, float)) else None,
            "flags": [f for f in _text(at("flag_reason", r)).split(";") if f],
            "corr": _text(at("correction", r)),
        })
    return out


def _cell_value(text: str):
    """A typed correction as a number when it is one (so a sheet can chart or score it), else text."""
    try:
        v = float(text)
    except ValueError:
        return text
    return v if math.isfinite(v) else text  # Excel can't open a sheet with a nan or inf in it


def save_corrections(run: Path, corrections: dict[str, str]) -> Path:
    """Write `corrections` (frame file name -> typed value) into the run sheet's own `correction` column.

    A cleared box clears its cell. Every other column is left as it is. The new file is written beside the old
    one and then takes its place, so a save that is cut short leaves the old one whole.
    """
    path = _sheet(run)
    part = path.with_name(path.name + ".part")
    try:
        wb = load_workbook(path)
        _put_corrections(wb, corrections)
        wb.save(part)
        os.replace(part, path)
    except PermissionError as e:
        raise RunError(f"{path.name} can't be written. Close it if it is open in Excel. If it is not, the file or its "
                       "folder is read-only.") from e
    finally:
        try:
            part.unlink(missing_ok=True)
        except OSError:  # the drive has gone
            pass
    return path


def _put_corrections(wb, corrections: dict[str, str]) -> None:
    ws = wb.active
    head = [c.value for c in ws[1]]
    if "correction" in head:
        col = head.index("correction") + 1
    else:
        col = len(head) + 1
        ws.cell(1, col, "correction").font = Font(bold=True)
        ws.cell(1, col).fill = _HEAD_FILL
    fcol = head.index("frame") + 1
    for row in range(2, ws.max_row + 1):
        text = corrections.get(ws.cell(row, fcol).value, "").strip()
        cell = ws.cell(row, col)
        cell.value = _cell_value(text) if text else None
        if isinstance(cell.value, str):
            cell.data_type = "s"  # "=24.5" is what was typed, not a formula
    if ws.max_row > 1 and not ws._charts:  # openpyxl may not carry the chart over a reload
        _add_chart(ws)
