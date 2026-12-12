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

## Phase 2 (local only, done 2026-12-12)

| Old path | New path |
|---|---|
| `v7/` | `archive/v7/` |
| `v8/` | `archive/v8/` |
| `legacy-v1-to-v6/` | `archive/legacy-v1-to-v6/` |
| `v10-skipped/` | `archive/v10-drafts/` |
| `RepoRoot-README.md` | `archive/RepoRoot-README.md` |
| `v9/claude-code-session-1-handoff/` | `.claude/sessions/claude-code-session-1-handoff/` |
| `v9/changelog-and-notes/` | `archive/v9-notes/changelog-and-notes/` |
| `v9/.claude/CLAUDE.md` | `archive/v9-notes/CLAUDE.md` |
| `v9/outputs/` | `lab-data/outputs/` |

Deleted after a hash re-check against `modules/` and the `v9.0.0` tag: `v9/V9Modules.zip`, the `__pycache__` folders and the duplicate `v9-imported-modules/` copy. The empty `v9/` and `v11/` folders were removed. Those files were byte-identical to `modules/`, so nothing is lost.

To undo Phase 2, run from the repo root (recreate `v9/.claude/` first):

```
mv archive/v7 v7
mv archive/v8 v8
mv archive/legacy-v1-to-v6 legacy-v1-to-v6
mv archive/v10-drafts v10-skipped
mv archive/RepoRoot-README.md RepoRoot-README.md
mv .claude/sessions/claude-code-session-1-handoff v9/claude-code-session-1-handoff
mv archive/v9-notes/changelog-and-notes v9/changelog-and-notes
mv archive/v9-notes/CLAUDE.md v9/.claude/CLAUDE.md
mv lab-data/outputs v9/outputs
```

## Phase 3 (local only, done 2026-12-12)

File counts matched before and after (7247, 16156 and 24 files).

| Old path | New path |
|---|---|
| `video-resources/` | `lab-data/video-resources/` |
| `results/` | `lab-data/results/` |
| `img-7471-v6-hybrid-debug/` | `lab-data/debug-frames/` |

To undo Phase 3, run from the repo root:

```
mv lab-data/video-resources video-resources
mv lab-data/results results
mv lab-data/debug-frames img-7471-v6-hybrid-debug
```
