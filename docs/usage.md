# Video OCR — v10.0.0

Reads a digital numeric display from video footage using a local vision-language model, flags doubtful readings, and exports one spreadsheet per video. Runs on-device and offline: the app ships with its own model server, so nothing else needs installing. A remote OpenAI-compatible server (LM Studio, or a hosted API with a key) can be used instead.

It was built to read a thermometer display during tensile tests, but nothing about the pipeline is hard-wired to temperature: the expected reading format, valid value range, and the model's reading prompt are all configurable, so the same tool can read any digital numeric display (a scale, a multimeter, a counter, etc.).

> This guide describes the version you have checked out. See the [repo README](../README.md) for how versions are tagged.

## AI Use Acknowledgement

I am not a programmer, I am a mechanical engineering student. I do not know python and this was entirely developed with Claude Code. Even though I designed the structure, vetted the plan files, and stayed involved during development, there may still be glitches that exist simply as a byproduct of AI-based programming. I had specific tasks that I needed to complete in the lab I work in and realized that there is an easier/better way to complete it, which it absolutely did by all means. The READMEs are also mostly AI generating, with my oversight, only because I didn't want to spend time on something that isn't really my professional focus, but still wanted to share what I had worked on.

## Why it exists

The aforementioned task was to go through videos second-by-second and record the data points in a spreadsheet; absolutely boring, tedious, and somewhat inaccurate. This pipeline automates the reading with a vision-language model, with safeguards and debugging tools that make it easy enough to manually read the frame the data point was derived from. Anything that looks wrong is **flagged for the user to check**, never corrected, smoothed, or dropped. I intentionally made sure to design such tools in, as minimal as they might be. The lab work required both accuracy and privacy, I didn't really care that some of the added steps reduced the speed, even though it was rather marginal.

## How it works

1. **Sample** — pull one frame per second from the video (configurable rate), picking either the sharpest frame in each second (Laplacian variance) or simply the first. No AI involved in this step. Reading (step 3) starts as soon as the first frame is picked.
2. **Filter** — optionally apply an image filter (greyscale, contrast/CLAHE, black and white, adaptive threshold). The default is none: the confidence cutoffs were measured on unfiltered frames.
3. **Read** — send each frame, one at a time and with no memory of prior frames, to a vision-language model. Decoding is deterministic (greedy, temperature 0, fixed seed), so the same frame always reads the same way. The model's own token probabilities give each reading a measured confidence (the lowest probability of any of its characters).
4. **Validate** — after every frame is read, a post-pass of checks runs over all readings: format, an optional physical range, sudden jumps, low confidence (for models where it is meaningful), and a second, *different* model that re-reads every frame and flags disagreements. All of these only **flag**; none ever change a value.
5. **Export** — one Excel workbook per video, with every reading, every check's result and the reason for each flag. Flagged frames are also copied out separately.
6. **Review** — in the app, look at each reading next to the frame it came from and type a correction where the model was wrong. Corrections go in their own column; the model's reading is kept as read.

## Requirements

- **Windows 10 or 11.**
- **An NVIDIA GPU with about 10 GB of memory** for the default models (developed on an RTX 5070 Ti 12 GB Laptop GPU). Other GPUs work through the bundled Vulkan build, more slowly.
- **About 25 GB of disk** for the three models (7 to 10 GB each). They download from inside the app.
- My Setup: I used a 2025 ROG Zephyrus G16 running Windows 11 with the U9-285H, 32GB RAM, and an RTX5070Ti 12GB Laptop GPU

## Installation

**The app (recommended):** unzip the `VideoOCR` folder anywhere and double-click `VideoOCR.exe`. Nothing else needs installing. Keep the folder together: `VideoOCR.exe` does not run on its own. Then open **Settings** (bottom of the sidebar), choose your folders with **Browse…**, and download the models under **Models**.

Your settings are kept in `ui_settings.json` beside the app. Error messages go to `app.log` and `engine.log` in `%LOCALAPPDATA%\VideoOCR`.

**From source:** needs the .NET 10 SDK, Python 3.10+ (developed on 3.13) with `requirements.txt` and PyInstaller, 7-Zip, and the llama-server builds in `runtime/`. This makes the app and its zip in a new folder:

```bash
python tools/build_app.py OUT
```

The older browser-based page is still in the source (`python modules/launcher.py`) and will be removed.

## Using it

The sidebar has three pages, plus **Settings** at the bottom. The bottom of the sidebar also says **Ready**, or what is missing (no GPU found, a model not downloaded).

1. **Scan a video.** Drop in one or more videos, browse for them, or open the list of your input folder and pick several; they are scanned in the order you picked them. Set the reading format (default `NN.N`, e.g. `24.6`), choose the checks and the frame size, and click **Start scan**. Crop or trim the video to the display first; there is no in-app cropping. **More options** holds the model choice, frame rate, frame pick, filter and jump sensitivity.
2. **Live progress.** Shows the overall progress with the time elapsed and left, and under it each step: picking frames, first read, second opinion. Click the progress row to fold the steps away. Readings appear as they are read; flags arrive when the video is finished. The run log lists when each step and model started and finished. **Cancel** offers to discard or save partial results. A video that can't be read is skipped and named at the end, and the rest of the queue is still scanned. **Open spreadsheet** and **Open run folder** open the results in Windows.
3. **Review results.** Opens on the newest run in your output folder (**Refresh runs** looks again; the Run list holds the older ones). Each row shows the time, confidence, flags, the frame, the model's reading, and a box for a correction; Up, Down and Enter move between the boxes. Show flagged rows only or everything, sort by any column, click a frame to enlarge it, and **Save corrections**. To see a run kept anywhere else, such as a USB drive, use **Open a results folder…** or paste its path and press Enter; your output folder setting doesn't change. **Back to my output folder** returns.
4. **Settings.** Input, output and model storage folders (**Browse…** or paste a full path; saved as you go); download or remove models; use a remote model server instead; light or dark theme.

## Configuration reference

All settings are explicit: nothing is inferred from the video or filename. Defaults live in `modules/config.py`.

| Setting | Default | Notes |
|---|---|---|
| Frames read per second | `1.0` | Sampling rate along the video's timeline. |
| Pick the frame by | sharpest | Sharpest frame in each second (variance of Laplacian), or the first. |
| Image filter | none | Greyscale, contrast (CLAHE), black and white, adaptive threshold. |
| Frame size | 1024 px long side | Each frame is shrunk before it is saved and read (never enlarged). Full size, 1024 or 768. On 1,915 hand-checked frames, 1024 read about 2.7x faster and changed 3 readings, all flagged; 768 read about 3.4x faster and left 1 of its 3 changes unflagged. Of the 3 changes, two were 0.2 and one was 1.0, on a frame where the decimal point was unreadable. |
| Reading format | `NN.N` | Expected digit/decimal pattern. |
| Negative numbers | off | Whether a leading minus sign is valid. |
| Reader model | `qwen3.5-9b` | Bundled choices: `qwen3.5-9b`, `qwen3-vl-8b`, `glm-4.6v-flash`. |
| Second-opinion model | `glm-4.6v-flash` | Must differ from the reader. |
| Low-confidence flag | below `0.9` for `qwen3.5-9b` | Measured on the bench. The other two models report about 1.0 even when wrong, so only the second opinion catches their misreads. |
| Second opinion | on | Doubles the read time. |
| Sudden jumps | on | Modified z-score, window `5`, cutoff `3.5`. |
| Allowed range | off | Off until you supply real physical bounds. |
| Decoding | temperature `0`, top-k `1`, seed `42` | Fixed. |
| Remote server | off | Base URL, model ids and API key under Settings. Manual model swap is available for servers that need it. |
| Output folder | `Outputs` | A full path, or a name inside the app folder. Quotes from Windows' "Copy as path" are removed. |
| Model storage folder | `models` | A full path, or a name inside the app folder. |

The model server always runs the models entirely in GPU memory on the NVIDIA card, without keeping a copy of the model in system RAM.

## Output

Each scan gets its own folder in the output folder, named `<video>_<date-time>_<model>`:

- **`<video>.xlsx`** — one row per reading:

  | Column | Meaning |
  |---|---|
  | `time_s` | Where the reading is in the video, in seconds (9.5 = 9.5 s). |
  | `frame` | The frame's file name in `all_frames/`, numbered in order (`t0019.png` is the 20th reading). |
  | `raw_reading` / `judge_reading` | Verbatim text from the reader and the second-opinion model. |
  | `parsed_value` | The reading fitted to the format mask, as a number. |
  | `format_check` / `range_check` / `temporal_check` / `judge` | Each check's result (blank if off). |
  | `flagged` / `flag_reason` | Whether the row is flagged, and which checks flagged it. |
  | `confidence` | Second-opinion agreement (1 agree, 0 disagree; `N/A` if off). |
  | `read_confidence` | The reader's measured confidence (lowest character probability); `N/A` if the server did not report probabilities. |
  | `flagged_value` | The reading again, on flagged rows only (for charting). |
  | `correction` | Added when you save corrections from Review results. |

- **`all_frames/`** — every sampled frame, exactly as the model saw it.
- **`flagged_frames/`** — copies of the flagged frames.
- **`settings.txt`** and **`run.log`** — the exact settings, per-stage timing and any error.

A killed or cancelled scan can be re-run: frames already read come from a cache in the output folder instead of being read again.

## Trust guarantees

- **A reading is never silently altered.** Validation only flags. A person's correction goes in its own column next to the model's reading.
- **Confidence is measured, never self-reported.** It comes from the model's token probabilities and from an independent second model.
- **Every frame is read independently.** No history carries over between reads.
- **Same frame, same model, same machine: same reading.**
- **Failures are loud.** A missing model, or a server that won't start, stops the run with a clear error. A video that can't be read is named, and one that breaks off early gives a warning.

## Known limitations

- No in-app cropping.
- Windows only.
- In a window narrower than about 1000 px, the hint and enlarged frame on Review are cut off.

## Project structure

```
app/              # the Windows app (C#, WinUI 3) and its tests
modules/
  host.py         # connects the app to the engine
  session.py      # the running scan: start, cancel, partial results
  uistate.py      # remembered settings, run listing, saving corrections
  pipeline.py     # orchestrator: intake, sampling, filtering, reading, output
  engine.py       # model adapter: reads one image, measures confidence
  validation.py   # checks and the second opinion
  runtime.py      # bundled llama-server
  models.py       # model manager: download, remove
  config.py       # explicit settings and defaults
  launcher.py, app.py  # the older browser-based page
runtime/          # llama-server builds (CUDA, Vulkan)
tools/            # build script, scorer and bench (development only)
tests/            # stdlib unittest
VideoOCR.Engine.spec  # PyInstaller build of the engine
docs/usage.md     # this file
```
