# VideoOCR 10.0.0: migration plan

Written 2026-12-21 against commit `d4b72e2` (v9.5.6) plus the uncommitted v9.5.9 work described in
the laptop session of 2026-12-20. This is a plan only. It contains no app code, and it is safe to
commit (no names, no local paths, no readings).

> **Re-checked against v9.5.9 on 2026-12-22.** Section 9 is done in v9.5.9: the time column, the two unsafe
> buttons, saving a partial, `session.py`. "Read while sampling" shipped too, so sampling and reading overlap.
> The reference is three runs (a 40-second clip twice, a 97-second clip once), identical to each other where
> repeated: the noise allowed in section 8 is 0. Piece 1 passed on WinUI 3, so WPF is not used.
> Differences from the message list in 5.2: `scan.video` holds name, i and n (no run folder); `scan.done` holds
> nothing.
> Section 3 is ticked only where a test or a measurement covers the line; the rest waits for level D.

---

## 1. Plain-English summary

**What changes:** the window you click in. Gradio (a web page dressed up as an app) goes away, and a
real Windows app written in C# takes its place.

**What stays:** everything that does the work. Picking frames, running the models, the checks, the
spreadsheet and the model downloads all stay in Python, using the same files you have now.

**How the two halves work together:** think of a front desk and a workshop. The C# app is the front
desk: it shows the forms and takes your clicks. The Python engine is the workshop: it runs hidden in
the background. They pass short written notes back and forth ("start this scan", "frame 40 of 204
done"). When you close the window, the workshop closes too.

**What you should notice**

| | v9.5.9 | v10 |
|---|---|---|
| Window ready to use | 6.6 s from source, measured. 4.6 s of that is loading Gradio | Target: 2 s. The engine finishes loading behind it |
| Scan speed | Set by the models and frame picking | The same. A new window can't speed this up |
| Adding a video | Gradio copies the file first | Opens it where it is, no copy |
| Live readings table | Empty until the scan ends | Fills in as frames are read |
| Closing mid-scan, or leaving Review with unsaved corrections | Work is lost with no warning | It asks first |

**Why Python stays:** the heavy parts already run as fast compiled code that Python only calls:
`llama-server` for the models and OpenCV for the video. Rewriting the Python around them would gain
almost no time, and it would risk changing readings the lab already trusts.

**The biggest risk** isn't the Python side. It's the Review table, where you type corrections next to
frames. So the plan builds that first, as a go or no-go test, before anything else gets written.

**How you'll know it worked:** the same video goes through v9.5.9 and v10, and a script compares the
two spreadsheets cell by cell. If any reading or flag differs, v10 isn't done.

---

## 2. Decisions

### Already made
- The Python engine stays. (This replaces item 5 in `queue.md`, "fully native app, no Python".)
- The app is C#, with a native Windows look.
- Same layout, format, behavior, features and tools as v9.5.9. UI updates that suit a desktop app are
  welcome.
- Finish v9.5.9 first. Then v10.0.0 is built by one main Opus session.

### Defaults this plan uses (change any of them)

| # | Choice | Default here | Why |
|---|---|---|---|
| D1 | Window toolkit | **WinUI 3**, falling back to **WPF** if piece 1 fails | It gives the native Windows 11 look. Section 6 has the evidence |
| D2 | Extras beyond v9.5.9 | **The seven in section 3.7**, nothing else | Each one fixes lost work or a missing answer |
| D3 | `time_s` when the rate isn't 1 per second | **Fix it in v9.5.9**, before the reference is frozen | The column is wrong today (section 9.1) |
| D4 | The Gradio app after v10 ships | **Delete it from `main`**; the `v9.5.9` tag keeps it | Two windows means fixing everything twice |

### Known limit
v10 will be Windows-only, like today's build. It doesn't solve the professor's Mac, which is still
open in `state.md`. Keeping the engine separate from the window does leave that door open: another
front end could use the same engine later.

---

## 3. Parity checklist

Taken from `modules/app.py`, `launcher.py` and `uistate.py`. Tick each line in v10. Keep the label
wording unless a line says otherwise. Items marked **(9.5.9)** aren't in the repo yet: re-read them
in the code once 9.5.9 is tagged.

### 3.1 Window and sidebar
- [x] Own window, title "Video OCR", opens at 1280 x 880, no console
- [x] Starting it again while it runs shows the running app and doesn't start a second engine
- [x] Sidebar pages: **Scan a video**, **Live progress**, **Review results**; the current one is highlighted
- [x] Sidebar foot, in order: GPU name (or "GPU: none found"), health line, "Reader: … / Judge: …",
      version, **Settings** button
- [x] Health line shows "Ready" or red tags. The possible problems are: server found no GPU, server
      can't start, model X is not downloaded
- [x] GPU name and health fill in after the window shows, with "checking…" until then **(9.5.9)**
- [x] Health re-runs when folders are saved, models change, or the reader or judge choice changes
- [x] The Reader/Judge line follows the chosen models, or the remote ids when remote is on
- [x] A startup failure shows a message box that points to the log
- [x] Palette from `design/v10-native-ui.md`: blue for actions, yellow for flags, red for cancel, remove and missing

### 3.2 Scan a video

| Control | Type | Default | Goes to |
|---|---|---|---|
| Drop one or more videos here | file drop, multiple, `.mp4 .mov .avi .mkv` | empty | video list |
| Or pick from your input folder | multi-select list | none | video list |
| ↻ Refresh list | button | | re-reads the input folder and keeps picks that still exist |
| Reading format | text | `NN.N` | `format_mask` |
| The display can show a minus sign | checkbox | off | `allow_negative` |
| Second opinion | checkbox | on | `validation.judge` |
| Sudden jumps | checkbox | on | `validation.temporal_check` |
| Allowed range | checkbox | off | `validation.range_check` |
| Min / Max | numbers, may be empty | empty | `validation.range_min` / `range_max` |
| Frame size **(9.5.9)** | choice: full, 1024, 768 | 1024 | `frame_long_side` (`0`, `1024`, `768`) |

Under **More options** (folded by default):

| Control | Type | Default | Goes to |
|---|---|---|---|
| Reader model | dropdown, 3 models | `qwen3.5-9b` | `local_reader` |
| Second-opinion model | dropdown, 3 models | `glm-4.6v-flash` | `local_judge` |
| Frames read per second of video | number | `1.0` | `samples_per_second` |
| Pick the frame by | sharpest / first | sharpest | `sampling_method` (`laplacian`, `first_frame`) |
| Image filter | dropdown, 5 choices | None | `filter_name` |
| Jump check: neighbours compared | number | `5` | `validation.temporal_window` |
| Jump check: cutoff | number | `3.5` | `validation.temporal_cutoff` |
| Run the checks at all | checkbox | on | `validation.enabled` |
| Flag readings that do not match the reading format | checkbox | on | `validation.format_check` |
| Instruction sent to the models | 3-line text | `SYSTEM_PROMPT` | `system_prompt` |

- [x] All help texts carried over, including the frame-size descriptions with their measured numbers
- [x] Dropped and picked videos are merged in order, each one once
- [x] The input list also refreshes when the page opens
- [x] **Start scan** jumps to Live progress and is disabled while a scan runs
- [x] Starting with no video says "No video selected. Go to Scan a video and add one."
- [x] Scan choices are **not** remembered between launches (only the five settings in 3.5 are)

### 3.3 Live progress
- [x] Status line: `<video> (i of n) · <stage> x of y · <elapsed>`. Stages: Starting, Sampling,
      Reading, Judging, Validating
- [x] Progress bar, plus three counts: Read, Flagged (yellow), Lowest confidence
- [x] Before any scan: "Nothing running. Start a scan first."
- [x] Readings table with columns `t`, `Reading`, `Conf`, `Flags`. It folds, and the fold is remembered
- [x] Run log, one line per timing entry
- [x] **Cancel** becomes "Cancelling…" and stops at the next frame. Videos still waiting are dropped
- [x] After a cancel: **Save partial results** writes `<run>_PARTIAL.xlsx`, and **Discard partial** writes nothing
- [x] Manual model swap (remote only): the scan pauses, and **Continue (second-opinion model loaded)** resumes it
- [x] Errors show as `ERROR - <type>: <message>`, and the scan stops there
- [x] **Open spreadsheet**, **Open run folder** and **Review results** buttons; the first two say so when there's nothing to open yet
- [x] When a scan ends, the model server stops and video memory is freed

### 3.4 Review results
- [x] Opens on the newest run in the output folder, and looks again each time the page opens
- [x] With no runs: "Nothing to see here!" and a **Scan a video** button
- [x] Run list, newest first. A full spreadsheet is preferred over a PARTIAL one
- [x] **Refresh runs**, **Flagged only** (on by default), **Sort by** and **Reverse**
- [x] Sort rules, with ties in time order: `t`; reading as a number, unreadable last; confidence, `N/A`
      last; flags, most first; corrected rows first
- [x] Columns: `t` (mm:ss), Frame (110 px thumbnail, or a red "missing" tag), Model reading, Conf
      (3 decimals or `N/A`), Flags (yellow tags), Correction
- [x] Model reading and Correction in large bold type (26 px)
- [x] The reading shows as the model wrote it (`24.0`, not `24`). Reuse `uistate._reading`
- [x] "x of y readings" and "n corrections (model readings are kept as read)"
- [x] Clicking a frame enlarges it at the side with its time and reading, and it stays in view while scrolling
- [x] Typing on a Correction replaces what's there, **and the first key is kept**; double-click edits it
- [x] Corrections on rows hidden by the filter are kept
- [x] **Save corrections** writes only the `correction` column. Clearing a box clears its cell
- [x] A failed save says to close the spreadsheet if it's open in Excel

### 3.5 Settings
- [x] Input, output and model folders. Each has a text box and **Browse…**, and saves by itself
- [x] Pasted paths are cleaned: quotes and spaces removed, `~` and `%VARIABLES%` expanded
- [x] Says so when the input or model folder doesn't exist
- [x] Models table (model, state, GB) with **Download**, **Remove** (asks first) and **Refresh**
- [x] An interrupted download resumes when run again
- [x] **Use a remote server instead of the models on this computer** (`backend`). When on, it shows Base URL, Reader model id,
      Second-opinion model id, API key (hidden) and Second-opinion model swap (auto / manual)
- [x] Theme: Dark (default) or Light, applied at once and at the next start
- [x] **Check GPU** with its green, yellow or warning answer
- [x] **Back to Scan a video**
- [x] `ui_settings.json` beside the app keeps the same five keys: `input_dir`, `outputs_dir`, `models_dir`, `theme`, `live_open`
- [x] The API key is never written to disk, a log or a command line. (Today it isn't saved or logged)

### 3.6 Files on disk (must not change)
- [x] Run folder `<video>_<YYYYmmdd-HHMMSS>_<model>`, never overwritten
- [x] `<video>.xlsx`: same 14 columns, red-filled flagged rows, confidence colour scale, frozen header, chart
- [x] `all_frames/`, `flagged_frames/` (copies), `settings.txt`, `run.log`
- [x] `read_cache.jsonl` in the output folder. A v9.5.9 cache must still work in v10, and the reverse
- [x] Runs made by v9.5.x open in v10's Review page

### 3.7 Deliberate changes in v10
These are the only planned differences from v9.5.9.

1. **Live table fills as frames are read** (time, reading, confidence). Flags still arrive at the end,
   because the jump check needs the whole series.
2. **Ask before losing work:** closing during a scan or download, and leaving a run with unsaved
   corrections. Today, reopening Review silently drops unsaved corrections.
3. **Real download progress.** Today's message says progress "shows in the console", but the app has no console.
4. **Browse starts in the input folder,** and videos open in place instead of being copied.
5. **Unsafe buttons are off during a scan:** Check GPU, Remove model, and Start (section 9.2 says why).
6. **The reader and the second opinion can't be the same model.** Today the text says so but nothing stops it.
7. **Open a results folder…** on Review: shows a run from anywhere, once, without changing Settings. A
   folder of runs lists them. Opening one only reads it; Save corrections writes to its own spreadsheet.
   Asked for by Sid on Dec 22. In a commit of its own, so it can be taken out alone.

**Not in 10.0.0:** cropping inside the app, an editable multi-job queue, a time-left estimate, new
models, a Mac or cluster version, auto-update, an installer.

---

## 4. Where the UI and the engine are tangled today

**Finding: much less than feared.** `pipeline.py` never imports Gradio. It already reports through
plain callbacks (`progress`, `log`, `on_flagged`, `on_manual_swap`) and a cancel flag. `engine.py`,
`validation.py`, `models.py`, `runtime.py`, `config.py` and `uistate.py` are clean too. This was
checked by loading `pipeline` and `uistate` on a machine with no Gradio installed.

The tangle is a handful of functions inside `app.py`:

| In `app.py` today | What it does that isn't UI | Where it goes |
|---|---|---|
| `_run` | Worker thread, loop over videos, flag totals, partial result, swap pause, stopping the server | `modules/session.py` (new, no Gradio) |
| `_SWAP`, `_CANCEL`, `_PARTIAL`, `_SESSION` | Shared state for the one running scan | Fields on the session object |
| `_build_config` | 25 values (26 with frame size) in a fixed order become a `Config` | `config_from_dict()`, by name instead of position |
| `_self_test`, `_gpu_line` | Startup health | `session.py` |
| `_check_gpu`, `_model_delete` | Reach into `pipeline._SERVER` directly | `session.py`, which refuses them during a scan |
| `_live_rows`, `_load_run`, `_save_corrections` | Thin wrappers over `uistate` | Host commands that call `uistate` |

**The seam:** everything above the line below is C#. Everything under it is Python.

```
VideoOCR.exe (C#)     pages, sorting, filtering, thumbnails, pickers, theme, ui_settings.json
------------------------------- JSON lines over stdin/stdout -------------------------------
host.py (new)         reads commands, sends events
session.py (new)      one scan at a time: start, cancel, swap, partial
pipeline / engine / validation / models / runtime / uistate     unchanged
llama-server.exe      unchanged, still started by runtime.py
```

**Rules for the split**
- C# never writes a spreadsheet, never parses a raw model reply and never decides a flag.
- C# may format, sort, filter and show pictures from disk.
- C# owns `ui_settings.json`, so the theme is right before the engine is up.

---

## 5. How the app runs the engine

### 5.1 The channel
**Pick: JSON lines over the engine's stdin and stdout.** There's no port to clash and no web server,
and the engine sees at once when the app is gone. A local HTTP server would also work, but it brings
back the port and "already in use" problems of v9.

Gotchas to handle on day one:
- **Keep stdout clean.** One stray `print` from a library would corrupt the channel. First thing in
  `host.py`: keep a private copy of stdout for messages, then point normal stdout and stderr at the log.
- **UTF-8 both ways, no byte-order mark.** In C#, use `new UTF8Encoding(false)` for stdin. In Python,
  open both streams as UTF-8 with `\n` line ends. Video names can hold any character.
- **Always drain stderr** in C#, or a full pipe can freeze the engine.
- **Build the engine exe with `console=True`** and start it with `CreateNoWindow = true`. PyInstaller's
  windowed mode sets stdin and stdout to `None` [S8], which would kill the channel.
- **Send absolute paths only.** `runtime.APP_ROOT` and `pipeline._ROOT` are worked out from where the
  exe sits, and the engine is moving to a subfolder. A relative `models` or `Outputs` would point
  somewhere new. C# resolves them against the app folder, and the host rejects relative paths.

### 5.2 Messages
Every command has an `id`, and its reply repeats it. Events have no `id`.

| Command | Reply or effect |
|---|---|
| `hello` | protocol number, app version, `Config` defaults, model names, filter names |
| `health {models_dir, reader, judge}` | GPU name, list of problems |
| `scan.start {videos[], config{}}` | `ok`, or `busy` |
| `scan.cancel`, `scan.continue`, `scan.save_partial`, `scan.discard_partial` | `ok`, plus the file path for a save |
| `gpu.check {config{}}` | verdict text, or `busy` |
| `models.status`, `models.download`, `models.delete` | table rows, or `busy` |
| `runs.list {outputs_dir}`, `runs.load {run}`, `runs.save_corrections {run, corrections}` | run list, rows, saved path |
| `shutdown` | stops the model server and exits |

| Event | Holds |
|---|---|
| `scan.video` | video name, i of n, run folder |
| `scan.progress` | stage, current, total |
| `scan.reading` | time, frame file, reading, confidence. Needs one small optional callback in `read_frames` |
| `scan.log` | one line |
| `scan.waiting_swap` | manual swap pause |
| `scan.flagged` | count for the finished video |
| `scan.video_done` | spreadsheet path |
| `scan.cancelled` | whether a partial can be saved |
| `scan.done`, `scan.error` | totals, or error type and message |
| `models.progress` | model, bytes so far, total |

- Commands are read on the main thread. A scan or download runs on its own thread, so Review still works during a scan.
- `hello` fails loudly if the protocol numbers differ, so a mixed-up app and engine can't run together.
- If 9.5.9 ships "read while sampling", two stages overlap. `scan.progress` already names its stage, so the page can show both.

### 5.3 Life of the engine

| Moment | What happens |
|---|---|
| Start | The window shows at once and the engine starts beside it. Start scan stays off until `hello` answers |
| No `hello` in 30 s | An error panel with **Open log** and **Try again** |
| Cancel | Sets the same cancel flag as today. It takes effect at the next frame |
| Cancel while a model loads | Today this can't interrupt the load. After 15 s, offer **Force stop**, which ends the engine. Reads already done stay in the cache |
| Close when idle | `shutdown`, wait up to 3 s, then close |
| Close during a scan | Ask: **Keep scanning** or **Stop and close** |
| Engine crashes | A banner with the last log lines and **Restart engine**. Running the same video again reuses the cached reads |
| App crashes | Windows ends the engine and `llama-server` too: C# puts the engine in a job object with kill-on-close, the same trick `runtime.py` uses. The engine also exits when stdin closes |
| Long silence | Not an error. A model load may take up to 300 s and a read may retry for minutes, so never kill the engine on a timer. The elapsed clock ticks in C# |

---

## 6. Toolkit: WinUI 3 or WPF

| | WinUI 3 | WPF |
|---|---|---|
| Native Windows 11 look | Built in | Fluent theme since .NET 9. Microsoft says its support is "still in progress" [S4], and `ThemeMode` was still marked experimental in tests on .NET 10 [S5] |
| Ready-made data table | **Not in stable.** `TableView` is experimental, and the docs say not to use it in production [S1] | `DataGrid`, built in |
| Current stable version | Windows App SDK 2.7.2, Dec 8, 2026 [S2] | Part of .NET 10, supported to Nov 14, 2028 [S6] |
| Support window | The 2.x line ends Apr 29, 2027 [S2], so expect an upgrade each year | Follows .NET 10 |
| Start time, one blogger's test, April 2026 [S7] | about 1.4 s cold, 0.7 s warm | about 1.8 s cold, 0.9 s warm |
| Help for Claude Code | Microsoft has a WinUI plugin that lists install steps for Claude Code [S3] | None needed; it's older and better known |

**Is TableView stable yet?** No. As of Dec 8, 2026 it appears only in the experimental releases
(2.5.4, 2.6.6 and 2.7.1), not in stable 2.7.2.

**Pick: WinUI 3 on stable 2.7.2, with .NET 10. Don't use `TableView`.** Microsoft's own advice for
stable apps is a `ListView` with a column layout [S1]. That fits here: Review has six fixed columns and
a few hundred rows, and each row holds a picture, tags and a text box, which is what `ListView` rows
are for. Sorting and filtering are a few lines in C#.

**Fallback: WPF,** if piece 1 fails its test. Only the page files would change. The engine, the
messages and the non-visual C# code carry over, so the cost is small if it's decided early.

---

## 7. Packaging and startup

**Shape: the same as today, a zip you unpack and double-click.** No installer, no admin rights.

```
VideoOCR/
  VideoOCR.exe            the C# app, with its .NET and WinUI files beside it
  ui_settings.json        made on first run, same keys as v9
  models/                 default model folder, as today
  engine/
    VideoOCR.Engine.exe   PyInstaller build of host.py, without Gradio
    runtime/              llama-server, CUDA and Vulkan
```

- C# project settings: `WindowsPackageType=None`, `WindowsAppSDKSelfContained=true`, `SelfContained=true`,
  `win-x64`. Lab computers then need nothing installed for the window itself [S9].
- `VideoOCR.spec` loses the four Gradio packages it collects and `module_collection_mode`. Keep `huggingface_hub`. `tkinter` can go too.
- Keep `runtime/` inside `engine/`, because `runtime.py` looks for it beside its own exe.
- **Size:** today is 1.3 GB unpacked and 0.80 GB zipped, mostly `llama-server` and its CUDA files.
  Expect about the same: Gradio leaves, and roughly 90 MB of .NET and WinUI arrives [S7].
- **Windows warning:** the exe isn't signed, so Windows may show a "protected your PC" screen on first
  run. Signing costs money and isn't in this plan.
- **Lab PC needs don't change:** Windows 10 or 11, an NVIDIA card with about 10 GB, about 25 GB of disk.

**Startup targets**

| Step | Target | Basis |
|---|---|---|
| Window visible and usable | under 2 s cold | 1.4 s in one blog test [S7], not measured on this app |
| Engine answers `hello` | under 4 s | v9.5.9's 6.6 s minus Gradio's 4.6 s leaves about 2 s from source. The packed exe hasn't been measured |
| GPU name and health | about 3 s more | `nvidia-smi` alone took 2.7 s. This runs in the background |

The 6.6 s was measured from source. Time the packed v9.5.9 exe before comparing, since the 9.5.5 notes
said 15 to 30 s for the exe.

---

## 8. Proving v10 matches v9.5.9

**Compare the contents of the spreadsheets, not the files.** Two files holding identical data still
differ byte for byte, because each stores its save time. This was checked with the current
`write_excel`.

**Level A: seconds, no GPU, on every change**
- The existing Python tests keep passing (66 at last count).
- New host tests use a tiny made-up video and a fake engine, and send every command in 5.2. Include
  cancel, save partial, a bad path, `busy`, a stray `print`, and stdin closing mid-scan.
- **Wiring test, the most valuable one.** Set every Scan and Settings control to a non-default value,
  start a scan against a fake host, and check the `config` that arrives. It catches a control wired to
  the wrong setting, which is the likeliest mistake when 26 values move by hand.
- C# defaults must equal the defaults in `hello`.

**Level B: the compare script, `tools/compare_runs.py`**

| Compared | Rule |
|---|---|
| All 14 columns, every row | equal; `read_confidence` within the noise found below |
| Every image in `all_frames/` | same SHA-256 |
| File names in `flagged_frames/` | same list |
| `settings.txt` | same, ignoring timestamp, GPU snapshot and timings |
| Formatting | same flagged-row fills, one chart, one colour scale |

**Level C: real models, GPU alone, before release**
1. Run v9.5.9 **twice** on the same clip with separate, empty output folders. Any difference is the
   natural noise. This matters if 9.5.9 ships batched reads, because batching can shift the numbers.
2. Run v10 on the same clip and compare. It must be no worse than step 1.
3. Repeat on three videos: the 40-second clip, IMG_7449 (real motion blur), and one with many flags.
4. Repeat once with every option changed: a filter, another frame size, range check on, second opinion off.
5. Save the same corrections in both, and compare again.

Use fresh output folders each time. A shared folder would reuse `read_cache.jsonl`, and the test would
pass without the models ever running.

**Level D: a person clicks through** section 3, once on the laptop and once on a lab PC.

---

## 9. Worth doing in v9.5.9 first (optional, separate from v10)

### 9.1 Fix the time column (recommended)
`time_s` counts samples, not seconds. At 1 frame per second they're the same thing, so past runs at the
default rate are fine. At any other rate the column is wrong:

| Frames per second read | Last row says | Really at |
|---|---|---|
| 0.5 | 4 | 8.0 s |
| 1.0 | 9 | 9.0 s |
| 2.0 | 19 | 9.5 s |

This comes from running `sample_frames` on a made-up 10-second, 30 fps clip. The cause is that `second`
goes up by one per sample. The fix touches the time label, the corrections (matched on whole-number
`time_s`) and Review's `mm:ss`, so match corrections on the frame file name instead. Fix it before
freezing the reference, or v10 will copy the error on purpose.

### 9.2 Two buttons that can break a running scan
- **Check GPU** starts the reader model on the one shared server. Pressed during the second-opinion pass,
  it swaps the model out from under the scan. It also leaves the server running afterwards, holding video memory.
- **Remove** a model stops the server if that model is loaded, even mid-scan.

The fix is to refuse both while a scan runs, and to stop the server after a GPU check. Found by reading
the code, not by running it.

### 9.3 Save partial can drop finished readings
Cancelling during the second opinion keeps only the frames both models had read. In a test with 10 frames
read and 2 judged, the partial sheet had 2 rows. Cancelling before the second opinion starts keeps all
10. Better: keep every reading and leave the judge columns blank.

### 9.4 Move the scan logic out of `app.py` (the one that helps v10 most)
Create `session.py` as in section 4 and have Gradio call it. v9.5.9 then proves the new piece on real
scans before v10 depends on it. If you'd rather ship 9.5.9 sooner, this becomes piece 2 below.

### 9.5 Freeze a reference
After tagging v9.5.9, run the Level C videos once and keep the run folders in the git-ignored data area
as the answer key.

---

## 10. Build order

One main Opus session does this in order, with a commit after each piece. "Subagent OK" marks pieces that
a Sonnet subagent could take **if you want to**. The rest should stay with the main session, because
later pieces depend on their details.

| # | Piece | Who | Done when |
|---|---|---|---|
| 0 | Tag v9.5.9, freeze the reference (9.5), re-check section 3 against the final code | Main | Reference runs saved, checklist updated |
| 1 | **Go or no-go: the Review table.** A bare WinUI window showing one real run in a `ListView` | Main | All five checks below pass |
| 2 | `session.py` and `config_from_dict` (skip if done in 9.5.9) | Main | Gradio app still works, tests pass |
| 3 | `host.py`, the messages, the optional per-reading callback, host tests | Main | Level A host tests pass from a plain Python test client |
| 4 | App skeleton: window, sidebar, theme, settings file, engine start, stop and crash handling | Main | Killing either side leaves no process behind. Checked in Task Manager |
| 5 | Scan a video page | Subagent OK | Wiring test passes for every control in 3.2 |
| 6 | Live progress page | Subagent OK | Full fake scan, cancel, save partial, swap and error all shown correctly |
| 7 | Settings page | Subagent OK | Wiring test passes, and a small test download shows progress and resumes |
| 8 | Review page, grown from piece 1 | Main | 3.4 ticked, corrections compare equal to v9.5.9 |
| 9 | `compare_runs.py` and Level C | Main (script: Subagent OK) | No differences beyond v9.5.9's own noise |
| 10 | Packaging | Main | Zip runs from a fresh folder with Python off PATH, and startup is timed |
| 11 | Lab PC check, then `docs/usage.md`, `changelog.md` and `lineage.md` | Main (docs: Subagent OK) | Level D ticked on both machines |
| 12 | Remove Gradio (`app.py`, `launcher.py`, spec entries, `requirements.txt`), tag `v10.0.0` | Main | Tests pass; push and release only on your word |

**Piece 1 checks** (use a run with 250 or more rows):
1. The run opens in under 1 s.
2. Scrolling is smooth, with thumbnails loading as you go.
3. Click a Correction box and type `23.2`: it reads `23.2`, not `3.2`. (v9 had this exact bug.)
4. Enter moves to the next row's box.
5. Type in one row, scroll far away and back: the text is still there and in the right row.

If any check still fails after one session of work, switch to WPF and its `DataGrid`, and move on.

**Tips for the pieces**
- **Typing (piece 1):** select all the text when a Correction box gets focus. Save on every keystroke, not
  when focus leaves, because `ListView` reuses row controls while scrolling.
- **Thumbnails (piece 1):** let Windows shrink them (`DecodePixelWidth`), and load them from a file stream
  so names with `#` or `%` work.
- **Folders (piece 7):** the Windows App SDK's own pickers have a `SuggestedStartFolder` [S10]. Confirm it
  takes any path on 2.7.2.
- **Download progress (piece 7):** compare the size of the partial file with the expected size, rather than
  hooking into Hugging Face's progress bar.
- **C# layout:** one app project, one plain library (messages, sorting, form values) and one test project.
  Most of it can then be tested without opening a window.

**Working rules**
- **Never run a GPU scan while subagents or builds are going.** That froze the laptop on v9.5
  (`lessons.md`). At most two subagents at once.
- Give each subagent only its page's part of section 3, the message list in 5.2 and one finished page as a
  pattern. Subagents don't change `host.py` or the message list; they ask the main session.
- Installs need your OK first. Expected: the .NET 10 SDK, Microsoft's `winapp` command-line tool, and
  optionally Microsoft's WinUI plugin for Claude Code [S3].
- The repo is public: no local paths, names or readings in commits.

---

## 11. Risks

| Risk | What this plan does |
|---|---|
| The Review table feels bad in WinUI | Piece 1 tests it first, with WPF ready |
| A control is wired to the wrong setting | Wiring test on every control |
| v10 looks identical but skips the models | Fresh output folders in Level C |
| v10 grows into a redesign, as the first v10 did | Section 3.7 is the full list of changes. Anything else waits for 10.1 |
| Engine left running and holding video memory | Job object, stdin check, and a kill test in piece 4 |
| WinUI needs yearly upgrades | Accepted. WPF would avoid it |

---

## 12. What this plan couldn't check
- The v9.5.9 code itself, which is only on the laptop. Its items come from that session's record.
- The old drafts in `archive/v10-drafts/`, also only on the laptop. `lineage.md` says that version used a
  local web server with web pages, so little should carry over except its queue ideas.
- Anything on Windows: start times, typing behavior and memory use are targets until piece 1.
- Whether the lab PCs meet the GPU requirement.

---

## Sources
Read on 2026-12-21; some pages were cached copies from the dates shown.

- [S1] TableView docs, "experimental", and advice for stable apps (Nov 7 copy): https://learn.microsoft.com/en-us/windows/apps/develop/ui/controls/table-view
- [S2] Windows App SDK release notes (Dec 19 copy) and support dates (Dec 14 copy): https://learn.microsoft.com/en-us/windows/apps/windows-app-sdk/release-notes/windows-app-sdk-2-0 and https://learn.microsoft.com/en-us/windows/apps/windows-app-sdk/release-channels
- [S3] Microsoft's agent plugins, with Claude Code install steps (Nov 14 copy): https://github.com/microsoft/win-dev-skills
- [S4] What's new in WPF for .NET 10 (Nov 26 copy): https://learn.microsoft.com/en-us/dotnet/desktop/wpf/whats-new/net100
- [S5] WPF `ThemeMode` tests on .NET 10: https://s-iguchi09.github.io/articles/wpf-fluent-thememode-runtime-switch/
- [S6] .NET support dates: https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core
- [S7] WinUI and WPF compared, one developer's own tests: https://www.ctco.blog/posts/winui-vs-wpf-2026-practical-comparison/
- [S8] PyInstaller, windowed mode and stdout: https://pyinstaller.org/en/v6.18.0/common-issues-and-pitfalls.html
- [S9] Unpackaged and self-contained WinUI apps: https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/unpackage-winui-app
- [S10] `FolderPicker` members: https://learn.microsoft.com/ko-kr/windows/windows-app-sdk/api/winrt/microsoft.windows.storage.pickers.folderpicker
