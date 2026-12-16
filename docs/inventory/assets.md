# Assets and baselines

Test footage, ground truth, and the numbers a change gets measured against. All paths are relative
to `VideoOCR-AI\`.

## Test videos

`lab-data\video-resources\edited\composite-training-resources\` — pre-cropped to the display, ready to feed
the pipeline:

| File | Size | Notes |
|---|---|---|
| `G6-G7-VideoEdit.mp4` | 1.04 GB | **The reference video.** 30fps, ~8.3 min, 1920x1080. Ground truth available. |
| `G3-G2-C21-C28-VideoEdit.mp4` | 317 MB | ~3.4 min at 1 sample/s (204 frames). Ground truth available. |
| `40a-5-20-20-VideoEdit.mp4` | 592 MB | Ground truth is V6-Hybrid output, not hand-checked. |

Duplicates with run-name prefixes (`V9Test_`, `V9Val_`, `V9LaplacianTest_`, `V10Init_`) are copies
of the same footage — the V9 pipeline names its output folder after the input file, so renaming the
input was how past runs were kept apart. Worth replacing with an explicit run-name setting rather
than duplicating gigabyte files.

`lab-data\video-resources\edited\real-test-samples\` — `IMG_7448.mp4`, `IMG_7449.mp4`, `IMG_7471.mp4`. Real
test footage, not composites. Raw `.MOV` originals in `lab-data\video-resources\real-test-samples\` and
`lab-data\video-resources\raw-mov\` (Elastocaloric IR, Elastocaloric POE, iPhone).

## Ground truth

`lab-data\results\<video_name>\<video_name>_temperature_data.xlsx`. Columns: `Confidence`, `Flag`, `Time(s)`,
`Temp`, `Actual`, `Error` — so both the machine reading and the human-verified value are present.

Hand-checked ground truth exists for `G6-G7-VideoEdit` and `G3-G2-C21-C28-VideoEdit`. The real
readings drift slowly, which is exactly the pattern the temporal check has to tolerate without
flagging. (Actual values are lab data and are kept out of this repo.)

`lab-data\results\` also holds V6-Hybrid-era outputs (`IMG_7448_T1`, `IMG_7448_T2`, `IMG_7449`,
`IMG_7471_T1`, `IMG_7471_T2`, `V6Hybrid3TrialResults.xlsx`) — useful for comparing the classic-OCR
era against the VLM era.

## Prior V9 runs

`lab-data\outputs\` — four completed runs, each with `all_frames/`, `flagged_frames/`, the Excel, and
`settings.txt`: `40a-5-20-20-VideoEdit`, `G3-G2-C21-C28-VideoEdit`, `V9Test_G6-G7-VideoEdit`,
`V9Val_G3-G2-C21-C28-VideoEdit`. Read these before running anything expensive — a question about
past behaviour is often already answered on disk.

## Performance baseline

From `lab-data\outputs\G3-G2-C21-C28-VideoEdit\settings.txt`, a real run on 2026-06-10 — laplacian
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

`archive\v10-drafts\ui-ux-dummy-styles\liquid-glass-dummy-ui\` — a Claude-Design-generated React skeleton:
`styles.css` plus `tokens/{colors,fonts,glass,spacing,typography}.css`, a component set, an
SF-styled stroke icon set, and Cascadia Mono. Its written copy is generic caption-OCR filler and
should be ignored; the visual language is the reusable part. **Visual reference only** — it is never
imported or shipped as app code (HARD RULE 11). `window-11-dummy-ui\` is empty.
