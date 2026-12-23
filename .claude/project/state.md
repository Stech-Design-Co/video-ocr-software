# State

What is decided and what is open. Read first. How it is built: `architecture.md`. What's next: `queue.md`. Older detail is
in git history (this file was shortened after v10.0.0).

## Now
- v10.0.0 released 2026-12-22, marked Latest: WinUI 3 window (`app/`) on the Python engine (`modules/`, `host.py`). The
  owner tried it first. v9.5.9 stays a pre-release: it was a step on the way.
- The Gradio page was removed from `main` after the release.
- Build: `python tools/build_app.py OUT` (a new folder). Engine tests: `python -m unittest discover -s tests`. Window tests:
  build `app/VideoOCR.App` in Release, then `dotnet test` in `app/VideoOCR.Tests` (drives the real window on fake models).
  Mouse and keyboard tests only with `VIDEOOCR_HANDS=1`; `VIDEOOCR_APP=folder` tests a packed app; `VIDEOOCR_HOME=folder`
  gives a test copy its own settings and logs.

## Decided: models and readings
- Reader Qwen3.5-9B (default) or Qwen3-VL-8B, second opinion GLM-4.6V-Flash. They must come from different lineages.
- The second opinion reads every frame, not only flagged ones: its disagreements flag frames that look fine alone.
- Confidence is the lowest token probability of the reading. Cutoff 0.9 for qwen3.5 only; the other two report about 1.0
  even when wrong, so only the second opinion covers them.
- Greedy, fixed seed, one server slot, fresh context per frame. A speed-up is kept only if confidence stays bit-identical.
- Grammar on llama-server, JSON schema elsewhere. Forcing `NN.N` while decoding was rejected: it would hide dropped decimals
  that are flagged today.
- `24.50` becomes 24.5 and is flagged `trailing_zero`; `- 24.5` keeps its sign only if negatives are allowed, else it is
  flagged; `24.` is flagged. Review shows the reading's own text, so "24.0" does not become 24.
- Default filter is none and frame size 1024 px. 768 px is an option only: one new miss was not flagged there.
- Clean-video bench: all three models about 63% exact and 88% within 1 s, agreeing with each other on 99.3% of frames. The
  misses are timing of the reference, not misreads.
- Weights live in GPU memory only, on the NVIDIA card. The server stops when a scan ends, so an idle app holds none.
- LM Studio and hosted endpoints stay possible per run, with an optional API key. Sending frames to Claude during
  development is fine.
- Considered, not built: Claude Haiku as a cloud reader. No token probabilities, no repeatable reads, frames leave the machine.

## Decided: project
- `lab-data` may be reorganized with a count and checksum check; deletes need the owner's OK. `archive/` stays local.
- "Quality control" includes code and window tests, not only accuracy.

## Open
- License: not decided. No license file until the owner says so.
- The professor's machine is an older Apple Silicon Mac: it can't run the models or a Windows app. A campus cluster is a
  possible host (`inventory/arc.md`). Their samples have no reference values, so accuracy there is judged by confidence,
  agreement and the shape of the series.
- Thermometer limits for the range check are not supplied, so it stays off by default.
- Review below about 1000 px wide cuts off the hint and enlarged frame. A minimum width would stop half-screen snapping on
  a 1920 px screen. Owner's call.
