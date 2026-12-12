# Runbook — run the pipeline on a real video

For the V9 core as imported. Update this when V11 changes how it launches.

## Before you start

1. **LM Studio is running** with its local server on at `http://127.0.0.1:1234/v1`, and the reader
   model (`qwen/qwen3-vl-4b`) is loaded or JIT-loadable. If the judge is on, its model
   (`minicpm-v-4_5`) must be loadable too — with `judge_swap_mode = "auto"` LM Studio swaps between
   passes on its own.
2. **The video is already cropped and trimmed** to the display. There is no in-app cropping.
3. **Confirm the dGPU.** Use the front-end's Check GPU button, or call
   `V9InterfacingMod.check_gpu(cfg)`. An accidental iGPU run works but is many times slower.
4. **Port 7860 is free**, or accept that the front-end will reuse whatever is already there.

## Launch

```bash
"/c/Program Files/Python313/python.exe" v9-imported-modules/V9FrontendMod.py
```

Opens `http://127.0.0.1:7860`. The launching terminal must stay open for the life of the run. VS
Code does not need to be open.

Use the Python at `C:\Program Files\Python313` — that is the interpreter the dependencies are
installed into.

## During the run

- One static per-stage progress bar plus a live elapsed clock; the run log shows each stage as it
  finishes.
- **Cancel** offers Discard (throw the partial run away) or Save partial (write
  `<name>_PARTIAL.xlsx` for what completed).
- If `judge_swap_mode = "manual"`, the run pauses between the reader and judge passes and waits for
  Continue after you swap models in LM Studio yourself.

## Expect it to be slow

~9 s/frame for the reader pass and ~11 s/frame for the judge pass. A 3.4-minute video at 1 sample/s
took **72 minutes** end to end. Budget roughly 3 hours for the 8.3-minute reference video with the
judge on. Read times far above that mean the iGPU — stop and check.

## Where the results land

`Outputs/<video_name>/` relative to the **project root**, not the launch directory. With the modules
sitting in `v9-imported-modules/`, the root resolves to `v11/`, so results appear in `v11/Outputs/`.

```
Outputs/<video_name>/
  <video_name>.xlsx     one row per sampled second
  all_frames/           exactly what the model read
  flagged_frames/       copies of flagged frames
  settings.txt          every setting used, plus per-stage timing
```

The Excel is saved by the pipeline itself — it does not depend on clicking the download button.

## Naming a run

The output folder is named after the input file, so two runs of the same video overwrite each other.
Past sessions worked around this by duplicating the video with a run-name prefix
(`V9Test_G6-G7-VideoEdit.mp4`), which costs a gigabyte per run. If V11 does repeated runs, add an
explicit run-name setting instead.
