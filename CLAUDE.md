# CLAUDE.md

Reads digital numeric displays from video with a vision-language model, flags doubtful readings,
exports one spreadsheet per video. Offline by default; any OpenAI-compatible endpoint optional.

Working record: `.claude/project/`, start at `state.md`; read `lessons.md` before debugging anything
that feels familiar. Human docs: `docs/`. Code: `modules/`. When something is decided, record it
there in the same change.

## Verify
`python -m unittest discover -s tests` (stdlib, no installs), then `python tools/scorer.py`
for accuracy against `lab-data-archive/validated/`. A change is done when it passes.

## Principles
- Readings are evidence. Flag doubtful ones; never correct, smooth or drop them.
- Confidence must be measured (token probabilities, an independent judge), never self-reported.
- Same frame, same model, same machine: same reading.

## Limits
- Data folders never go to git: `lab-data/`, `lab-data-archive/` (any `lab-data*`), `archive/`,
  `models/`, `runtime/`, `build/`, `dist/`. They are git-ignored, so there is no undo: moves need a
  before/after count and checksum check; deletes and overwrites need the user's OK. Never `git add -f`
  them. Local hooks (`.git/hooks/pre-commit`, `pre-push`) refuse data paths and data file types
  (video, xlsx/csv, images, jsonl, model weights); a fresh clone does not have them.
- Public repo: no absolute paths, personal names or measured readings in committed files.
- Auto-push is on: push finished work without asking, after checking what the push contains, older
  unpushed commits included. Hold it and say so if anything is unrelated or private.
- No lab data in any push.
- Ask before merging, deleting or pruning branches, and before tags and releases.
- Versions are git tags `vX.Y.Z[-alpha|-beta]`; commits use the GitHub noreply address.
