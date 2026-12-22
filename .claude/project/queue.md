# Queue

What's next, in order. One heavy job at a time on the laptop (GPU runs alone).

0. v9.5.6 pushed (d4b72e2) and released 2026-12-20 (zip 0.80 GB, marked Latest). Zip recipe: `dist/VideoOCR` without
   `ui_settings.json`, 7-Zip `-tzip -mx=9`, below-normal priority, 4 threads.
1. v9.5.0: pushed, tagged, GitHub release with the zipped app (1.87 GB). `lab-data/scratch/gpu-check/`
   deleted on Sid's OK.
2. v9.5.5: own app window, no terminal, folder Browse buttons and full paths. Pushed, tagged, GitHub
   release (marked Latest). Ignore rule for every `lab-data*` folder and the scorer/bench move to
   `lab-data-archive/` are pushed too (76a2c4c).
3. v9.5.6 (fixes), done: lists refresh on page open plus Refresh buttons; bigger model reading; first
   keypress in a Correction cell no longer lost; Review layout with Save on top; saved theme applies at
   start; app window InPrivate with sync off. The old synced window profile (v9.5.5) was deleted on
   Sid's OK, 2026-12-20. CuPy and its CUDA DLLs dropped from the build on Sid's word (2.6 -> 1.3 GB;
   40 s clip scanned on the RTX with the trimmed exe). Tagged v9.5.6 locally; not pushed, no release.
4. v9.5.9 (speed), each step measured, accuracy checked with the scorer where it can change readings:
   - Shrink frames before the model: crops are upscaled to 1080p by Clipchamp, so ~2,000 image tokens
     of blur per frame. Bench done 2026-12-20 (`tools/bench.py --clean --size N`, 1,915 validated
     frames; results in lab-data-archive/bench-clean-sN/). Done, uncommitted: Scan page option
     (2026-12-20) Full / 1024 (default) / 768, `Config.frame_long_side`, shrunk at sampling so the saved
     frame is still the model input and the read cache keys stay separate. 40 s clip, both models:
     reading 78 -> 29 s, judging 28 s, same 40 readings as full size; sampling (32 s) is now the
     slowest stage. Caught at 0.9: 1024 3/3 changes, 768 2/3, 512 1/4, 384 1/3.
     Reader qwen3.5-9b, s/frame (full measured on 240 frames): full 2.05, 1024 0.76 (zip ran alongside),
     768 0.60, 512 0.51, 384 0.48; image tokens ~2,070 / 609 / 369 / 177 / 117. Same reading as full
     size on 99.8% at every size (3-4 frames differ, all doubtful at full size too). No empty reads.
     Second opinion glm-4.6v-flash at 768: 1.96 -> 0.51 s/frame, 99.6% same as full; it drops the
     decimal less (it did so on four frames at full size), so reader/judge disagreements fall
     11 -> 3. Those lost were mostly judge misreads or 0.1 timing offsets. One real new miss at 768:
     reader and judge agree on a value 0.2 off, reader conf 0.948, so not flagged.
     Exact-match accuracy is ~63% at every size, full included:
     the validated reference often sits at a different moment than the sampled frame.
   - Batched reads: llama-server `-np 2..4` (context scaled to match) and concurrent requests.
   - Read while sampling (CPU sampler feeds a queue the GPU reader drains).
   - Startup time: done, uncommitted. GPU name and self-test now run after the page shows (nvidia-smi
     took 2.7 s of build_ui); app serves at 6.6 s instead of 10.2 s from source. Rest is Gradio's import
     (4.6 s), which only the native app removes.
   - After the frame-size change (Sid, 2026-12-20): faster sharpness pick, half-size float32 Laplacian
     (39 -> 106 fps measured); measure how often it picks a different frame and how much sharper the
     old pick was.
   - Review thumbnails: done, uncommitted. Already cached in memory; the cost was the first open (PNG
     decode ~15 ms a frame, 5.1 s for 262 rows). Decoded on 8 threads: 0.72 s. Re-sorts 4 ms.
   - Look again at dropped decimals: many `decimal_inserted` flags on blurry upscaled crops (c8 run).
5. End goal (Sid, 2026-12-20): a fully native app, no Python, Gradio or browser. Language open (C++, C#,
   Rust). Reason: non-native apps load the system for no reason. Scan speed gains nothing from it (the
   model and OpenCV are already native); startup, memory and feel do.
6. After that: OCR-specific models through the bench; v10 native UI; professor's samples; Mac/ARC delivery.

## Later
- IMG_7448 / IMG_7449 score 21% / 48-53%, misses off by 0.1-0.3 on a display that changes every second and
  unflagged. Same before this build, and the 2026-12-19 bench (state.md) puts this down to truth timing (the
  validated value comes from another moment in the second), not misreads. Score these clips within 1 s.
- UI smoke test (`tests/test_app.py`) checks the page builds and hides containers with the `off` class;
  clicking through pages and Review is still by hand.
- The Live table fills only when a scan finishes (it reads the spreadsheet). Filling it per reading needs the
  reads streamed to the UI; titled "filled in when the scan finishes" until then.

## Done 2026-12-19 (exe checks for v9.5.0)
- Kill-and-resume PASS (no server left, cached reads reused, 85.7%).
- Pages: first load showed all pages stacked (`visible="hidden"` on a column hides nothing at build time);
  now containers hide with the `off` class. Checked on first load and in mixed page orders, source and exe.
- Review on a scratch copy: Flagged only, Sort by Conf, Reverse, frame preview, a correction saved into the
  copy's spreadsheet in its own column; the original run is unchanged.
- Exe from a fresh folder with Python off PATH: self-test Ready once Settings points at the models; folders
  persist over a reload; IMG_7449 scanned at ~2.0 s per frame read (same as run2), 7:38 with second opinion.
- The bundled server now stops after each scan (it held 7.5 GB of VRAM while idle); checked 0 MiB after a run.
- Repo `ui_settings.json` from testing removed.
