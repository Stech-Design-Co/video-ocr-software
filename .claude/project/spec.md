# v9.5.0 — Living Spec

**This file says what to build.** `rules.md` is stable framing; this is the part that moves. Edit
here to drive the work. Do not invent scope beyond what is listed.

Status: **kickoff in progress.** Scope set 2026-12-15; increments drafted in the build plan, not yet approved.

---

## Goal

Make V9 reliable and hand-off-able. Four parts, in priority order:

1. **Harden V9.** Readings as reliable, consistent and accurate as we can get them, measured
   against the ground truth in `lab-data/results/`. Includes re-evaluating the reader and judge
   models against what is current now.
2. **LM Studio no longer required.** The tool serves its own models; LM Studio stays usable as one
   OpenAI-compatible endpoint among others.
3. **Ship it as one double-click program** that runs on another person's machine (the professor
   asked for this). Portable (unzip and run) is preferred; an installer is acceptable.
4. **A test harness** that checks more than the spreadsheets: accuracy against ground truth, the
   pipeline end to end, and the UI, reliably enough for lab use. Past versions only checked the
   output sheets.

Done when: a measured accuracy baseline exists and has improved, and the packaged build runs end to
end on a machine that never had the dev setup.

## Non-goals

- No Rust rewrite. Model passes are ~93% of runtime, so the host language barely matters.
- No new front end; that is v10.0.0. The UI changes only as far as packaging forces it.
- No general model marketplace (Hugging Face links etc.). A configurable endpoint URL + API key
  may come in anyway, since a cluster-hosted model needs exactly that.
- Keep it small: this is a .5 release.

## Starting point

- `../../modules/` holds the V9 core verbatim (`V9ConfigMod`, `V9BackendMod`,
  `V9InterfacingMod`, `V9ValidationMod`, `V9FrontendMod`). It is the last fully working build.
- Whether v9.5.0 carries that core forward, rebuilds it, or replaces part of it is a **decision for the
  kickoff**, not an assumption. Record the outcome in `decisions/`.
- The behavioural contract that any carried-forward core must not regress is in
  [architecture.md](architecture.md).

## Increments (build order)

See [plans/00-v9.5.0-build-plan.md](plans/00-v9.5.0-build-plan.md) (draft) for the increments, each
with its own success criterion.

## Deferred — do NOT build now

(Desktop `.exe` packaging and making LM Studio optional moved out of this list into the goal, 2026-12-15.)

Inherited from the V10 deferred list; re-confirm each during kickoff rather than assuming it still
applies.

- A second swappable UI design (the Windows 11 look) once a first one settles.
- Possibly repackage the whole thing as a custom node / node template in ComfyUI.
- In-app cropping / display-zone selection (the user crops in a video editor beforehand).

## Open questions

- **The professor's machine is a Mac** (older Apple Silicon, too weak to run the models). A Windows
  `.exe` will not run on it. Candidate: run the models (and maybe the whole tool) on Virginia
  Tech's ARC cluster and reach it from a browser or thin client. Shape of that not yet decided.
- Does the double-click Windows build stay in scope if the professor's path is a browser?
- In-app model download/delete (models stored outside the program) — wanted; size it before
  committing to it in this version.
- Pick from model formats and runtimes once the research sweep is in.
- Thermometer physical range, for the range check. Still unsupplied — the range check stays **off**
  until real bounds exist, because placeholder bounds only generate false flags.
- Judge model choice. MiniCPM-V 4.5 works but shares a Qwen3 language backbone with the reader; see
  [lessons.md](lessons.md).
