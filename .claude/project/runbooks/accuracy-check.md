# Runbook — check accuracy against ground truth

The only question that ultimately matters: how often does the pipeline read the display correctly,
and does it flag the times it does not?

## Inputs

- A completed run of a hand-checked video: `<output folder>/<video>_<time>_<model>/<video>.xlsx`.
- Ground truth: `lab-data-archive/validated/<video>/<video>.validated-vN.xlsx`. **`Actual` is the
  human-verified value** — that is the column to compare against. Header row and column order vary
  between sheets; find columns by name.

Hand-checked sheets exist for every video under `lab-data-archive/validated/` (8 videos; see
`lab-data-archive/README.md`).

## The quick way

`python tools/scan.py OUT VIDEO` scans without the window, then `python tools/scorer.py RUN VIDEO_DIR --list` does the join and
prints the numbers below, `VIDEO_DIR` being `lab-data-archive/validated/<video>`. Without arguments the scorer reads the values
saved in the hand-checked sheets, which come from older versions: that checks the scorer, not the current code.
For a check that needs no lab data, see [benchmark.md](../../../docs/benchmark.md).

## Join and compare by hand

Join on time: the run's `time_s` (seconds from 0) against ground truth's `Time(s)`. Confirm
the alignment on the first few rows before trusting any aggregate — an off-by-one in the time base
turns a perfect run into a disaster and a bad run into a mystery.

Compare the run's `parsed_value` against `Actual`.

## The four numbers worth reporting

Split every row two ways — right or wrong, flagged or not — and report all four:

| | flagged | not flagged |
|---|---|---|
| **wrong** | caught | **missed — the number that matters** |
| **right** | false alarm | fine |

- **Missed errors** are the real failure. A wrong reading that nothing flagged is a silently corrupt
  data point, and this whole design exists to make that count zero.
- **False alarms** are the price. They cost a human a glance at a frame. Cheap, but a pile of them
  trains people to ignore flags.
- Report accuracy as a plain count out of total, not just a percentage — 99.5% sounds fine until it
  is 3 bad rows in a 500-row spreadsheet.

Break down the caught column by `flag_reason` too: which checks are earning their runtime, and
whether the judge is catching anything the deterministic checks miss. If the judge agrees on
essentially everything, it is confirming rather than checking — see the judge note in
[../lessons.md](../lessons.md).

## Look at the frames

For every missed error, open the frame in `all_frames/`. That image is exactly what the model saw,
which makes the failure diagnosable: motion blur, glare, a mid-refresh display, a bad filter choice.
Pattern across several missed frames usually points at a sampling or filter setting, not the model.

## Record it

Write the result into `../../../docs/changelog.md` with the run settings and the video name. An accuracy number
without its settings is not a data point.
