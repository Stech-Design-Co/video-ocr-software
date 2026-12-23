# State

What is decided and what is open. Read first.

v9.5.0 detail: `spec.md`.

## Decided

- 2026-12-16: Increments 2, 3 and 6 built and unit-tested (fake endpoint, fake llama-server); not yet run on a real model. App prompt and message layout now match the bench so the calibrated cutoffs apply. Grammar on llama-server, JSON schema elsewhere. Testing tools live in `tools/`, not `modules/`.
- 2026-12-16: bench done (3 models x 1835 frames). Four truth labels were wrong (all three models agreed with the frame, checked by eye); fixed in new `validated-v7` sheets for 40a and G6-G7, v6 kept unchanged. Bench frames carry V6's reading in a banner overlay, so scores may be inflated until re-run on clean frames.
- 2026-12-18: banner ruled out (masked run: qwen3.5 99.8, qwen3-vl 99.8, glm 99.6). Display changes within a second, so truth is only exact to one frame; clean-video scores need truth labelled on those frames. Default filter is now `unfiltered` (what the bench calibrated). Normalize: `24.50` -> 24.5 flagged `trailing_zero`; `- 24.5` keeps the sign if negatives allowed, else None (flagged); `24.` -> None. Model manager built (increment 5); its delete/re-download check waits until the bench frees the models. PyInstaller install approved for increment 7.
- 2026-12-19: clean-video bench: all three models ~63% exact, ~88% within 1 s, and agree with each other on 99.3% of frames, so misses are truth timing, not misreads. Confidence cutoff: qwen3.5 < 0.9 flags `low_confidence` (local only); none for qwen3-vl or GLM (they read ~1.0 even when wrong; the judge covers them). Mask-built grammar (force `NN.N` while decoding) rejected for now: it would hide the rare dropped-decimal reads the clean-up already flags, and needs a re-bench. PyInstaller onedir builds from `VideoOCR.spec` (2.6 GB, excludes torch/paddle/transformers); the exe opens and its model manager resolves `models` beside the exe. Later: try OCR-specific models through the bench after v9.5.0.
- 2026-12-19: llama-server loads weights into VRAM only (`--load-mode none`, no memory-mapped copy in RAM), on the NVIDIA card only (`--device CUDA0`), and never shrinks settings to fit (`--fit off`). A GPU check run alongside a UI-building agent ran 5x slower than the bench (273 vs 1,357 tokens/s) and froze the laptop; GPU work now runs alone. Re-checked alone: RTX 5070 Ti, 1,302 tokens/s (bench 1,311), llama-server RAM 1.4 GB resident vs 6.9 GB with the old memory-mapped default.
- 2026-12-19: checks on the real models (scratch output in `lab-data/scratch/gpu-check/`): full app run on
  G3-G2 (qwen3.5 + GLM second opinion) 16 min for 204 frames, 85.7% exact (same as the clean bench; misses are
  truth timing), no server left after exit. Model manager: GLM download 196 s, byte-identical to the working
  copy, remove deletes files and folder. Scorer bug fixed: it scored `judge_reading` (first header with "read")
  instead of `parsed_value`; test now covers it.
- 2026-12-19: new UI built in Gradio from `design/ui-mock.html` (decisions: `design/v10-native-ui.md`): pages
  Scan a video / Live progress / Review results, Settings (input, output, model folders; models; remote server;
  theme), version tag, palette #191919/#1F1F1F/#303030/#517DD9/#E9B545/#C24944. Review shows readings beside
  frames; corrections go to a separate `correction` column. Remembered settings in `ui_settings.json` beside the
  app (git-ignored). Startup self-test in the sidebar ("Ready" or what is missing). `VIDEOOCR_NO_BROWSER=1` and
  `VIDEOOCR_PORT` for testing. `huggingface_hub` added to requirements and the exe build. `docs/usage.md` rewritten.
- 2026-12-15: v9.5.0 scope = harden V9, make LM Studio optional, ship one double-click portable build.
  No Rust rewrite, no new front end, no Hugging Face model manager; an optional endpoint URL + API key is allowed (see below). See `spec.md`.

- 2026-12-15: hosted model endpoints are allowed (user's choice per run). An API key is just
  endpoint auth: cloud (Anthropic, OpenRouter), ARC on campus, or a self-hosted box. Sending
  frames to Claude during development is fine; the professor knows.
- 2026-12-15: LM Studio stays usable as one endpoint among others (handy for trying models).
  The app lists the endpoint's models and tests the endpoint before a run.
- 2026-12-15: professor's samples have no ground truth. Accuracy on them is judged by
  per-reading confidence, judge agreement and the shape of the plotted series.
- 2026-12-15: reader and judge must come from different model lineages.
- 2026-12-15: "quality control" also means code/UI testing, not only accuracy.
- 2026-12-15: working record lives in `.claude/project/` (agent-facing); root `docs/` holds only human-facing docs (usage, changelog, lineage).
- 2026-12-15: dev machine has an NVIDIA driver supporting CUDA 13.5; no CUDA toolkit (not needed
  for llama.cpp release builds, which ship the runtime).

- 2026-12-15: dropped the "never read V7/V8 code" rule; archive/ stays local and is not pushed.
- 2026-12-15: lab-data may be reorganized (moves/renames with a count + checksum check); deletes
  still need the user's OK, since lab-data is git-ignored and has no git backup.
- 2026-12-15: modules renamed (versions are git tags): `config.py`, `engine.py`,
  `validation.py`, `pipeline.py`, `app.py`. Launch: `python modules/app.py`.
- 2026-12-15: lab-data reorganized by validation status (`validated/`, `unvalidated/`, `raw/`,
  `_duplicates/`); every file checksum-verified, undo list in `lab-data/_reorg/`. Map:
  `lab-data/README.md`. 8 videos have hand-checked sheets (incl. 40a, which older notes called
  unchecked). Professor's new samples are not in lab-data yet.

- 2026-12-16: v9.5.0 build plan approved after the grill (`plans/00-v9.5.0-build-plan.md`).
  Scorer and tests first. Engine = any OpenAI-compatible endpoint; bundled llama-server (b13360,
  CUDA 13.5 + Vulkan fallback) replaces LM Studio as the default.
- 2026-12-16: models chosen by research, not by re-running old ones: readers Qwen3.5-9B and
  Qwen3-VL-8B, judge GLM-4.6V-Flash. Baseline = machine readings already in the validated sheets.
- 2026-12-16: confidence = token probabilities (min/max/mean/spread per reading); flag cutoff
  calibrated per model on the validated debug frames; digit confusion map, per-digit cutoffs once
  a digit has >=10 errors. Judge kept, flagged rows only. Greedy, fixed seed, one slot.

## Open

- Professor's machine is an older Apple Silicon Mac (stated 2026-12-15): cannot run the models, and
  cannot run a Windows exe. VT ARC is a possible host; see `inventory/arc.md` (no B300; free hosted
  OpenAI-compatible API with vision models exists). Delivery shape open.
- Gradio stays for v9.5.0 (decided 2026-12-15). Native UI (PySide6 or a C# front end over the Python
  backend) is v10; the layout is agreed, toolkit open (`design/v10-native-ui.md`).
- Review shows the model's reading text from the `reading` field of its JSON reply, so "24.0" is not
  turned into 24 (decided 2026-12-19, `uistate._reading`). Pages and boxes hide with the `off` class (`app._box`), buttons with `visible="hidden"` (lessons.md).
- The bundled llama-server stops when a scan ends, so the app holds no VRAM while idle; the next scan
  loads the reader again (~10 s). Decided 2026-12-19, `app._run`.
- v9.5.5 (2026-12-19): the app opens in its own window, not a browser tab and terminal. Edge app mode
  (ships with Windows, nothing installed), chosen over pywebview (a new dependency and WebView2
  packaging). Closing the window quits the app. Folder fields take full paths, strip "Copy as path"
  quotes, have Browse buttons (Windows folder picker via tkinter) and save on their own.
- v9.5.6 (2026-12-20): the app window is Edge InPrivate with sync off (v9.5.5's own profile got
  signed in and synced the Windows account's passwords, bookmarks and history). Review opens on the
  newest run, not "this session's"; lists refresh on page open and with Refresh buttons. Typing on a
  Correction cell replaces its value, as in a spreadsheet.
- Considered, not built (2026-12-20): Claude Haiku 5.5 as an optional reader or second opinion over the
  API. ~2,700 image tokens per full-size frame, about $0.13 per 8-minute video one pass (estimate from
  published pricing). Limits: no token probabilities (no measured confidence), no sampling parameters
  (no repeatable reads), frames leave the machine. On-device stays the default; Sid was only curious.
- v9.5.9 (2026-12-22): `time_s` is real seconds; the running scan lives in `session.py`, which v10's
  engine host reuses; frames are read while the rest are sampled. Confidence must be bit-identical for a
  speed-up to be kept.
- v10 (2026-12-22, branch `night/2026-12-22-v10`): WinUI 3 window in `app/` on the
  Python engine (`modules/host.py`, one JSON message per line); the Gradio app stays. Plan pieces 0 to 10 built.
  The packed engine gives the same spreadsheets and images as v9.5.9 on both reference clips, in the same time.
  Build: `python tools/build_app.py OUT`. Tests: build `app/VideoOCR.App` in Release, then `dotnet test` in
  `app/VideoOCR.Tests` (drives the real window on fake models).
  Checked line by line against v9.5.9 on `night/2026-12-22-v10-checks` (same day): every line of the plan's section 3
  that a test can prove has one; spreadsheets match on every video and setting compared, and saved corrections too.
  Added there: native icons, and "Open a results folder" (change 7, in a commit of its own). Mouse and keyboard tests
  run only with `VIDEOOCR_HANDS=1`; the window tests can drive a packed app with `VIDEOOCR_APP=folder`.
  Open: Sid's own click-through, then pieces 11 and 12.
- v10, changes from the hands-on review (2026-12-22, branch `v10-review-changes`): all 15 lines of
  `plans/v10-review-changes.md`. The second opinion reads every frame, not only flagged ones as an older line above says:
  kept on purpose, since its disagreements flag frames that look fine alone.
- v10.0.0: owner tried it and said to release, 2026-12-22. Merged, tagged, released (marked Latest) without a license file.
- License: not decided. No license file until the owner says so.
- v9.5.9 stays a pre-release (decided 2026-12-22): it was a step on the way to v10.
