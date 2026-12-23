# How it is built

What the engine does and must keep doing. The code in `../../modules/` is the source of truth; this is the map.

The scan modules, acyclic imports:

```
config.py       typed defaults only, no I/O
engine.py       ReadResult, Engine protocol, ChatEngine (any OpenAI-compatible endpoint)
validation.py   normalize(), FrameValidation, checks, judge comparison
pipeline.py     orchestrator: intake, sample, filter, read, validate, Excel
session.py      the one running scan: start, cancel, swap gate, partial results; reports events
uistate.py      finished runs and corrections
models.py       model files: status, download, delete
runtime.py      the bundled llama-server
host.py         the Windows app's end: commands in, events out, no pipeline logic
```

Import direction: `host → session → pipeline → {engine, validation, runtime} → config`. Imports are **bare**
(`from config import Config`), so a launch works from any directory.

## Back-end

```python
@dataclass
class ReadResult:
    raw_text: str             # exactly what the model output
    value: str | None         # normalized reading, filled downstream
    confidence: float | None  # min per-character token probability; None if unmeasured
    engine_name: str
    char_probs: list | None   # (char, p, top-5 alternatives) per character of the reading

@runtime_checkable
class Engine(Protocol):
    engine_name: str
    def read(self, image: str | Path | bytes) -> ReadResult: ...
```

`ChatEngine(base_url, model_id, system_prompt, ..., api_key, seed, structured, logprobs)` talks to any
OpenAI-compatible `/chat/completions` endpoint (bundled llama-server, LM Studio, hosted APIs) over
plain `requests` (deliberately not the `openai` SDK). Per read: a fresh `[system prompt, one image]`
message list, temperature 0, fixed seed, no history. Structured output is `structured="grammar"`
(GBNF, llama.cpp) or `"json_schema"` (others); logprobs with top-5 give the measured confidence. If
the endpoint answers 400 to the optional fields (top_k, grammar/schema, logprobs) the engine drops
them for the rest of the run and confidence becomes None. Transport errors and 5xx are retried; an
empty answer is retried once. `verify_model_available()` plus a per-read echo-check (served model
must start with the requested id) guard against silent model substitution; called via `hasattr`.

## Orchestration

```python
process_video(video_path, cfg, engine=None, judge_engine=None,
              on_manual_swap=None, progress=None, on_flagged=None,
              log=None, cancel=None, run_name=None, on_reading=None,
              on_loading=None, on_warning=None, place="") -> Path
```

The single entry point. Stages, in order:

1. **intake** — open the video, read its frame rate, create a fresh, never-overwritten run folder
   `Outputs/<video>_<YYYYmmdd-HHMMSS>_<model id>[_<run_name>]/{all_frames,flagged_frames}` (the video
   is read in place, not copied).
2. **sample + filter** — `samples_per_second` (default 1.0) along the timeline. `laplacian` picks
   the sharpest frame per window by variance of the Laplacian; `first_frame` takes the first. No AI.
   **The filter is applied at save time**, so `all_frames/tNNNN.png` is exactly the image the model
   reads — every filter is auditable on disk. It is first shrunk to `frame_long_side` (1024 px). Sharpness is scored on 8 threads, at most 16 frames held.
   Frame files are numbered by sample; `SampledFrame.second` is the real time in the video.
3. **read** — runs while stage 2 is still sampling (`_sample_and_read`: a sampler thread feeds a queue).
   One back-end call per frame, stateless, greedy. The bundled server is handed the next frame while it
   reads this one (`engine.in_flight = 2`, still one slot, so results are identical); other endpoints get
   one request at a time. Reads are cached in
   `Outputs/read_cache.jsonl`, keyed by sha256 of the frame bytes + engine name, system prompt and
   decoding settings; a re-run of a killed video re-reads only the missing frames (the cache keeps
   `confidence` and `char_probs`).
4. **judge pass** (if enabled) — a second, independent pass over every frame with a *different*
   model, run after the reader pass finishes, so the two models never need to be resident at once.
5. **validate** — the post-pass over the full series (below).
6. **output** — copy flagged frames into `flagged_frames/` (copied, never moved), write the Excel,
   append timing to `settings.txt`.

Callbacks: `progress(stage, cur, total)`, `log(line)`, `on_flagged(n)`, `on_reading(frame, result)`,
`on_loading(role, model)` before a local model loads, `on_warning(message)`, `on_manual_swap()` for the
manual model-swap gate. `log` gets the timeline (`Timeline`: "HH:MM:SS  text"), which also goes to `run.log`; the timing
lines go to `settings.txt` only, unchanged since v9.5.9 so `compare_runs.py` can compare the versions.

A video that can't be read (not found, won't open, no frame rate, no frames) raises `VideoError`: `session.py` skips it,
reports `video_failed` and goes on. Any other error ends the queue. A video that gives under 95% of the frames it promises
(and two windows or more short) is read and warned about; for mp4/mov the promise is what the file plays (`_mp4_seconds`),
since a trimmed clip holds frames it does not play. `cancel` is a `threading.Event` checked at frame boundaries; setting it
raises `Cancelled(PartialRun)`, and `finalize_partial(partial)` writes a stamped
`<name>_PARTIAL.xlsx`. Per-stage wall-clock timing is humanized as `HH:MM:SS.mmm` by `_fmt_hms` —
**runtime durations only, never the spreadsheet's per-frame timestamps**, which are
seconds in the video.

`check_gpu(cfg)` returns a dGPU-vs-iGPU verdict by combining an `nvidia-smi` snapshot with probe
reads, because a model server silently running on the integrated GPU is a costly mistake.

A relative output folder resolves against the app folder (from source, the repo root), not the launch directory, so
results always land in the same place.

## Validation

Always-on: `normalize(raw, mask, allow_negative) -> (value, inserted)`. It never relocates an
existing decimal point; it inserts a missing one only when the digit count matches the mask (and
reports that as `decimal_inserted`); otherwise it returns `None` and the row is flagged
`format_fail`.

```python
@dataclass
class FrameValidation:
    parsed_value: str | None
    format_check: str = ""    # "" off | OK | inserted | fail
    range_check: str = ""     # "" off | OK | fail | skip
    temporal_check: str = ""  # "" off | OK | outlier | skip
    judge: str = ""           # "" off | agree | disagree
    flagged: bool = False
    flag_reasons: list[str] = field(default_factory=list)
    confidence: float | None = None
    judge_raw: str | None = None
```

- **Format** — structural, not statistical: does the reading match the mask (default `NN.N`)?
- **Range** — hard physical bounds. **Off by default** until real bounds are supplied.
- **Temporal** — modified z-score, centred on the **local median** (so a steady ramp sits at its own
  median) but scaled by the **global MAD** of the series (a stable, scale-free dispersion). An
  ordinary staircase step gives a small z; a true spike (24.5 read as 99.9) gives a huge one.
  Default window 5, cutoff 3.5. **Flag only.**
- **Judge** — a different model's independent read of the same frame; disagreement flags the row.
  It runs on *every* frame, not just the ones cheap checks already flagged, because its whole job is
  catching plausible-but-wrong reads that pass those checks.
- **Low confidence** — `read_confidence` below the model's cutoff in `config.CONFIDENCE_CUTOFFS` (0.9, qwen3.5 only).
- **The `confidence` column** — `1.0` on judge agreement, `0.0` on disagreement, `N/A` when the judge is off.
  Nothing else ever populates it.

Every flag records **which check produced it**, so a reviewer knows why.

## Output contract

```
Outputs/read_cache.jsonl   shared per-frame read cache
Outputs/<video>_<time>_<model>[_<run_name>]/
  run.log           the timeline plus any traceback
  all_frames/       t0000.png, t0001.png, ...   exactly what the model read
  flagged_frames/   copies of flagged frames
  <video>.xlsx
  settings.txt      [sampling] [filtering] [reading/format] [connection]
                    [validation] [hardware] [timing]
```

Excel — one sheet per video, one row per sampled frame:

```
time_s, frame, raw_reading, judge_reading, parsed_value, format_check,
range_check, temporal_check, judge, flagged, flag_reason, confidence,
read_confidence, flagged_value
```

Saving corrections in Review adds a `correction` column.

`confidence` is the judge-based one. `read_confidence` is the engine's measured min token
probability ("N/A" when unmeasured), with a colour scale. Flagged rows are filled; `flagged_value`
holds the parsed value on flagged rows only and feeds the marker-only series of the embedded line
chart of readings over time.

`parsed_value` is written as a real float (charts cleanly, no "number stored as text" warning) or
blank. `raw_reading` and `judge_reading` are verbatim model text. `flag_reason` joins multiple
reasons with `;`. `confidence` is `1.0` / `0.0` / `"N/A"`.

## Config defaults

```
samples_per_second   1.0            sampling_method   "laplacian"
filter_name          "unfiltered"   format_mask       "NN.N"
allow_negative       False          temperature       0.0 / top_k 1
frame_long_side      1024           backend           "local"
local_reader         "qwen3.5-9b"   local_judge       "glm-4.6v-flash"
outputs_dir          "Outputs"      models_dir        "models"

only with backend "endpoint":
base_url             "http://127.0.0.1:1234/v1"
backend_model_id     "qwen/qwen3-vl-4b"
judge_model_id       "minicpm-v-4_5"

validation: enabled True, format_check True, range_check False, temporal_check True,
            judge True, temporal_window 5, temporal_cutoff 3.5, judge_swap_mode "auto"
```

`FilterName = Literal["unfiltered", "greyscale", "contrast", "black_and_white", "adaptive"]`.
Upscaling is adaptive and capped: enlarge small crops toward 1280px long side (max 4x), clamp
anything above a 1920px ceiling. See [lessons.md](lessons.md) for why that cap is not optional.

## The Windows app

`app/VideoOCR.App` (WinUI 3 pages: Scan, Live, Review, Settings) on `app/VideoOCR.Core` (engine client, settings, scan
progress; no window code, so it is tested alone). The app starts the engine hidden and they exchange one JSON message per
line over stdin and stdout: commands with replies, plus the events of `session.Session`. `hello` refuses a different
protocol number. The engine is in a Windows job object, so it ends with the app even after a crash. Settings are in
`ui_settings.json` beside the app (never the API key); logs are in `%LOCALAPPDATA%\VideoOCR`.

## Local runtime (`runtime.py`)

`LlamaServer` runs the bundled llama.cpp `llama-server` (`runtime/llama/b13360/`, beside the app or
the exe): CUDA build when `nvidia-smi` exists, else Vulkan on the discrete GPU (`--device`, since
Vulkan also lists the integrated GPU). `start(model, mmproj, alias)` picks a free local port, waits
for `/health` and returns the base URL; starting another model swaps (one server at a time, so
reader and judge are never co-loaded). The child is in a Windows job object with
kill-on-close, so it dies with the app even on a crash; `atexit` stops it on a normal exit.
`pipeline.make_engine(cfg, role)` builds the reader/judge `ChatEngine`: `cfg.backend == "local"`
starts or swaps the server to `LOCAL_MODELS[name]` under `cfg.models_dir` (structured="grammar");
`"endpoint"` uses `cfg.base_url` + model id + optional `cfg.api_key`. The model list
`config.LOCAL_MODELS` is shared with `tools/bench.py`, and `SYSTEM_PROMPT` is the bench's prompt, so
the calibrated cutoffs apply to the app's reads.

Model manager (`models.py`): `status / download / delete` per `LOCAL_MODELS` name in the chosen
folder. Downloads use `huggingface_hub` at the pinned commits in `config.MODEL_SOURCES` (the files
the bench calibrated) and resume. Delete removes only that model's two files and its `.cache`, then
the folder if empty; `session.remove_model` refuses while the server is in use (Windows file lock).
`make_engine` gets paths from `models.model_files` and names the Model manager when a file is missing.
