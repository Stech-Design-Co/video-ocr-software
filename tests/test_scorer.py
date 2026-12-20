import sys
import tempfile
import unittest
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "modules"), str(ROOT / "tools")]
from scorer import load_sheet, score, validated_sheet  # noqa: E402
from config import Config  # noqa: E402
from engine import ReadResult  # noqa: E402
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
