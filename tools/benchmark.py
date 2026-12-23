"""benchmark - did a change make the app read worse? Scans made-up videos whose true readings are known.

  python tools/benchmark.py                      the quick check: draws QUICK, scans them with this checkout's code,
                                                 and fails (exit 1) if the score is worse than benchmark_baseline.json
  python tools/benchmark.py --save-baseline      the same, and saves the score as the new baseline
  python tools/benchmark.py --clips DIR OUT      scans every clip in DIR (from make_videos.py) into OUT, a new folder,
                                                 and prints the score per clip; nothing is compared
  python tools/benchmark.py --clips DIR OUT --score-only    prints the score of an earlier OUT again

--engine and --models as in scan.py. Needs the models, the GPU to itself, and ffmpeg.
Worse means fewer right readings, or more wrong ones that nothing flagged. The same code reads the same clip the
same way every time, so there is no margin. Baselines hold for one computer: save a new one on another.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from make_videos import make
from scan import scan
from scorer import KINDS, load_sheet, load_truth, run_sheet, score_run

BASELINE = Path(__file__).with_name("benchmark_baseline.json")
QUICK = ("plain-lcd", "plain-screen", "blur-lcd", "lowcontrast-lcd", "point-lcd", "othernumbers-screen")
SECONDS = 32


def scan_clips(clips: list[Path], out: Path, engine: Path | None, models: Path | None) -> None:
    """Default settings, except that negative numbers are allowed for the clips that show them."""
    minus = [c for c in clips if c.stem.startswith("minus")]
    plain = [c for c in clips if c not in minus]
    if plain:
        scan(plain, out / "default", engine, models)
    if minus:
        scan(minus, out / "negative", engine, models, {"allow_negative": 1})


def score_clips(clips: list[Path], out: Path) -> dict[str, dict]:
    """{clip and half: score}: the first half of each clip is the mild one."""
    scores = {}
    for clip in clips:
        found = [p for p in out.glob("*/*/") if p.name.startswith(f"{clip.stem}_")]
        if len(found) != 1:
            raise SystemExit(f"{clip.stem}: expected one run in {out}, found {len(found)}")
        run, truth = load_sheet(run_sheet(found[0])), load_truth(clip.with_suffix(".csv"))
        half = (max(truth) + 1) // 2
        for name, part in (("mild", {t: v for t, v in truth.items() if t < half}),
                           ("strong", {t: v for t, v in truth.items() if t >= half})):
            scores[f"{clip.stem} {name}"] = score_run(run, part)
    return scores


def total(scores: dict[str, dict]) -> dict:
    return {k: sum(s[k] for s in scores.values()) for k in ("rows", *KINDS, "missed_unflagged")}


def worse(now: dict, before: dict) -> list[str]:
    """Why `now` is worse than `before` (both from total()); empty if it is not."""
    if now["rows"] != before["rows"]:
        return [f"{now['rows']} readings instead of {before['rows']}: not the same clips, save a new baseline"]
    right, was = (s["right"] + s["right_flagged"] for s in (now, before))
    why = [f"right readings: {right}, were {was}"] if right < was else []
    if now["wrong_unflagged"] > before["wrong_unflagged"]:
        why.append(f"wrong and not flagged: {now['wrong_unflagged']}, were {before['wrong_unflagged']}")
    if now["missed_unflagged"] > before["missed_unflagged"]:
        why.append(f"missed and not flagged: {now['missed_unflagged']}, were {before['missed_unflagged']}")
    return why


def show(scores: dict[str, dict]) -> None:
    print(f"{'clip':28}{'n':>5}{'right':>7}{'flagged':>9}{'wrong':>7}{'UNFLAGGED':>11}{'missed':>8}   (right includes flagged)")
    for name, s in [*scores.items(), ("total", total(scores))]:
        print(f"{name:28}{s['rows']:5}{s['right'] + s['right_flagged']:7}{s['right_flagged']:9}"
              f"{s['wrong_flagged'] + s['wrong_unflagged']:7}{s['wrong_unflagged']:11}{s['missed']:8}")


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("--clips", type=Path, nargs=2, metavar=("DIR", "OUT"))
    a.add_argument("--score-only", action="store_true")
    a.add_argument("--save-baseline", action="store_true")
    a.add_argument("--engine", type=Path)
    a.add_argument("--models", type=Path)
    args = a.parse_args()
    if args.clips:
        folder, out = args.clips
        clips = sorted(folder.glob("*.mp4"))
        if not args.score_only:
            scan_clips(clips, out, args.engine, args.models)
        show(score_clips(clips, out))
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        clips = [make(name, "work", Path(tmp), SECONDS) for name in QUICK]
        scan_clips(clips, Path(tmp) / "runs", args.engine, args.models)
        scores = score_clips(clips, Path(tmp) / "runs")
    show(scores)
    now = total(scores)
    if args.save_baseline:
        BASELINE.write_text(json.dumps(now, indent=1) + "\n", encoding="utf-8")
        print(f"Saved as the baseline: {BASELINE.name}")
        return 0
    why = worse(now, json.loads(BASELINE.read_text(encoding="utf-8")))
    print("WORSE than the baseline. " + "; ".join(why) if why else "Not worse than the baseline.")
    return bool(why)


if __name__ == "__main__":
    sys.exit(main())
