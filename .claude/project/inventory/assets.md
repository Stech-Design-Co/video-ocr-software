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

## Earlier runs

`lab-data-archive/validated/<video>/past-runs/` holds runs from older versions, and `lab-data/reference-v9.5.9/` the v9.5.9
runs that v10 was compared with. Look there before running anything expensive.

## Performance baseline

v10.0.0 on the RTX 5070 Ti Laptop, defaults (1024 px, second opinion on):

| | 40 s clip | 97 s clip |
|---|---|---|
| Whole scan, loading both models included | about 1:15 | about 2:30 |
| Per frame, each model | about 0.65 s | about 0.65 s |

Nearly all of it is the two model passes, so a change to sampling or checks costs little and another model pass costs a lot.
For comparison, V9 through LM Studio took 72 minutes for 204 full-size frames.
