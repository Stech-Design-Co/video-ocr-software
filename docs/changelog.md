# V11 Changelog

What actually changed, newest first. Forward-looking scope lives in [SPEC.md](SPEC.md); this file is
the record of things that are done. One entry per meaningful change, dated.

---

## 2026-12-08 — Repo scaffolded, folders renamed to kebab case

- Folders renamed (`V9/` is now `v9/`, `VideoResources/` is `video-resources/`, and so on). Older entries keep the old names.
- Added the repo-root scaffold and `git init`. New plans go in `.claude/project/plans/`.

## 2026-09-09 — Workspace initialized

- Created the `.claude/` working directory: framing (`CLAUDE.md`), living spec (`SPEC.md`), this
  changelog, plus `context/`, `decisions/`, `plans/`, `runbooks/`, and `sessions/`.
- Surveyed the whole project lineage (V1–V6 experiments, V7/V8, V9, the skipped V10) and wrote it
  down in `context/lineage.md`.
- Captured the V9 core behavioural contract in `context/core-reference.md`, the machine and model
  setup in `context/environment.md`, test assets and timing baselines in `context/assets.md`, and
  the accumulated gotchas in `context/lessons.md`.
- Wrote three runbooks: running the pipeline, verifying a change headlessly, and checking accuracy
  against ground truth.
- No code written. `v9-imported-modules/` is untouched and byte-identical to `V9/Modules/`.
