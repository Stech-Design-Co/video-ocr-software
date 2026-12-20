# Assets and baselines

Test footage, ground truth, and the numbers a change gets measured against. All paths are relative
to the repo root.

Lab data is organized by validation status; `lab-data-archive/README.md` (local) is the full map.
`validated/<video>/` holds the video, its hand-checked sheet `<video>.validated-vN.xlsx` and
`past-runs/`; `unvalidated/<video>/` the same without a checked sheet; `raw/` the original footage.

## Test videos

Composites, pre-cropped to the display, ready to feed the pipeline (`lab-data-archive/validated/<name>/`):

| File | Size | Notes |
|---|---|---|
| `G6-G7-VideoEdit.mp4` | 1.04 GB | **The reference video.** 30fps, ~8.3 min, 1920x1080. Ground truth available. |
| `G3-G2-C21-C28-VideoEdit.mp4` | 317 MB | ~3.4 min at 1 sample/s (204 frames). Ground truth available. |
| `40a-5-20-20-VideoEdit.mp4` | 592 MB | Hand-checked (its Actual column corrects some readings; an older note said otherwise). |

Copies with run-name prefixes (`V9Test_`, `V9Val_`, `V9LaplacianTest_`, `V10Init_`) were
byte-identical duplicates (moved to `lab-data-archive/_duplicates/`). V9 names its output folder after the
input file, so renaming the input was how past runs were kept apart. Replace with an explicit
run-name setting.

Real test footage (iPhone), each folder with `.mp4` (edited) and `.MOV` (original):
`validated/IMG_7448`, `validated/IMG_7449`, `unvalidated/IMG_7471`. Trials 1-3
(`IR 2.5 phr e=50a`, `NR 2.5 phr e=40 Lg=5c`, `IR 2.5 phr e=40 Lg=5`) are in `validated/`. Raw
footage and the lab's own temperature logs: `lab-data-archive/raw/elastocaloric-ir/`, `raw/elastocaloric-poe/`.

## Ground truth

`lab-data-archive/validated/<video>/<video>.validated-vN.xlsx`. Columns include `Time (s)`, the machine
`Temp`, `Actual` and `Error` — so both the machine reading and the human-verified value are present.
Header row and column order vary between sheets; find columns by name.

Hand-checked sheets exist for 8 videos (see `lab-data-archive/README.md`). For `IMG_7448` and `IMG_7449`
the v6 and v7 sheets' `Actual` columns agree. The real
readings drift slowly, which is exactly the pattern the temporal check has to tolerate without
flagging. (Actual values are lab data and are kept out of this repo.)

Older-era runs (V1-V7) live in each video's `past-runs/` — useful for comparing the classic-OCR
era against the VLM era. `validated/_summary/V6Hybrid3TrialResults.xlsx` compares the three trials.

## Prior V9 runs

`lab-data-archive/validated/<video>/past-runs/v9-*` — four completed runs, each with `all_frames/`,
`flagged_frames/`, the Excel, and `settings.txt` (40a, G3-G2-C21-C28 twice, G6-G7). Read these before running anything expensive — a question about
past behaviour is often already answered on disk.

## Performance baseline

From `lab-data-archive/validated/G3-G2-C21-C28-VideoEdit/past-runs/v9-run/settings.txt`, a real run on 2026-06-10 — laplacian
sampling, greyscale filter, format + temporal checks, judge on:

```
204 frames (3.4 min of video at 1 sample/s)
sampling     287.0 s     ~1.4 s/frame
reading     1820.4 s     ~8.9 s/frame
judging     2239.1 s    ~11.0 s/frame
validation     0.0 s
total       4349.7 s     72.5 minutes
flagged        0
```

Read that twice: **72 minutes of wall clock for 3.4 minutes of video.** Model inference is ~93% of
it, and the judge pass alone is over half. Anything that touches sampling or validation is free by
comparison; anything that adds a model pass roughly doubles a run. The 8.3-minute reference video is
about 500 frames, so budget ~3 hours with the judge on.

This is the number to beat if v9.5.0 goes anywhere near performance, and the number to protect if it
does not.

## The V10 design system

`archive/v10-drafts/ui-ux-dummy-styles/liquid-glass-dummy-ui/` — a Claude-Design-generated React skeleton:
`styles.css` plus `tokens/{colors,fonts,glass,spacing,typography}.css`, a component set, an
SF-styled stroke icon set, and Cascadia Mono. Its written copy is generic caption-OCR filler and
should be ignored; the visual language is the reusable part. **Visual reference only** — it is never
imported or shipped as app code (HARD RULE 11). `window-11-dummy-ui/` is empty.
