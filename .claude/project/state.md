# State

What is decided and what is open. Read first.

v9.5.0 detail: `spec.md`.

## Decided

- 2026-12-16: Increments 2, 3 and 6 built and unit-tested (fake endpoint, fake llama-server); not yet run on a real model. App prompt and message layout now match the bench so the calibrated cutoffs apply. Grammar on llama-server, JSON schema elsewhere. Testing tools live in `tools/`, not `modules/`.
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
- Gradio stays for v9.5.0 (decided 2026-12-15); UI redesign is v10.
