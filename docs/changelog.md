# Changelog

What actually changed, newest first. Forward-looking scope lives in `.claude/project/spec.md`; this file is
the record of things that are done. One entry per meaningful change, dated.

---

## 2026-12-15 — Modules renamed

- `V9ConfigMod.py` → `config.py`, `V9BackendMod.py` → `engine.py`, `V9ValidationMod.py` →
  `validation.py`, `V9InterfacingMod.py` → `pipeline.py`, `V9FrontendMod.py` → `app.py`.
  Versions are git tags now, so names carry no version. Launch with `python modules/app.py`.
- "V9" dropped from the UI title, console messages and the `settings.txt` header. No behaviour change.

## 2026-12-15 — Repo reorganised: working record moved, de-identified, wording fixed

- Layout: Claude's working record moved from `docs/` to `.claude/project/` (state, queue, spec, rules,
  architecture, cut-list, risks, lessons, inventory, plans, decisions, runbooks), following the
  scaffold layout. Root `docs/` now holds only human-facing docs: `usage.md`, `changelog.md`,
  `lineage.md`. `plansDirectory` in `.claude/settings.json` now points at `./.claude/project/plans`.
  Removed `docs/data/` and `docs/move-manifest.md` (git history keeps them).
- De-identified: removed absolute paths, personal-preference notes and `VideoOCR-AI/` path prefixes
  from committed docs; `CLAUDE.md` rewritten without personal details.
- Wording: "fully offline, no API keys" became "offline by default; optional OpenAI-compatible
  endpoint with an API key", with the endpoint listed as planned for v9.5.0, not built. LM Studio is
  no longer required in v9.5.0 but stays usable as one endpoint.
- Fixed broken links, stale folder names and spec numbering; stale comment in
  `modules/V9InterfacingMod.py` corrected (comment only, no code change).
- The git tag `pre-restructure` is a safety tag from before this reorg. It does not follow the
  `v[major].[minor].[patch]` rule and is not a release.
- Module renames (dropping the `V9` prefix) are a separate, later step.

## 2026-12-08 — Repo scaffolded, folders renamed to kebab case

- Folders renamed (`V9/` is now `v9/`, `VideoResources/` is `video-resources/`, and so on). Older entries keep the old names.
- Added the repo-root scaffold and `git init`. New plans go in `.claude/project/plans/` (the 2026-12-15 reorg moved them).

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
