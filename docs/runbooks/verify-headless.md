# Runbook — verify a change without burning an hour

A full run costs over an hour of model inference. Almost nothing needs that to be verified. This is
the pattern the V9 build used to check every module before the expensive run.

## The three substitutions

1. **A tiny synthetic video** instead of real footage:

   ```python
   import cv2, numpy as np
   w = cv2.VideoWriter("tiny.avi", cv2.VideoWriter_fourcc(*"MJPG"), 30.0, (320, 240))
   for i in range(150):           # 5 seconds at 30fps -> 5 sampled frames
       frame = np.full((240, 320, 3), 32, np.uint8)
       cv2.putText(frame, "24.5", (60, 140), cv2.FONT_HERSHEY_SIMPLEX, 2, (255, 255, 255), 3)
       w.write(frame)
   w.release()
   ```

2. **A fake engine** instead of LM Studio. `Engine` is a `Protocol`, so anything with an
   `engine_name` and a `read()` satisfies it:

   ```python
   class FakeEngine:
       engine_name = "fake"
       def __init__(self, texts): self.texts, self.i = texts, 0
       def read(self, image):
           t = self.texts[self.i % len(self.texts)]; self.i += 1
           return ReadResult(raw_text=t, value=None, confidence=None, engine_name=self.engine_name)
   ```

   Pass canned readings to drive whichever path you want to exercise: a malformed string for the
   format check, a spike for the temporal check, a disagreeing judge engine for the judge path.
   `process_video(..., engine=..., judge_engine=...)` takes both, so no model is ever contacted.

3. **A temp output directory** — set `cfg.outputs_dir` to an absolute path under the scratchpad so
   the real `Outputs/` stays clean. An absolute path bypasses the project-root resolution.

## What to check afterward

- The Excel exists and its header row matches the twelve columns in
  [../context/core-reference.md](../context/core-reference.md).
- `all_frames/` holds exactly the frames the fake engine was handed, already filtered.
- Flagged rows carry a `flag_reason`, and flagged frames were **copied** into `flagged_frames/` with
  the originals still in `all_frames/`.
- `raw_reading` is byte-identical to what the fake engine returned. Any difference is a HARD RULE 2
  violation.
- `settings.txt` has all its blocks, timing included.

## When you do need a real model

Read a handful of frames, not a video. Point `LMStudioEngine` at frames already sitting in a past
run's `all_frames/` (see [../context/assets.md](../context/assets.md)) and compare against that
run's Excel. That exercises the real API path in seconds instead of hours.

## Only then

Run the full video, and only when the change plausibly affects reading accuracy. Compare against
ground truth using [accuracy-check.md](accuracy-check.md).
