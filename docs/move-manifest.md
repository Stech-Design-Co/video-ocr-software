# Move manifest

Every path that moved, so any step can be undone. Relative paths only. `git revert <commit>` undoes the tracked moves; the local-only moves below are undone by running them backwards.

## Phase 1 (tracked, in git history)

Old path -> new path, from `git diff -M --name-status`:

- `.claude/project/architecture.md` removed (placeholder replaced by the moved file)
- `.claude/project/plans/README.md` removed (placeholder replaced by the moved file)
- `.claude/project/rules.md` removed (placeholder replaced by the moved file)
- `v11/.claude/sessions/README.md` -> `.claude/sessions/README.md`
- `v11/.claude/context/core-reference.md` -> `docs/architecture.md`
- `v11/.claude/CHANGELOG.md` -> `docs/changelog.md`
- `.claude/project/cut-list.md` -> `docs/cut-list.md`
- `project-data/README.md` -> `docs/data/README.md`
- `v11/.claude/decisions/README.md` -> `docs/decisions/README.md`
- `.claude/project/inventory/README.md` -> `docs/inventory/README.md`
- `v11/.claude/context/assets.md` -> `docs/inventory/assets.md`
- `v11/.claude/context/environment.md` -> `docs/inventory/environment.md`
- `v11/.claude/context/lessons.md` -> `docs/lessons.md`
- `v11/.claude/context/lineage.md` -> `docs/lineage.md`
- `v11/.claude/plans/README.md` -> `docs/plans/README.md`
- `.claude/project/queue.md` -> `docs/queue.md`
- `.claude/project/risks.md` -> `docs/risks.md`
- `v11/.claude/CLAUDE.md` -> `docs/rules.md`
- `v11/.claude/runbooks/accuracy-check.md` -> `docs/runbooks/accuracy-check.md`
- `v11/.claude/runbooks/run-the-pipeline.md` -> `docs/runbooks/run-the-pipeline.md`
- `v11/.claude/runbooks/verify-headless.md` -> `docs/runbooks/verify-headless.md`
- `v11/.claude/SPEC.md` -> `docs/spec.md`
- `.claude/project/state.md` -> `docs/state.md`

## Phase 2 (local only, not done yet)

| Old path | New path |
|---|---|
| `v7/`, `v8/`, `legacy-v1-to-v6/` | `archive/` |
| `v10-skipped/` | `archive/v10-drafts/` |
| `RepoRoot-README.md` | `archive/` |
| `v9/claude-code-session-1-handoff/` | `.claude/sessions/` |
| `v9/changelog-and-notes/`, `v9/.claude/CLAUDE.md` | `archive/v9-notes/` |
| `v9/outputs/` | `lab-data/outputs/` |

## Phase 3 (optional, not done)

`video-resources/`, `results/`, `img-7471-v6-hybrid-debug/` -> `lab-data/`.
