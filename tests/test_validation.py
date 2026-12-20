"""The rule checks after reading: jumps and the second opinion flag; nothing is ever changed."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "modules"))
from config import Config  # noqa: E402
from engine import ReadResult  # noqa: E402
from validation import validate  # noqa: E402


def _reads(*texts):
    return [ReadResult(t, None, None, "fake") for t in texts]


def _cfg(temporal=False, judge=False):
    cfg = Config()
    cfg.validation.temporal_check, cfg.validation.judge = temporal, judge
    return cfg


class TestJumpCheck(unittest.TestCase):
    def test_spike_flagged_and_kept(self):
        series = ["24.5", "24.6", "24.6", "24.7", "99.9", "24.8", "24.8", "24.9", "25.0"]
        out = validate(_reads(*series), None, _cfg(temporal=True))
        self.assertEqual([i for i, v in enumerate(out) if v.flagged], [4])
        self.assertEqual(out[4].flag_reasons, ["temporal_outlier"])
        self.assertEqual(out[4].parsed_value, "99.9")  # flagged, never corrected

    def test_steady_ramp_not_flagged(self):
        series = [f"{20 + i // 3 / 10:.1f}" for i in range(60)]  # 0.1 steps, three reads each
        out = validate(_reads(*series), None, _cfg(temporal=True))
        self.assertFalse(any(v.flagged for v in out))

    def test_unreadable_frame_skipped(self):
        out = validate(_reads("24.5", "garbled", "24.6", "24.6"), None, _cfg(temporal=True))
        self.assertEqual(out[1].temporal_check, "skip")


class TestSecondOpinion(unittest.TestCase):
    def test_agree_disagree_and_unreadable(self):
        out = validate(_reads("24.5", "24.5", "24.5"), _reads("24.5", "24.6", "garbled"), _cfg(judge=True))
        self.assertEqual([v.judge for v in out], ["agree", "disagree", "disagree"])
        self.assertEqual([v.flagged for v in out], [False, True, True])
        self.assertEqual(out[1].parsed_value, "24.5")  # the reader's value stays

    def test_judge_off_flags_nothing(self):
        out = validate(_reads("24.5"), _reads("24.6"), _cfg(judge=False))
        self.assertFalse(out[0].flagged)


if __name__ == "__main__":
    unittest.main()
