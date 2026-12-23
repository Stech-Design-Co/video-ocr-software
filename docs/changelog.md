# Changelog

What actually changed, newest first. What comes next is in `.claude/project/queue.md`; this file is
the record of things that are done. One entry per meaningful change, dated.

---

## 2026-12-22 — After v10.0.0: the old browser page removed

- Removed the Gradio page and its launcher, build file and tests. The Windows app never used them. `v9.5.9` and
  `v10.0.0` still have them.
- Check GPU no longer talks about LM Studio when the app runs its own models (in the source; not in the released app yet).
- README and usage guide rewritten, and out-of-date notes corrected or removed.

## 2026-12-22 — v10.0.0: a native Windows app

The window is now a real Windows app (WinUI 3) instead of a web page in Edge. The reading engine is the one from v9.5.9:
the videos scanned with both gave the same readings, flags and saved frames, at the same speed.

- **Scan a video:** pick several videos from a list that folds away; they are scanned in the order picked.
- **Live progress:** overall progress with time elapsed and left, a bar for each step, and messages while a model
  loads. Readings appear as they are read. The run log gives the time each step and model started and finished.
- **Review results:** open a results folder from anywhere, or paste its path. Up and Down move between corrections.
  Says so when nothing was flagged.
- **Asks before losing work:** closing during a scan or download, or leaving a run with unsaved corrections.
- **Unreadable videos** in a queue are skipped and named at the end; the queue used to stop there. A video that breaks
  off early keeps its readings and gives a warning.
- **Model downloads** show real progress. The reader and the second opinion can't be the same model.

## 2026-12-22 — v9.5.9: faster scans, and fixes (pre-release)

Speed, measured on one laptop (RTX 5070 Ti Laptop, 12 GB) with the default models. "Before" already
includes the 1024 px frame size and the faster sampling.

| | 40-second clip | 97-second clip |
|---|---|---|
| Whole scan, before → after | 71 → 60 s | 162 → 138 s |

- **Frame size** (new option, 1024 px by default): frames are shrunk before the model reads them. On 1,915
  hand-checked frames, 1024 px reads about 2.7x faster than full size and changed 3 readings, all flagged.
- **Sampling** about 3.3x faster (24.0 → 7.5 s and 56.9 → 16.6 s): several frames are scored for sharpness at
  once. The same frames are picked and the saved images are identical, byte for byte.
- **Reading starts while frames are still being picked**, so sampling takes almost no extra time.
- **The next frame is handed to the model while it reads the current one**: reading about 5% faster,
  with identical readings and confidence (checked on 1,927 frames).
- Not included: reading several frames at once in the model. It was up to 28% faster with the same readings, but
  it moved the confidence values slightly, and the same frame must always give the same result.
- The app starts about 3.6 s sooner, and Review opens its thumbnails about 7x faster.

Fixes:
- `time_s` is the time in the video (a 29.97 fps video counts as 30, 0.1% off). At 2 frames a second, the reading at 9.5 s used to say 19.
  Corrections are now matched on the frame's file name.
- **Check GPU**, **Remove model** and a second **Start** are refused while a scan runs; they could stop or
  replace the model in use. The model server also stops after a GPU check.
- Cancelling while the scan waits for you to swap models by hand now offers the partial results instead of
  ending in an error.
- Cancelling during the second opinion keeps every finished reading; the second-opinion columns stay blank
  where it had not got to.
- Videos and folders with `°`, `é` or similar in the name can be scanned (every scan of one failed before), and
  a video with `[` or `]` in its name no longer fails at the very end, without a spreadsheet.
- Review no longer fails on the blank row of an empty table, and a scan always reports its end.
- Internal: the running scan moved out of the Gradio page into `modules/session.py`.

## 2026-12-19 and 2026-12-20 — v9.5.0, v9.5.5, v9.5.6

See the notes on the [Releases page](https://github.com/Stech-Design-Co/video-ocr-software/releases).

## 2026-12-15 — Modules renamed

- `V9ConfigMod.py` → `config.py`, `V9BackendMod.py` → `engine.py`, `V9ValidationMod.py` →
  `validation.py`, `V9InterfacingMod.py` → `pipeline.py`, `V9FrontendMod.py` → `app.py`.
  Versions are git tags now, so names carry no version. Launch with `python modules/app.py`.
- "V9" dropped from the UI title, console messages and the `settings.txt` header. No behaviour change.

## 2026-12-15 — Repo reorganised: working record moved, de-identified, wording fixed

- Layout: Claude's working record moved from `docs/` to `.claude/project/` (state, queue, spec, rules,
  architecture, cut-list, risks, lessons, inventory, plans, decisions, runbooks), following the
  scaffold layout. Root `docs/` now holds only human-facing docs: `usage.md`, `changelog.md`,
  `lineage.md`. `plansDirectory` in `.claude/settings.json` now points at `./.claude/project/plans`.
  Removed `docs/data/` and `docs/move-manifest.md` (git history keeps them).
- De-identified: removed absolute paths, personal-preference notes and `VideoOCR-AI/` path prefixes
  from committed docs; `CLAUDE.md` rewritten without personal details.
- Wording: "fully offline, no API keys" became "offline by default; optional OpenAI-compatible
  endpoint with an API key", with the endpoint listed as planned for v9.5.0, not built. LM Studio is
  no longer required in v9.5.0 but stays usable as one endpoint.
- Fixed broken links, stale folder names and spec numbering; stale comment in
  `modules/V9InterfacingMod.py` corrected (comment only, no code change).
- The git tag `pre-restructure` is a safety tag from before this reorg. It does not follow the
  `v[major].[minor].[patch]` rule and is not a release.
- Module renames (dropping the `V9` prefix) are a separate, later step.

## 2026-12-08 — Repo scaffolded, folders renamed to kebab case

- Folders renamed (`V9/` is now `v9/`, `VideoResources/` is `video-resources/`, and so on). Older entries keep the old names.
- Added the repo-root scaffold and `git init`. New plans go in `.claude/project/plans/` (the 2026-12-15 reorg moved them).

## 2026-09-09 — Workspace initialized

- Created the `.claude/` working directory: framing (`CLAUDE.md`), living spec (`SPEC.md`), this
  changelog, plus `context/`, `decisions/`, `plans/`, `runbooks/`, and `sessions/`.
- Surveyed the whole project lineage (V1–V6 experiments, V7/V8, V9, the skipped V10) and wrote it
  down in `context/lineage.md`.
- Captured the V9 core behavioural contract in `context/core-reference.md`, the machine and model
  setup in `context/environment.md`, test assets and timing baselines in `context/assets.md`, and
  the accumulated gotchas in `context/lessons.md`.
- Wrote three runbooks: running the pipeline, verifying a change headlessly, and checking accuracy
  against ground truth.
- No code written. `v9-imported-modules/` is untouched and byte-identical to `V9/Modules/`.
