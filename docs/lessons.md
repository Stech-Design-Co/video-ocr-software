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
largely uncorrelated. The user accepted this knowingly and will swap the judge if agreement ever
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
The user has explicitly said **not to over-invest in the temporal check** — it is a cheap backstop,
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
[assets.md](assets.md) — 93% of a real run). A cheap deterministic check that catches even a few
errors is always worth adding. A second model pass roughly doubles the run and needs to earn it.

## User-preference notes

- Plain-text questions, asked inline and one at a time. The AskUserQuestion popup was rejected
  twice.
- Expect to be grilled (`/grill-me`) before a plan is approved. Plans go through plan mode.
- No installs without explicit per-install approval.
- `/caveman` gets invoked for whole sessions sometimes — terse output, full technical accuracy. It
  is session-scoped, not a standing preference.
