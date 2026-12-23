import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "modules"), str(ROOT / "tools")]
from scorer import KINDS, load_sheet, load_truth, main, run_sheet, score, score_run, validated_sheet  # noqa: E402
from config import Config  # noqa: E402
from engine import ReadResult  # noqa: E402
from pipeline import SampledFrame, write_excel  # noqa: E402
from validation import normalize, validate  # noqa: E402


def _xlsx(path, rows):
    wb = openpyxl.Workbook()
    for r in rows:
        wb.active.append(r)
    wb.save(path)
    return path


class ScorerTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def test_validated_layout_with_title_and_summary_rows(self):
        p = _xlsx(self.dir / "v.xlsx", [
            [None, "Sample title"],
            [None, "Confidence", "Flag", "Time (s)", "Temperature (C)", "Actual", "Error"],
            [None, 0.9, "OK", 0, 24.6, 24.6, 0],
            [None, 0.2, "FLAG", 1, 46.0, 24.6, 0.8],
            [None, 0.9, "OK", 2, 24.7, 24.5, 0.1],
            [None, 0.9, "OK", 3, 24.7, None, None],          # not validated: skipped
            [None, "Actual Accuracy:", None, 0.5, "x", 0.5],   # summary row: skipped
        ])
        s = load_sheet(p)
        self.assertEqual(sorted(s), [0, 1, 2, 3])
        r = score(s, s)
        self.assertEqual((r["rows"], r["right"], r["wrong"]), (3, 1, 2))
        self.assertEqual((r["wrong_flagged"], r["wrong_unflagged"]), (1, 1))

    def test_v9_layout_and_side_table(self):
        p = _xlsx(self.dir / "run.xlsx", [
            ["time_s", "frame", "raw_reading", "judge_reading", "parsed_value", "flagged",
             "flag_reason", "confidence", None, "Time (s)", "V9 Read", "Actual"],
            [0, "t0000.png", "24.2", '{"reading": "24.3"}', 24.2, "no", None, 1, None, 0, 24.2, None],
            [1, "t0001.png", "?", None, None, "yes", "parse", None, None, 1, None, None],
        ])
        s = load_sheet(p)
        self.assertEqual(s[0]["read"], 24.2)
        self.assertTrue(s[1]["flagged"])
        self.assertIsNone(s[1]["read"])
        truth = {0: {"actual": 24.2}, 1: {"actual": 24.3}}
        r = score(s, truth)
        self.assertEqual((r["right"], r["no_read"], r["wrong_unflagged"]), (1, 1, 0))

    def test_newest_validated_sheet_wins(self):
        for n in (6, 7, 10):
            (self.dir / f"x.validated-v{n}.xlsx").touch()
        self.assertEqual(validated_sheet(self.dir).name, "x.validated-v10.xlsx")


class ScoreRunTest(unittest.TestCase):
    """A run with one planted mistake of each kind, written by the app's own Excel code."""

    # second: (what the reader answered, its confidence, the checked value)
    ROWS = [("24.0", 1.0, 24.0),   # 0 right
            ("24.1", 0.5, 24.1),   # 1 right but flagged (low confidence)
            ("24.2", 1.0, 24.3),   # 2 wrong, not flagged, last digit, but no neighbour has it
            ("24.7", 1.0, 24.4),   # 3 wrong, not flagged, the value one second later
            ("24.9", 0.5, 24.7),   # 4 wrong but flagged
            ("", 1.0, 24.8),       # 5 missed, flagged (format_fail)
            ("24.8", 1.0, None),   # 6 not checked: not counted
            ("24.0", 1.0, 24.0)]   # 7 right; second 8 is checked but the run has no row for it

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.run = self.dir / "clip_20260101-000000_m"
        cfg = Config()
        cfg.validation.judge = cfg.validation.temporal_check = False
        reads = [ReadResult(f'{{"reading": "{raw}"}}', None, conf, "m") for raw, conf, _ in self.ROWS]
        frames = [SampledFrame(t, Path(f"t{t:04d}.png")) for t in range(len(reads))]
        write_excel("clip", frames, reads, validate(reads, None, cfg), self.run / "clip.xlsx")
        self.truth = self.dir / "clip"
        self.truth.mkdir()
        _xlsx(self.truth / "clip.validated-v7.xlsx",
              [["Flag", "Time (s)", "Temp", "Actual"]]
              + [["OK", t, 99.9, actual] for t, (_, _, actual) in enumerate(self.ROWS)] + [["OK", 8, 99.9, 24.0]])

    def score(self):
        return score_run(load_sheet(run_sheet(self.run)), load_truth(self.truth))

    def test_each_planted_mistake_is_counted_once(self):
        s = self.score()
        self.assertEqual({k: s[k] for k in KINDS}, {
            "right": 2, "right_flagged": 1, "wrong_flagged": 1, "wrong_unflagged": 2, "missed": 2})
        self.assertEqual(s["rows"], sum(s[k] for k in KINDS))
        self.assertEqual((s["last_digit"], s["one_second_off"], s["missed_unflagged"]), (1, 1, 1))
        self.assertEqual([c[0] for c in s["cases"]], [1, 2, 3, 4, 5, 8])

    def test_a_worse_app_scores_worse(self):
        before = self.score()
        sheet = run_sheet(self.run)
        wb = openpyxl.load_workbook(sheet)
        wb.active.cell(2, 5).value = 42.0  # second 0, parsed_value
        wb.save(sheet)
        after = self.score()
        self.assertEqual((after["right"], after["wrong_unflagged"]), (before["right"] - 1, before["wrong_unflagged"] + 1))

    def test_truth_csv_accepts_any_value_shown_in_that_second(self):
        f = self.dir / "clip.csv"
        f.write_text("time_s,reading\n0,24.0\n1.4,24.1\n3,\n4,-5.0\n5,\n", encoding="utf-8")
        self.assertEqual(load_truth(f), {0: {24.0}, 1: {24.0, 24.1}, 2: {24.1}, 4: {-5.0}})
        run = {t: {"read": 24.0, "flagged": False} for t in range(5)}
        self.assertEqual(score_run(run, load_truth(f))["right"], 2)
        f.write_text("time_s,reading\n0,24.0\n2,\n", encoding="utf-8-sig")  # as Excel saves it
        self.assertEqual(load_truth(f), {0: {24.0}, 1: {24.0}})
        f.write_text("time_s,reading\n0,24.0\n10,25.0\n", encoding="utf-8")  # where does 25.0 end?
        self.assertRaises(SystemExit, load_truth, f)

    def test_the_sheet_is_not_left_open(self):
        sheet = next(self.run.glob("*.xlsx"))
        rows = load_sheet(sheet)
        sheet.unlink()  # Windows refuses while anything holds the file
        self.assertTrue(rows)

    def test_command_line(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main([str(self.run), str(self.truth), "--list"])
        self.assertIn("WRONG AND NOT FLAGGED       2", out.getvalue())
        self.assertIn("read 24.9, should be 24.7", out.getvalue())


class ConfidenceCutoffTest(unittest.TestCase):
    def flags(self, reader, conf, backend="local"):
        cfg = Config(local_reader=reader, backend=backend)
        cfg.validation.judge = cfg.validation.temporal_check = False
        return validate([ReadResult("24.5", None, conf, "m")], None, cfg)[0].flag_reasons

    def test_qwen35_below_cutoff_is_flagged(self):
        self.assertEqual(self.flags("qwen3.5-9b", 0.85), ["low_confidence"])
        self.assertEqual(self.flags("qwen3.5-9b", 0.95), [])
        self.assertEqual(self.flags("qwen3.5-9b", None), [])  # unmeasured: not flagged here

    def test_no_cutoff_for_other_models_or_endpoints(self):
        self.assertEqual(self.flags("glm-4.6v-flash", 0.5), [])
        self.assertEqual(self.flags("qwen3.5-9b", 0.5, backend="endpoint"), [])


class NormalizeTest(unittest.TestCase):
    """normalize(): value plus a note the caller flags; nothing silently changed."""

    def test_cases(self):
        cases = {"24.5": ("24.5", None), "245": ("24.5", "decimal_inserted"), "24,5": ("24.5", None),
                 "T=24.5C": ("24.5", None), "": (None, None), "2.45": (None, None),
                 "24.50": ("24.5", "trailing_zero"), "24.500": ("24.5", "trailing_zero"),
                 "24.51": (None, None), "24.": (None, None),
                 "- 24.5": (None, None), "-24.5": (None, None)}
        for raw, want in cases.items():
            self.assertEqual(normalize(raw), want, raw)

    def test_negatives_when_allowed(self):
        for raw in ("-24.5", "- 24.5", "-24.50"):
            self.assertEqual(normalize(raw, allow_negative=True)[0], "-24.5", raw)

    def test_integer_mask(self):
        self.assertEqual(normalize("24.0", "NN"), ("24", "trailing_zero"))


if __name__ == "__main__":
    unittest.main()
