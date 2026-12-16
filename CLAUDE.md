# CLAUDE.md

Reads digital numeric displays from video with a vision-language model, flags doubtful readings,
exports one spreadsheet per video. Offline by default; any OpenAI-compatible endpoint optional.

Working record: `.claude/project/`, start at `state.md`; read `lessons.md` before debugging anything
that feels familiar. Human docs: `docs/`. Code: `modules/`. When something is decided, record it
there in the same change.

## Verify
`python -m unittest discover -s tests` (stdlib, no installs), then `python modules/scorer.py`
for accuracy against `lab-data/validated/`. A change is done when it passes.

## Principles
- Readings are evidence. Flag doubtful ones; never correct, smooth or drop them.
- Confidence must be measured (token probabilities, an independent judge), never self-reported.
- Same frame, same model, same machine: same reading.

## Limits
- `lab-data/` is git-ignored, so there is no undo. Moves need a before/after count and checksum
  check; deletes and overwrites need the user's OK. Never commit it.
- Public repo: no absolute paths, personal names or measured readings in committed files.
- Versions are git tags `vX.Y.Z[-alpha|-beta]`; commits use the GitHub noreply address.
