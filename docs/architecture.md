# The V9 core — behavioural contract

What the carried-forward pipeline actually does. If V11 keeps this core, **this is the behaviour
that must not regress**; if V11 replaces part of it, this is the baseline any replacement is
measured against. Source of truth is the code in `../v9-imported-modules/` (byte-identical to
`v9/modules/`); this file is the map, not a substitute for reading it.

Five modules, ~1470 lines total, acyclic imports:

```
V9ConfigMod       102 lines   typed defaults only, no I/O
V9BackendMod      171 lines   ReadResult, Engine protocol, LMStudioEngine
V9ValidationMod   223 lines   normalize(), FrameValidation, checks, judge comparison
V9InterfacingMod  612 lines   orchestrator: intake, sample, filter, read, validate, Excel
V9FrontendMod     365 lines   Gradio UI — thin, no pipeline logic
```

Import direction: `Frontend → Interfacing → {Backend, Validation} → Config`. Imports are **bare**
(`from V9ConfigMod import Config`), so a launch works from any directory.

## Back-end

```python
@dataclass
class ReadResult:
    raw_text: str             # exactly what the model output
    value: str | None         # normalized reading, filled downstream
    confidence: float | None  # None unless a trustworthy source provides it
    engine_name: str

@runtime_checkable
class Engine(Protocol):
    engine_name: str
    def read(self, image: str | Path | bytes) -> ReadResult: ...
```

`LMStudioEngine` talks to LM Studio's OpenAI-compatible API over plain `requests` (deliberately not
the `openai` SDK). Per read: a fresh `[system prompt, one image]` message list, greedy decoding,
no history. `verify_model_available()` plus a per-read echo-check guard against LM Studio silently
serving a different model than the one requested — that guard is LM Studio-specific and is called
via `hasattr`, so other engines stay pluggable.

## Orchestration

```python
process_video(video_path, cfg, engine=None, judge_engine=None,
              on_manual_swap=None, progress=None, on_flagged=None,
              log=None, cancel=None) -> Path
```

The single entry point. Stages, in order:

1. **intake** — open the video, read its frame rate, create `Outputs/<video_name>/{all_frames,
   flagged_frames}`.
2. **sample + filter** — `samples_per_second` (default 1.0) along the timeline. `laplacian` picks
   the sharpest frame per window by variance of the Laplacian; `first_frame` takes the first. No AI.
   **The filter is applied at save time**, so `all_frames/tNNNN.png` is exactly the image the model
   reads — every filter is auditable on disk.
3. **read** — one back-end call per frame, stateless, greedy.
4. **judge pass** (if enabled) — a second, independent pass over every frame with a *different*
   model, run after the reader pass finishes, so the two models never need to be resident at once.
5. **validate** — the post-pass over the full series (below).
6. **output** — copy flagged frames into `flagged_frames/` (copied, never moved), write the Excel,
   append timing to `settings.txt`.

Callbacks: `progress(stage, cur, total)`, `log(line)`, `on_flagged(n)`, `on_manual_swap()` for the
manual model-swap gate. `cancel` is a `threading.Event` checked at frame boundaries; setting it
raises `Cancelled(PartialRun)`, and `finalize_partial(partial)` writes a stamped
`<name>_PARTIAL.xlsx`. Per-stage wall-clock timing is humanized as `HH:MM:SS.mmm` by `_fmt_hms` —
**runtime durations only, never the spreadsheet's per-frame timestamps**, which stay integer
seconds.

`check_gpu(cfg)` returns a dGPU-vs-iGPU verdict by combining an `nvidia-smi` snapshot with probe
reads — it exists because LM Studio silently running on the Intel iGPU is a real and costly mistake
on this machine.

Output root resolves against the **project root** (`Path(__file__).resolve().parent.parent`), not
the launch directory, so results always land in the same place.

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
- **Confidence** — `1.0` on judge agreement, `0.0` on disagreement, `N/A` when the judge is off.
  Nothing else ever populates it.

Every flag records **which check produced it**, so a reviewer knows why.

## Output contract

```
Outputs/<video_name>/
  all_frames/       t0000.png, t0001.png, ...   exactly what the model read
  flagged_frames/   copies of flagged frames
  <video_name>.xlsx
  settings.txt      [sampling] [filtering] [reading/format] [connection]
                    [validation] [hardware] [timing]
```

Excel — one sheet per video, one row per sampled second:

```
time_s, frame, raw_reading, judge_reading, parsed_value, format_check,
range_check, temporal_check, judge, flagged, flag_reason, confidence
```

`parsed_value` is written as a real float (charts cleanly, no "number stored as text" warning) or
blank. `raw_reading` and `judge_reading` are verbatim model text. `flag_reason` joins multiple
reasons with `;`. `confidence` is `1.0` / `0.0` / `"N/A"`.

## Config defaults

```
samples_per_second   1.0            sampling_method   "laplacian"
filter_name          "greyscale"    format_mask       "NN.N"
allow_negative       False          temperature       0.0 / top_k 1
base_url             "http://127.0.0.1:1234/v1"
backend_model_id     "qwen/qwen3-vl-4b"
judge_model_id       "minicpm-v-4_5"
outputs_dir          "Outputs"

validation: enabled True, format_check True, range_check False, temporal_check True,
            judge True, temporal_window 5, temporal_cutoff 3.5, judge_swap_mode "auto"
```

`FilterName = Literal["unfiltered", "greyscale", "contrast", "black_and_white", "adaptive"]`.
Upscaling is adaptive and capped: enlarge small crops toward 1280px long side (max 4x), clamp
anything above a 1920px ceiling. See [lessons.md](lessons.md) for why that cap is not optional.

## Front-end

Gradio, thin by rule. Upload, every setting exposed with hover tooltips, one static per-stage
progress bar plus a live elapsed clock, a run log, a flagged count, Check GPU, Cancel with a
Discard / Save-partial choice, and an Excel download. It runs `process_video` on a worker thread and
gates the manual model swap with a Continue button. Launches on an explicit
`server_name=127.0.0.1, server_port=7860`, reusing the port if something already holds it.
