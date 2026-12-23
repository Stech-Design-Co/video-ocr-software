# Runbook — run a real video

How to use the app is in `docs/usage.md`. This is what matters when running it for a test.

1. The video is already cropped and trimmed to the display. There is no in-app cropping.
2. Nothing else heavy is running: GPU runs go alone.
3. Use an **empty output folder**. `read_cache.jsonl` in it makes a repeated scan reuse old reads and look fast.
4. From source, build the app first (`python tools/build_app.py OUT`, OUT a new folder), or call
   `pipeline.process_video` from Python with a `Config`.
5. Measured on v10.0.0 (RTX 5070 Ti Laptop, 1024 px, second opinion on, loading both models included): a 40 s clip takes
   about 1:15, a 97 s clip about 2:30. Much slower means something else is using the GPU.
6. After a scan no `llama-server` is left; after closing the app, no `VideoOCR.Engine` either.

To check two versions give the same result: `python tools/compare_runs.py RUN_A RUN_B`.
