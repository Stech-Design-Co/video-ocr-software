# Version lineage

Every version in this project is a **complete, independent build**, not an incremental patch. Later
versions are clean rebuilds and deliberately do not share code with earlier ones. All of them live
side by side under `VideoOCR-AI/`.

## The classic-OCR era — V1 to V6

`VideoOCR-AI/archive/legacy-v1-to-v6/`, organized by execution target rather than by feature:

- `Non-Accelerated/` — V1, V2
- `CPU-only/` — V1, V2 (V2 adds multiprocessing)
- `GPU-NPU-only/` — V1, V2, V3
- `Hybrid/` — V1 through V6

All named `*extract_temp_from_video.py`. Single-script tools built around conventional OCR with
heavy preprocessing. V6 Hybrid was the workhorse — most of the ground-truth spreadsheets under
`VideoOCR-AI/lab-data/results/` were produced or checked with it.

## V7 — fine-tuning attempt

`VideoOCR-AI/archive/v7/`: `prepare_training_data.py`, `train_v7_trocr.py`, a V7 Hybrid extractor, and
a `V7DataTrainFinetune.7z` training bundle. The angle was fine-tuning **TrOCR** on lab frames.

## V8 — training-data prep

`VideoOCR-AI/archive/v8/`: just `CLAUDE.md`, `HOW_TO_USE_PREP.md`, and `prepare_training_data.py`.
Never became a pipeline.

> **Standing rule since V9: do not read or copy V7/V8 code.** They are listed here for history only.

## V9 — the clean rebuild that works

`VideoOCR-AI/v9/`. Built from scratch, from a spec, in a single Claude Code session series.
Five modules, a Gradio front-end, a vision-language model served by LM Studio. **This is the last
version that runs end to end**, and its modules are the ones copied into
`modules/`.

What V9 established, and v9.5.0 inherits:

- The four-module architecture: config, back-end (swappable engine), interfacing (orchestrator),
  validation — plus a thin front-end.
- The trust guarantees: flag-never-alter, no fabricated confidence, fail loud, explicit config.
- The independent-judge idea: a **second, different** vision-language model re-reads every frame,
  and disagreement is the only trustworthy confidence signal available.
- The output contract: `Outputs/<video_name>/{all_frames, flagged_frames, <video>.xlsx,
  settings.txt}`.

Details of the contract are in [architecture.md](architecture.md).

## V10 — specced, scaffolded, skipped

`VideoOCR-AI/archive/v10-drafts/`. The plan was a **front-end migration**: keep the V9 Python core,
replace the single Gradio GUI with swappable vanilla-static web front-ends served by a local FastAPI
bridge, add a multi-job queue, write a user manual last.

How far it got:

- `CLAUDE.md` and `changelog-and-notes/VersionNotesChangelog.md` written — a full architecture and a
  five-increment build order.
- V9 modules copied and renamed `V9*Mod.py` → `V10*Mod.py`, plus a `V10BridgeMod.py` /
  `V10Bridge.py` stub.
- Two Claude-Design-generated UI skeletons under `ui-ux-dummy-styles/` (`liquid-glass-dummy-ui`,
  populated; `window-11-dummy-ui`, empty) and an empty `ui-ux-design-styles/` with a `test-harness`.

**None of the five increments were built**, and the folder was renamed `V10_Skipped` (now `archive/v10-drafts`). It is now planned as `v10.0.0`.

**Why (from the user, 2026-09-09):** V10 had become heavily UI-centric, and that was not what he
wanted to spend effort on at the time. It was set aside rather than deleted, in case the front-end
work is worth returning to later. So `archive/v10-drafts/` is **parked, not rejected** — the architecture
was never tried and found wanting, it just was not the priority. Nothing in it is disqualified from
being picked up again.

The read-across for v9.5.0: a front-end-first version was the thing that stalled. Weigh accordingly.

Things V10 left behind that v9.5.0 can still use:

- The Liquid Glass design system (CSS tokens, a glass language, an icon set, Cascadia Mono) as a
  **visual reference only** — never imported as app code.
- The multi-job queue design (sequential processing, QUEUED/RUNNING/DONE badges, Cancel Job vs Stop
  Queue vs per-item removal), already thought through in detail.
- The known-setup-tasks list: the V9→V10 rename left fragile full-package imports and stale `V9*`
  docstrings. **Any rename in v9.5.0 will hit exactly the same two problems** — use bare imports from
  the start.

## v9.5.0 — next

Starts with the V9 modules copied verbatim into `modules/` and
this `docs/` folder. The angle is TBD; it gets recorded in `spec.md` and in
`decisions/` once decided.
