# Risks

Known risks; mark closed ones so they aren't re-raised.

- **Timing errors aren't flagged.** On a display that changes every second a reading can be a fraction of a second off from
  one picked by hand (state.md, queue.md).
- **Tested on one computer.** Other NVIDIA cards, the Vulkan build and Windows 10 are untested.
- **Low confidence only works for qwen3.5-9b.** With another reader, only the second opinion catches misreads.
- **The app isn't code-signed,** so Windows may warn on first start.
- **`tools/scorer.py` without arguments doesn't test the current code.** It scores the readings saved in the hand-checked
  sheets, from older versions. To measure a change, run `tools/benchmark.py`, or scan a hand-checked video and score that run
  (runbooks/accuracy-check.md).
