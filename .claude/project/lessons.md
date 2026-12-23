# Lessons

Things that cost real time to learn. Read this before debugging something that feels familiar, and
add to it whenever a session burns an hour on a surprise.

## Blind upscaling silently produces empty reads

An early filter did a literal 4x upscale. On a 1080p frame that is 7680x4320, which blows past the
model's context — and the failure mode is not an error, it is an **empty string returned as the
read**. Fixed by making upscaling adaptive and capped: enlarge small crops toward a 1280px long
side (max 4x factor), clamp anything above a 1920px ceiling. On 1080p footage that means no upscale
at all. The `_4x` filter names were dropped because the behaviour is adaptive, not fixed.

**Generalize:** a vision model that gets too many pixels fails quietly. Any change to image size,
resolution, or tiling needs a real read test, not just a visual check of the output image.

## A cleaner image is not a more readable image

The `black_and_white` filter produces a stark, perfectly clean binarized display — and the model
misread it (`245.000...`) on frames it read correctly in greyscale. Grayscale keeps tonal cues that
the model apparently uses for digit segmentation. Do not switch the
default on the theory that higher contrast must be easier to read. (Greyscale was the default then; since
v9.5.0 it is no filter, which is what the confidence cutoffs were measured on.)

## The judge is only as independent as its lineage

V9's judge (MiniCPM-V 4.5) shared its language backbone, Qwen3, with the reader, so it was never fully independent. Today's
pair, Qwen reader and GLM judge, comes from different makers. Keep it that way when changing either.

**The tell to watch for:** near-100% agreement on a hard video means the judge is confirming rather than checking, and a
rubber-stamp judge manufactures false confidence.

## Temporal outlier detection needs two different statistics

The first temporal check produced false positives on ordinary data. A modified z-score with both
centre and scale taken locally flags every staircase step in a slow drift. The fix uses a **local
median** as the centre (so a steady ramp sits at its own median) and the **global MAD** of the whole
series as the scale (stable and scale-free). A normal step becomes a small z; a real spike stays
huge.

Known remaining edge: on a tiny sample that is flat except for one spike, the spike inflates the
global MAD enough to pull its own z just under the cutoff. The range check and the judge back it up.
The project owner has explicitly said **not to over-invest in the temporal check** — it is a cheap backstop,
not the primary defence.

## LM Studio will serve you a different model without saying so

Ask for a model id that is not loaded and LM Studio may answer using whatever is loaded. Nothing in
the response makes this obvious. The back-end therefore both calls `verify_model_available()` up
front and echo-checks the model id on every single read. Keep that guard in any adapter that talks
to LM Studio.

## The iGPU trap

With both an integrated and an NVIDIA GPU present, a model server can end up on the integrated one: everything still works,
just many times slower, and nothing says so. LM Studio did this. The bundled server names its device, and `check_gpu()`
(Check GPU in Settings) tests it with a few reads. Suspect it when reads are far slower than in
[assets.md](inventory/assets.md).

## Renaming modules breaks imports in two ways

Full-package imports that only resolve from one folder, and docstrings still naming the old version. Use bare imports, and
grep for the old name before calling a rename done.

## Cost asymmetry drives every design decision here

Sampling and validation are effectively free; model passes are essentially the entire runtime (see
[assets.md](inventory/assets.md)). A cheap deterministic check that catches even a few
errors is always worth adding. A second model pass roughly doubles the run and needs to earn it.

## Heavy jobs in parallel froze the laptop

A GPU run (llama-server, 9B model) alongside a UI-building agent ran 5x slower (273 vs 1,357 tokens/s) and
froze the machine until a restart. The bench speed is the baseline: compare the first reads against it and
stop at once if far off. Separately, llama-server's default memory-maps the model, leaving a 6.9 GB copy in
RAM; `--load-mode none` keeps it to 1.4 GB.

## A scorer that matches headers by substring picks the wrong column

App sheets have `judge_reading` before `parsed_value`; matching "read" took the judge's raw JSON and scored
every reading as missing (0%). A 0% or 100% score is a bug until shown otherwise; check the columns first.

## A test fixture that equals the parsed value hides a wrong-column read

The Review table showed `raw_reading` (the model's JSON reply) because the fixture's raw text was the bare
number. Fixtures should hold what the model really returns.

## Reading several frames at once changes the confidence (v9.5.9)

- `llama-server -np 2` or `4` read 97 frames 22-28% faster with the same text, but confidence moved by up to
  0.007 on 96 of them; repeat runs with one slot differ by exactly 0. Same frame, same reading rules it out.
- One slot with two requests queued closes the gap between requests: about 5% faster, bit-identical.
- Scoring sharpness on the shrunk frame picks other frames (18 of 40 the same). Full size, 64-bit, on 8
  threads with `cv2.meanStdDev` instead of numpy's variance is 3.3x faster and picks the same ones.
- `nvidia-smi` takes 3-6 s per call when the GPU is asleep; tests stub it.
- Readings without a decimal point come from out-of-focus, overexposed frames, not from the code. All flagged.

## A trimmed mp4 holds more frames than it plays

OpenCV's frame count includes the frames a trim hides: a healthy 40 s clip promised 44 s and would have been called damaged.
The length in the file's `mvhd` header is the played one. The test videos OpenCV writes are never trimmed, so only a real
clip showed it: try a new check on real footage before believing it.

## WinUI 3 window (v10, 2026-12-22)
- A `ContentPresenter` bound to an empty `Tag` in a template shows the title twice and crashed the app at start; use a
  `ContentControl`.
- An open multi-select `ListView` keeps the old picks when its items are replaced and counts them twice. Clear
  `SelectedItems` first.
- `picker.SuggestedStartFolder` only counts the first time: after that Windows opens the last-used folder.
  `SuggestedFolder` always opens where it says.
- A TextBox keeps DoubleTapped to itself, so a handler in XAML never runs. Listen on a parent with
  `AddHandler(DoubleTappedEvent, …, handledEventsToo: true)`.
- "Select all on focus" queued on the dispatcher can run after the first keys and wipe them. The first key
  has to do the selecting itself (`SelectOnce` in ReviewPage).
- Every engine reply already has an `ok` field. A command that returns its own `ok` reads as a failure.
- Building the test project does not rebuild the app. Build `app/VideoOCR.App` first, or the tests drive the old one.
