"""The made-up videos and the check that compares scores; no model needed."""
import csv
import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "modules"), str(ROOT / "tools")]
import benchmark  # noqa: E402
import make_videos  # noqa: E402
from scan import setting  # noqa: E402
from scorer import KINDS, load_truth  # noqa: E402


class BenchmarkTest(unittest.TestCase):
    def test_worse_is_fewer_right_or_more_unflagged(self):
        base = dict(zip(("rows", *KINDS, "missed_unflagged"), (100, 80, 5, 5, 5, 5, 0)))
        self.assertEqual(benchmark.worse(base, base), [])
        self.assertEqual(benchmark.worse({**base, "right": 85, "right_flagged": 0}, base), [])  # fewer false flags
        self.assertEqual(len(benchmark.worse({**base, "right": 79, "missed": 6}, base)), 1)
        self.assertEqual(len(benchmark.worse({**base, "wrong_flagged": 4, "wrong_unflagged": 6}, base)), 1)
        self.assertEqual(len(benchmark.worse({**base, "missed_unflagged": 1}, base)), 1)
        self.assertIn("not the same clips", benchmark.worse({**base, "rows": 99}, base)[0])

    def test_settings_keep_their_type(self):
        self.assertEqual([setting(s) for s in ("a=false", "b=0", "c=0.95", "d=first_frame")],
                         [("a", False), ("b", 0), ("c", 0.95), ("d", "first_frame")])

    def test_readings_fit_the_format_and_repeat(self):
        for condition in make_videos.CONDITIONS:
            a, b = (make_videos.readings(random.Random(1), 60, condition) for _ in "ab")
            self.assertEqual(a, b)
            for _, r in a:
                self.assertRegex(r, r"^-\d\d\.\d$" if condition == "minus" else r"^\d\d\.\d$")

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_same_name_same_video_and_a_truth_for_every_second(self):
        dirs = [Path(tempfile.mkdtemp()) for _ in "ab"]
        clips = [make_videos.make("changing-lcd", "work", d, 1) for d in dirs]
        self.assertEqual(clips[0].read_bytes(), clips[1].read_bytes())
        self.assertEqual(sorted(load_truth(clips[0].with_suffix(".csv"))), [0])
        with open(clips[0].with_suffix(".csv"), encoding="utf-8") as f:
            rows = list(csv.reader(f))[1:]
        self.assertEqual(rows[-1], ["1", ""])
        for start, _ in rows:  # a change counts from the first frame that shows it
            self.assertAlmostEqual(float(start) * make_videos.FPS % 1 % 0.99, 0, delta=0.02)


if __name__ == "__main__":
    unittest.main()
