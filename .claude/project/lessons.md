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
the model apparently uses for digit segmentation. **Greyscale is the default for a reason.** Do not
switch it on the theory that higher contrast must be easier to read.

## The judge is only as independent as its vision encoder

MiniCPM-V 4.5's language backbone is Qwen3 — the same lineage as the Qwen3-VL reader. So it is not a
fully independent judge at the language level. The vision encoders do differ (MiniCPM uses a
SigLIP-based front end), and for digit OCR the vision front end dominates, so failure modes stay
largely uncorrelated. The project owner accepted this knowingly and will swap the judge if agreement ever
looks suspiciously high.

**The tell to watch for:** near-100% agreement on a hard video means the judge is confirming rather
than checking. Judge agreement is the only thing populating the confidence column, so a
rubber-stamp judge does not merely add no value — it manufactures false confidence, which HARD RULE
3 exists to prevent.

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

With both an Intel iGPU and the RTX dGPU present, LM Studio can end up on the integrated GPU — the
pipeline still works, just many times slower, and nothing tells you. `check_gpu()` combines an
`nvidia-smi` snapshot with probe reads to give a verdict. Check it before any timed run, and be
suspicious of read times far above the ~9 s/frame baseline.

## Renaming modules breaks imports in exactly two ways

The V9 to V10 rename left behind (a) fragile full-package imports
(`from ProjectLibrary.....V10.Modules.V10ConfigMod import ...`) that only resolve from the workspace
root, and (b) module docstrings and comments still saying `V9`. V9 had already fixed the same import
problem once. If v9.5.0 renames anything: **use bare imports from the first line**, and grep for the
old version string before declaring the rename done.

## Cost asymmetry drives every design decision here

Sampling and validation are effectively free; model passes are essentially the entire runtime (see
[assets.md](inventory/assets.md) — 93% of a real run). A cheap deterministic check that catches even a few
errors is always worth adding. A second model pass roughly doubles the run and needs to earn it.

## Heavy jobs in parallel froze the laptop

A GPU run (llama-server, 9B model) alongside a UI-building agent ran 5x slower (273 vs 1,357 tokens/s) and
froze the machine until a restart. The bench speed is the baseline: compare the first reads against it and
stop at once if far off. Separately, llama-server's default memory-maps the model, leaving a 6.9 GB copy in
RAM; `--load-mode none` keeps it to 1.4 GB.

## A scorer that matches headers by substring picks the wrong column

App sheets have `judge_reading` before `parsed_value`; matching "read" took the judge's raw JSON and scored
every reading as missing (0%). A 0% or 100% score is a bug until shown otherwise; check the columns first.

## Gradio 6: hide columns and groups with a CSS class, not visible=

`visible=False` blocks are mounted lazily. In 6.16 the first page opened that way works, but the next one
(Settings, then Review or Live) silently loses its update: the page stays blank, no error anywhere, the
server returned fine. `visible="hidden"` keeps it mounted but, set at build time on a column, hides
nothing: every page showed stacked on first load. So containers stay visible and toggle an `off` class
(`app._box`); buttons still use `visible="hidden"`, which works for them. Check the first load as well as
page switches in more than one order.

## A test fixture that equals the parsed value hides a wrong-column read

The Review table showed `raw_reading` (the model's JSON reply) because the fixture's raw text was the bare
number. Fixtures should hold what the model really returns.

## An Edge app window only ends its process with background mode off

`msedge --app=URL --user-data-dir=<own folder>` gives a window whose process can be waited on, but
only with `--disable-background-mode --disable-features=msEdgeStartupBoost`; otherwise Edge can
stay running after the window closes and the app never quits. To test a close from a script, post
WM_CLOSE to the window handle; `Process.CloseMainWindow()` did not close it. Scripted keystrokes
do not drive the Windows folder picker reliably: test what the app does with its answer instead.

## Reading several frames at once changes the confidence (v9.5.9)

- `llama-server -np 2` or `4` read 97 frames 22-28% faster with the same text, but confidence moved by up to
  0.007 on 96 of them; repeat runs with one slot differ by exactly 0. Same frame, same reading rules it out.
- One slot with two requests queued closes the gap between requests: about 5% faster, bit-identical.
- Scoring sharpness on the shrunk frame picks other frames (18 of 40 the same). Full size, 64-bit, on 8
  threads with `cv2.meanStdDev` instead of numpy's variance is 3.3x faster and picks the same ones.
- `nvidia-smi` takes 3-6 s per call when the GPU is asleep; tests stub it.
- Readings without a decimal point come from out-of-focus, overexposed frames, not from the code. All flagged.

## Gradio 6 page scripts, table height and Edge profiles (v9.5.6)

- `launch(js=...)` is stored in Gradio 6's config but never runs. Page scripts go in `launch(head=...)`
  as a `<script>`. The theme setting was silently never applied at start-up because of this; Gradio's
  own switch is the `?__theme=light|dark` query on the page address (launcher.py adds it).
- Forcing the Dataframe's scroll height with CSS (`.table-wrap { max-height: calc(100vh - …) }`)
  froze the page once the table filled: its virtual list re-measures forever. Use `max_height=` only.
- Its cells are `div.body-cell[data-col=N]` (0-based), not `td`; style them by that.
- An Edge `--app` window with its own `--user-data-dir` gets signed in to the Windows Microsoft account
  automatically and sets up full sync (passwords, bookmarks, history) in that profile. `--inprivate`
  plus `--disable-sync` stops sync; the title then shows "[InPrivate]".
- The built-in browser pane cannot run page scripts while the session's window is closed. Headless
  Edge driven over the DevTools protocol (`websockets` already ships with Gradio) works, including
  real key presses (scratch helper `cdp.py` pattern).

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
