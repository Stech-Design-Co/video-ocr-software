"""GUI state: settings file, listing runs, corrections written without touching the readings."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "modules"))
from openpyxl import load_workbook  # noqa: E402

import pipeline  # noqa: E402
import uistate  # noqa: E402
from engine import ReadResult  # noqa: E402
from validation import FrameValidation  # noqa: E402


def make_run(root: Path, name: str, flagged=(1,), partial=False) -> Path:
    """A run folder as the pipeline leaves it: all_frames/ plus the spreadsheet."""
    run = root / name
    (run / "all_frames").mkdir(parents=True)
    frames = [pipeline.SampledFrame(i, run / "all_frames" / f"t{i:04d}.png") for i in range(3)]
    results = [ReadResult(f'{{"reading": "2{i}.5"}}', None, 0.99, "fake") for i in range(3)]  # raw, as models reply
    vals = [FrameValidation(parsed_value=str(20.5 + i), flagged=i in flagged,
                            flag_reasons=["low_confidence", "judge_disagree"] if i in flagged else [])
            for i in range(3)]
    pipeline.write_excel("clip", frames, results, vals, run / ("clip_PARTIAL.xlsx" if partial else "clip.xlsx"))
    return run


class SettingsTest(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp()) / "ui_settings.json"

    def test_missing_or_broken_file_gives_defaults(self):
        self.assertEqual(uistate.load_settings(self.path), uistate.DEFAULTS)
        self.path.write_text("{not json", encoding="utf-8")
        self.assertEqual(uistate.load_settings(self.path), uistate.DEFAULTS)
        self.path.write_text("[1]", encoding="utf-8")
        self.assertEqual(uistate.load_settings(self.path), uistate.DEFAULTS)

    def test_save_then_load_and_unknown_keys_dropped(self):
        s = {**uistate.DEFAULTS, "theme": "light", "live_open": False, "input_dir": "D:/videos", "junk": 1}
        uistate.save_settings(s, self.path)
        got = uistate.load_settings(self.path)
        self.assertEqual((got["theme"], got["live_open"], got["input_dir"]), ("light", False, "D:/videos"))
        self.assertNotIn("junk", got)


class RunsTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())

    def test_lists_only_runs_newest_first(self):
        old = make_run(self.root, "a_old")
        new = make_run(self.root, "b_new")
        os.utime(uistate.sheet_of(old), (1_000_000, 1_000_000))
        (self.root / "_logs").mkdir()                 # not a run
        (self.root / "loose").mkdir()
        (self.root / "loose" / "x.xlsx").write_bytes(b"")  # a sheet but no all_frames/
        self.assertEqual(uistate.list_runs(self.root), [new, old])

    def test_missing_output_folder_is_empty(self):
        self.assertEqual(uistate.list_runs(self.root / "nope"), [])

    def test_full_sheet_preferred_over_partial(self):
        run = make_run(self.root, "r")
        pipeline.write_excel("clip", [], [], [], run / "r_PARTIAL.xlsx")
        self.assertEqual(uistate.sheet_of(run).name, "clip.xlsx")

    def test_rows(self):
        rows = uistate.run_rows(make_run(self.root, "r"))
        self.assertEqual([r["t"] for r in rows], [0, 1, 2])
        self.assertEqual(rows[1]["flags"], ["low_confidence", "judge_disagree"])
        self.assertEqual(rows[0]["flags"], [])
        self.assertEqual((rows[0]["read"], rows[0]["conf"], rows[0]["corr"]), ("20.5", 0.99, ""))
        self.assertEqual(rows[2]["frame"].name, "t0002.png")

    def test_reading_kept_as_written(self):
        self.assertEqual(uistate._reading('{"reading": "24.0"}', 24.0), "24.0")  # not "24"
        self.assertEqual(uistate._reading("garbled", None), "garbled")
        self.assertEqual(uistate._reading('{"other": 1}', 24.5), "24.5")


class CorrectionsTest(unittest.TestCase):
    def setUp(self):
        self.run = make_run(Path(tempfile.mkdtemp()), "r")
        self.sheet = uistate.sheet_of(self.run)

    def readings(self):
        ws = load_workbook(self.sheet).active
        head = [c.value for c in ws[1]]
        cols = [head.index(h) for h in ("raw_reading", "judge_reading", "parsed_value", "flagged")]
        return [[row[i] for i in cols] for row in ws.iter_rows(min_row=2, values_only=True)]

    def test_corrections_get_their_own_column_and_readings_stay(self):
        before = self.readings()
        uistate.save_corrections(self.run, {"t0001.png": "21.5", "t0002.png": "n/a"})
        self.assertEqual(self.readings(), before)
        ws = load_workbook(self.sheet).active
        self.assertEqual(ws.cell(1, ws.max_column).value, "correction")
        self.assertEqual([ws.cell(r, ws.max_column).value for r in (2, 3, 4)], [None, 21.5, "n/a"])
        self.assertEqual(len(ws._charts), 1)
        self.assertTrue(ws.conditional_formatting)
        self.assertEqual([r["corr"] for r in uistate.run_rows(self.run)], ["", "21.5", "n/a"])

    def test_odd_and_long_corrections_come_back_as_typed(self):
        typed = {"t0000.png": "=24.5", "t0001.png": "1234567.25", "t0002.png": "inf"}
        uistate.save_corrections(self.run, typed)
        self.assertEqual([r["corr"] for r in uistate.run_rows(self.run)], list(typed.values()))
        self.assertEqual([c.data_type for c in list(load_workbook(self.sheet).active.columns)[-1][1:]], ["s", "n", "s"])

    def test_saving_again_reuses_the_column_and_blank_clears(self):
        uistate.save_corrections(self.run, {"t0001.png": "21.5"})
        uistate.save_corrections(self.run, {"t0001.png": "  ", "t0000.png": "20.0"})
        ws = load_workbook(self.sheet).active
        self.assertEqual(ws.max_column, 15)
        self.assertEqual([ws.cell(r, 15).value for r in (2, 3, 4)], [20.0, None, None])
        self.assertEqual(len(ws._charts), 1)


    def test_a_failed_save_leaves_the_sheet_whole_and_says_why(self):
        uistate.save_corrections(self.run, {"t0001.png": "21.5"})
        before = self.sheet.read_bytes()
        with mock.patch("os.replace", side_effect=PermissionError(13, "in use")):  # as when Excel has it open
            with self.assertRaisesRegex(uistate.RunError, "Close it if it is open in Excel"):
                uistate.save_corrections(self.run, {})
        with mock.patch.object(uistate.load_workbook(self.sheet).__class__, "save", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                uistate.save_corrections(self.run, {})
        self.sheet.chmod(0o444)
        with self.assertRaises(uistate.RunError):
            uistate.save_corrections(self.run, {})
        self.sheet.chmod(0o666)
        self.assertEqual(self.sheet.read_bytes(), before)
        self.assertEqual(sorted(p.name for p in self.run.iterdir()), ["all_frames", "clip.xlsx"])

    def test_a_run_that_is_gone_says_so(self):
        self.sheet.unlink()
        with self.assertRaisesRegex(uistate.RunError, "spreadsheet is missing"):
            uistate.save_corrections(self.run, {"t0001.png": "1"})
        with self.assertRaisesRegex(uistate.RunError, "connect it again"):
            uistate.run_rows(self.run.parent / "unplugged")


class OpenFolderTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())

    def test_a_run_itself(self):
        for name in ("plain", "odd é° [1] #%", "p"):
            run = make_run(self.root, name, partial=name == "p")
            self.assertEqual(uistate.open_folder(run), [run])

    def test_a_folder_of_runs_newest_first(self):
        old, new = make_run(self.root, "a"), make_run(self.root, "b", partial=True)
        os.utime(uistate.sheet_of(old), (1_000_000, 1_000_000))
        (self.root / "notes.xlsx").write_bytes(b"not a result")  # a stray sheet doesn't make the folder a run
        self.assertEqual(uistate.open_folder(self.root), [new, old])

    def test_a_run_without_its_frames_still_opens(self):
        run = make_run(self.root, "r")
        (run / "all_frames").rmdir()
        self.assertEqual(uistate.open_folder(run), [run])
        self.assertEqual(len(uistate.run_rows(run)), 3)

    def test_what_is_wrong_is_said(self):
        run = make_run(self.root, "r")
        uistate.sheet_of(run).unlink()
        for folder, says in ((run, "spreadsheet is missing"), (self.root, "no results in"),
                             (run / "all_frames", "no results in"), (self.root / "gone", "not there any more")):
            with self.assertRaisesRegex(uistate.RunError, says):
                uistate.open_folder(folder)


class HalfSecondTest(unittest.TestCase):
    def test_two_readings_a_second_keep_their_times_and_corrections(self):
        run = Path(tempfile.mkdtemp()) / "r"
        (run / "all_frames").mkdir(parents=True)
        frames = [pipeline.SampledFrame(t, run / "all_frames" / f"t{i:04d}.png") for i, t in enumerate((0, 0.5, 1))]
        pipeline.write_excel("clip", frames, [ReadResult("20.5", None, 0.9, "f")] * 3,
                             [FrameValidation(parsed_value="20.5")] * 3, run / "clip.xlsx")
        uistate.save_corrections(run, {"t0001.png": "21.5"})  # 0.5 s must not land on 0 s as well
        self.assertEqual([(r["t"], r["corr"]) for r in uistate.run_rows(run)], [(0, ""), (0.5, "21.5"), (1, "")])


class TestCleanFolder(unittest.TestCase):
    def test_pasted_paths(self):
        self.assertEqual(uistate.clean_folder(' "D:\\Lab\\Videos" '), "D:\\Lab\\Videos")  # Copy as path
        self.assertEqual(uistate.clean_folder("models"), "models")
        os.environ["VIDEOOCR_T"] = "C:\\X"
        self.assertEqual(uistate.clean_folder("%VIDEOOCR_T%\\out"), "C:\\X\\out")
        self.assertFalse(uistate.clean_folder("~").startswith("~"))


if __name__ == "__main__":
    unittest.main()
