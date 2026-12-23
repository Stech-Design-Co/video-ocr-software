# Version lineage

How the tool got here, oldest first. Folders under `archive/` are kept locally and are not in this repository.

## V1 to V6: classic OCR

`archive/legacy-v1-to-v6/`. Single scripts built around conventional OCR with heavy preprocessing, in CPU, GPU and
hybrid variants. V6 Hybrid was the workhorse: most of the hand-checked reference spreadsheets were produced or checked
with it.

## V7 and V8: fine-tuning attempts

`archive/v7/` and `archive/v8/`. V7 tried fine-tuning TrOCR on lab frames. V8 only got as far as preparing training data.

## v9.0.0: the rebuild that worked

Written from scratch around a vision-language model served by LM Studio, with a Gradio page. It set the rules every
later version keeps:

- Flag a doubtful reading, never change it. Measured confidence only. Stop loudly on errors. Explicit settings.
- A second, different model reads every frame as a check on the first.
- One folder per video, with the spreadsheet, the frames and the settings used.

## The first V10: set aside

`archive/v10-drafts/`. A plan for swappable web front ends on the V9 core. None of it was built: it had become mostly
about the interface, which was not the priority then. It shares only its number with today's v10.

## v9.5.0 to v9.5.9: one app, local models

Same core, no LM Studio needed: the app ships its own model runner (llama.cpp) and downloads its models. Later versions
gave it its own window (v9.5.5), halved the download (v9.5.6), and made scans faster and moved the running scan out of the
page's code (v9.5.9, a pre-release and the step towards v10).

## v10.0.0: a native Windows app

A WinUI 3 window (C#, `app/`) on the v9.5.9 reading engine (Python, `modules/`). The window starts the engine and the two
exchange one JSON message per line. The old Gradio page was removed right after this release.

What changed in each version is in the [changelog](changelog.md).
