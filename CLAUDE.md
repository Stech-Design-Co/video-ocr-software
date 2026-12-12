# CLAUDE.md

An offline Python tool that reads digital numeric displays from video with a local vision-language model, validates the readings and exports one spreadsheet per video.

## Where things are

`docs/` holds the usage guide and the project's working record (decisions, plans, measurements). It is committed so every session sees it. `.claude/` is for AI-facing files only.

- `docs/state.md`: what is decided and what is open. Read it first.
- `docs/queue.md`: what's next, in order.
- `docs/spec.md`: living spec for the next version, `v9.5.0`. Older text in `docs/` still calls this work "V11".
- `docs/rules.md`: hard rules and working agreements. `docs/architecture.md`: the V9 core contract.
- `docs/cut-list.md`, `docs/risks.md`, `docs/lessons.md`, `docs/changelog.md`, `docs/lineage.md`.
- `docs/inventory/`: environment and test-asset facts. `docs/decisions/`, `docs/runbooks/`, `docs/data/`.
- `docs/plans/`: build plans. **All plan files go here, never `~/.claude/plans/`.**
- `docs/usage.md`: how to run the tool.
- `modules/`: the code (currently V9, tag `v9.0.0`).
- `design/`: UI wireframes and mockups.
- `.claude/sessions/`: session handoffs (git-ignored, they can hold local paths).
- `archive/`: local-only history (v7, v8, legacy scripts, V10 drafts, V9 notes), git-ignored. Old versions get no tags for now.
- `lab-data/`: `video-resources/` (source footage), `results/` (ground truth), `outputs/` (past V9 runs), `debug-frames/`. All git-ignored.

When something is decided, update the matching doc in the same change. Don't leave decisions only in chat or commit messages.

## Versioning
Versions are git tags: `v[major].[minor].[patch]`, optional `-alpha` or `-beta` suffix for unfinished work. Status (current, deprecated, unconfirmed) goes in release notes, not tag names. Planned: `v9.5.0`, then `v10.0.0` (front-end migration). Commit email is the GitHub noreply address; check it before the first commit in a new clone.

## Build and verify
TBD (the goal of `v9.5.0` is not decided yet).

## Safety when testing
- Never edit or delete anything in `lab-data/video-resources/` or `lab-data/results/`. Never commit lab data.
- Nothing in `docs/` may contain absolute paths or measured readings. Video file names are fine. The repo is public.
- Past version folders are reference only. Do not read or copy V7/V8 code.
