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
   40 s clip scanned on the RTX with the trimmed exe). Pushed and released, see 0.
4. v9.5.9, done 2026-12-22 on branch `night/2026-12-22-v9.5.9`; numbers in `docs/changelog.md`. To do: review,
   merge into main, mark the release Latest. Not taken: reading several frames at once (lessons.md),
   scoring sharpness on shrunk frames. 768 px stays an option only: one new miss was not flagged there.
   Exact-match accuracy is ~63% at every frame size: the validated reference often sits at a different moment
   than the sampled frame.
   Decided 2026-12-22: v9.5.9 stays a pre-release.
   v10 base migration, built 2026-12-22 on `night/2026-12-22-v10` (state.md). Checked against v9.5.9 on `night/2026-12-22-v10-checks`. To do: review by hand, then
   pieces 11 and 12 of `plans/v10-plan.md`.
5. End goal (Sid, 2026-12-20): a fully native app, no Python, Gradio or browser. Language open (C++, C#,
   Rust). Reason: non-native apps load the system for no reason. Scan speed gains nothing from it (the
   model and OpenCV are already native); startup, memory and feel do.
6. After that: OCR-specific models through the bench; v10 native UI; professor's samples; Mac/ARC delivery.

7. v10.0.0 is released (2026-12-22). Next, on the owner's word: remove the Gradio app (`modules/app.py`, `modules/launcher.py`, `VideoOCR.spec`, `tests/test_app.py`,
   the `gradio` requirement), rewrite `docs/lineage.md`, shorten these records, delete old branches.
8. License and third-party notices, on the owner's word.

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
