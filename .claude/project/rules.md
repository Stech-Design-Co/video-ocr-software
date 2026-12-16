# Rules — Video OCR

Stable framing for this project. This file rarely changes. Session start order is in `CLAUDE.md`:
`state.md` first. **What to build lives in [spec.md](spec.md).**

## What this project is

A pipeline that reads a **digital numeric display** out of video footage with a local
vision-language model, validates the readings, and exports one spreadsheet per video. Built for
reading a thermometer during elastocaloric / tensile tests, but nothing is hard-wired to
temperature — reading format, valid range, and the reading prompt are per-run settings. Offline by
default; an optional OpenAI-compatible endpoint with an API key is planned for v9.5.0 (not built yet). **Accuracy and trustworthy output beat speed**; this is an offline batch tool.

`v9.0.0` is the released version and the last that fully works end to end (`v9.5.0` is next). Its
code is in `../../modules/`, and v9.5.0 builds on it there; tag `v9.0.0` keeps the original.
See [lineage.md](../../docs/lineage.md) for the whole version history.

## Where things live

See `CLAUDE.md` for the layout and the session start order. Reach for
`inventory/` when you need a fact, `runbooks/` when you need to do a thing, `lessons.md` before you
debug something that smells familiar.

## Principles and why

CLAUDE.md states them; this is the reasoning, so edge cases can be judged rather than looked up.

- **Readings are evidence.** A statistical outlier may be real material behaviour, so validation
  flags for a human and never corrects, smooths, interpolates or deletes. `raw_reading` and
  `judge_reading` are stored verbatim.
- **Confidence must be measured.** A model asked how sure it is produces a plausible number, not a
  measurement. Sources: token probabilities of the emitted digits, and agreement with a judge from
  a different model lineage. No measured source means `N/A`.
- **Reproducible reads.** Greedy decoding with a fixed seed, and each frame read from a fresh context
  with no earlier frames, so a re-run can be compared to the last one.
- **Fail loudly.** A run that hides a failure is worse than one that stops. Retry transient request
  errors a few times, then stop with a clear message; never dress a partial run up as complete.
- **One core.** Every UI calls the same pipeline, so a UI can never change results, and the model
  engine is swappable behind one interface.

Once increment 1 lands, the checkable parts of these (verbatim storage, same frame same reading, UI
does not change results) are enforced by tests, not by this file.

Record user-visible changes in `docs/changelog.md`.
