# v10 changes from the hands-on review

Agreed 2026-12-22, after the owner tried the packed v10 build. Status: all 15 built and covered by the automated tests, committed in 11f3924.
To do: see "Done when". Tick a line only when it is tested by hand on the packed app.
Applies to the Windows app (`app/`) and the shared engine (`modules/`). The old Gradio page is not changed.

## Scan a video
- [ ] 1. Video checklist that opens and closes on a click. Closed, it says "3 of 12 videos selected". Several videos can be
      picked; they queue in the order they were picked.
- [ ] 2. Frame size text, general rather than test counts:
  - `Full size: slowest, about 2 s/frame`
  - `1024 px (recommended): about 2.7x faster, with nearly identical readings`
  - `768 px: about 3.4x faster, but slightly less reliable`
  - Caption: `Smaller is faster, but at the smallest size a wrong reading is more likely to go unflagged.`

## Live progress
- [ ] 3. Progress row that opens and closes on a click, whole row highlighted on hover, chevron turns. Overall bar on top;
      Pick frames, First read and Second opinion indented under it with a thin connector, bars lined up with the main one,
      counts on the right. Starts open; the app remembers how it was left. A faint divider on the overall bar marks where
      the second opinion starts. No second opinion row when it is turned off. Follows the current video, with "1 of 2".
- [ ] 4. Percentage, elapsed time and estimated time left ("About 2 min left"), shown once a few frames are read.
- [ ] 5. "Loading reader…" and "Loading second opinion…" while a model loads.
- [ ] 6. Timeline log: clock time, start and finish of each phase with frame counts and duration, models loaded and unloaded,
      spreadsheet saved, total. In the window and in the run's `run.log`. `settings.txt` stays as it is, so
      `tools/compare_runs.py` still compares v10 with v9.5.9.

## Review results
- [ ] 7. A path field instead of the "Showing the folder you opened" line, without a title. Paste a path and press Enter, or
      browse. Changes only what Review shows, never the output folder setting. Unsaved corrections are still asked about.
- [ ] 8. "Open a results folder…" on the left; "Back to my output folder" beside it, only while another folder is shown.
- [ ] 9. Up and Down move between Correction cells. Left and Right stay inside the text. Enter still moves down.
- [ ] 10. Column order: t, conf, flags, frame, model reading, correction.
- [ ] 11. With "Flagged only" on and nothing flagged: "Nothing was flagged in this run." and a button that shows all readings.

## Fixes
- [ ] 12. Damaged video: when clearly fewer frames come out than the file says it holds, keep the readings and warn on Live
      progress and in the log. Reproduced: a file with its last 40% missing gave 13 of 20 frames and no message.
- [ ] 13. Unreadable video in a queue: skip it, scan the rest, list what failed at the end. Today the queue stops there.
- [ ] 14. The flag count starts again for each video, as the readings count does.
- [ ] 15. Save partial and Discard stay when a new scan is refused (cancel, Check GPU, then Start during the check).

## Not in this build
- Picking frames while the model loads: reading is the limit, so it saves under a second per video, and a failed load would
  leave a half-made run folder.
- Grouping a queue by model (every first read, then every second opinion): saves about 20 s per extra video, but no
  spreadsheet is finished until late in the queue.
- Second opinion on flagged frames only: `state.md` says so, the code reads every frame. Left as it is for now, since the
  disagreements also flag frames that look fine on their own.
- License and third-party notices: decided separately.

## Done when
Python tests, `tools/scorer.py` and the C# tests pass; `compare_runs.py` says a new run matches v9.5.9; one real scan runs
on the packed app, by itself on the GPU.

## Still open (2026-12-22)
- Pick frames showed "40 of 44" on a trimmed clip. Fixed in `modules/pipeline.py` (`est_total` uses the played length), test
  added in `tests/test_pipeline.py`; not run yet, not in the packed app. Run the tests, commit, package again.
- Real scan on the packed app: compare the new runs with v9.5.9 (`tools/compare_runs.py`), then the owner's own try.
- At narrow window widths the hint beside the Review table may be clipped: look at it on the packed app.
