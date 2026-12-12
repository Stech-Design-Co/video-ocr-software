# CLAUDE.md

An offline Python tool that reads digital numeric displays from video with a local vision-language model, validates the readings and exports one spreadsheet per video.

## Where things are

`.claude/project/` is the project's working record (Claude's memory of decisions, plans and measurements, committed so every session sees it). `docs/` is reader-facing documentation (`docs/usage.md`).

- `.claude/project/state.md`: what is decided and what is open. Read it first.
- `.claude/project/queue.md`: what's next, in order.
- `.claude/project/architecture.md`: how it's built. `rules.md`: project rules. `cut-list.md`: what was dropped. `risks.md`: known risks.
- `.claude/project/inventory/`: environment facts.
- `.claude/project/plans/`: build plans. **All plan files go here, never `~/.claude/plans/`.**
- `project-data/`: research behind the decisions.
- `design/`: UI wireframes and mockups.
- `modules/`: the code (currently V9, tag `v9.0.0`).
- `v11/.claude/`: planning docs for the next version, now planned as `v9.5.0` (the folder keeps its old name for now). Its `CLAUDE.md`, `SPEC.md` and `CHANGELOG.md` are authoritative for that work.
- `v9/`, `v10-skipped/`, `v8/`, `v7/`, `legacy-v1-to-v6/`: local-only history, git-ignored. Old versions get no tags for now.
- `video-resources/`, `results/`: source footage and ground truth. Not in git. Never commit lab data.

## Versioning
Versions are git tags: `v[major].[minor].[patch]`, optional `-alpha` or `-beta` suffix for unfinished work. Status (current, deprecated, unconfirmed) goes in release notes, not in tag names. Commit email is the GitHub noreply address; check it before the first commit in a new clone.

When something is decided, update the matching doc in the same change. Don't leave decisions only in chat or commit messages.

## Build and verify
TBD (V11's goal is not decided yet).

## Safety when testing
- Never edit or delete anything in `video-resources/` or `results/`.
- Past version folders are reference only. Do not read or copy V7/V8 code.
