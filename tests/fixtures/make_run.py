"""python make_run.py ROOT NAME AGE_SECONDS [partial]: a finished run folder for the window tests, no scan needed.
Five readings; the second and fourth are flagged, and the last one's frame picture is missing."""
import os
import sys
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "modules"))
import pipeline  # noqa: E402
from engine import ReadResult  # noqa: E402
from validation import FrameValidation  # noqa: E402

root, name, age = Path(sys.argv[1]), sys.argv[2], float(sys.argv[3])
run = root / name
(run / "all_frames").mkdir(parents=True)
frames, results, checks = [], [], []
for i, (text, conf, flags) in enumerate([("24.0", 0.99, []), ("23.5", 0.5, ["low_confidence", "judge_disagree"]),
                                         ("9.5", 0.9, []), ("??", None, ["format_fail"]), ("24.5", 0.7, [])]):
    frames.append(pipeline.SampledFrame(i, run / "all_frames" / f"t{i:04d}.png"))
    results.append(ReadResult(f'{{"reading": "{text}"}}', None, conf, "fake"))
    checks.append(FrameValidation(parsed_value=None if text == "??" else text, flagged=bool(flags), flag_reasons=flags))
    if i < 4:
        picture = np.full((480, 640, 3), 40 + 40 * i, np.uint8)
        frames[-1].frame_path.write_bytes(cv2.imencode(".png", picture)[1])
sheet = run / (f"{name}_PARTIAL.xlsx" if "partial" in sys.argv else "clip.xlsx")
pipeline.write_excel("clip", frames, results, checks, sheet)
os.utime(sheet, (time.time() - age,) * 2)
