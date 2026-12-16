# Rules — Video OCR

Stable framing for this project. This file rarely changes. **What to build lives in [spec.md](spec.md)** —
read that second, every session.

## What this project is

A pipeline that reads a **digital numeric display** out of video footage with a local
vision-language model, validates the readings, and exports one spreadsheet per video. Built for
reading a thermometer during elastocaloric / tensile tests, but nothing is hard-wired to
temperature — reading format, valid range, and the reading prompt are per-run settings. Runs fully
offline. **Accuracy and trustworthy output beat speed**; this is an offline batch tool.

`v9.0.0` is the released version and the last that fully works end to end (`v9.5.0` is next); its five modules are
copied into `../modules/` as the starting point and behavioural reference.
See [lineage.md](lineage.md) for the whole version history.

## Where things live

```
docs/
  rules.md                     # you are here: stable framing + hard rules
  spec.md                      # LIVING SPEC — what v9.5.0 is building, in build order
  changelog.md                 # dated record of what actually changed
  lineage.md                   # V1..V10 history, why V10 was skipped, what carries forward
  architecture.md              # the V9 core contract — API, schema, behaviour that must not regress
  lessons.md                   # hard-won gotchas — read before re-solving a solved problem
  inventory/                   # environment.md (machine, deps, models, ports), assets.md (videos, baselines)
  decisions/                   # one file per decision, with the reasoning (ADR style)
  plans/                       # approved implementation plans, one per increment
  runbooks/                    # repeatable procedures
modules/                       # V9 core — reference/starting point
.claude/sessions/              # session handoff bundles (git-ignored)
```

**Session start order:** this file → `spec.md` → whatever `spec.md` points at. Reach for
`inventory/` when you need a fact, `runbooks/` when you need to do a thing, `lessons.md` before you
debug something that smells familiar.

## HARD RULES (non-negotiable)

Carried forward and renumbered. Each one encodes a real defect from an earlier version. Violating
any of these is a bug, not a judgement call.

1. **Plan before building.** Propose architecture and plan, get approval, then build incrementally —
   one module or increment at a time.
2. **Never silently alter a reading.** Validation *flags* for human review. It never corrects,
   smooths, interpolates, averages, or deletes a reading. `raw_reading` and `judge_reading` are
   stored verbatim. A statistical outlier may be real material behaviour — the human decides.
3. **Never fabricate a signal.** Confidence comes only from a genuinely independent source (the
   judge's agreement). The reading model never self-reports confidence. No independent source → the
   value is `N/A`, not a guess.
4. **Fail fast and loud.** Misconfiguration, unreachable model or server, malformed input → clear
   error, stop. No silent skips, no partial run dressed up as complete, no placeholder output.
5. **Explicit over inferred.** Never infer identity, configuration, or behaviour from a filename or
   an implicit default. Every setting that affects a run is visible and adjustable.
6. **Stateless per frame.** Each frame is an independent inference from a fresh context. No
   conversation history, no prior frames or readings carried between requests.
7. **Respect module boundaries.** The back-end is swappable behind the engine interface. Front-ends
   are thin over the core and hold no pipeline logic. Modules talk only through defined interfaces.
8. **Deterministic reads.** Greedy decoding (`top_k = 1`, `temperature ≈ 0`) so a given frame reads
   the same way every time.
9. **Stay in scope.** Build what `spec.md` lists. Do not build deferred features.
10. **One core, identical behaviour everywhere.** Every front-end calls the same core, so a frame
    reads and validates identically no matter which UI ran it. A UI must never change results.
11. **Reference material is reference only.** Design skeletons, dummy UIs, and `modules/`
    are read for shape and behaviour. Nothing gets shipped by being copied in without a decision.

## Working agreements

- **Plan mode + approval.** Present the plan, get it approved, then build. Do not auto-apply large
  changes.
- **Ask, don't infer.** Surface assumptions explicitly. When a detail is missing, ask.
- **Plain-text questions, one at a time.** The user does not want the AskUserQuestion popup —
  ask inline, in prose.
- **Grilling is welcome.** The user often invokes `/grill-me` before approving a plan; expect the
  design to be stress-tested and answer directly.
- **Ask before installing anything.** Every `pip install` needs explicit per-install approval.
- **Git.** The repo root is `VideoOCR-AI/`. Commit only when asked. Still record changes in `changelog.md`.
- **Do not read or copy V7/V8 code.** Standing rule from V9 onward.
