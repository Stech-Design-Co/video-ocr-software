# V11 — Living Spec

**This file says what to build.** `CLAUDE.md` is stable framing; this is the part that moves. Edit
here to drive the work. Do not invent scope beyond what is listed.

Status: **awaiting kickoff.** The V11 angle has not been decided yet — the scaffold is in place and
the direction gets filled in below once it is settled.

---

## Goal

*(TBD — one paragraph: what V11 is for, and how you would know it worked.)*

## Non-goals

*(TBD — what V11 explicitly is not doing, so scope creep has something to bounce off.)*

## Starting point

- `../v9-imported-modules/` holds the V9 core verbatim (`V9ConfigMod`, `V9BackendMod`,
  `V9InterfacingMod`, `V9ValidationMod`, `V9FrontendMod`). It is the last fully working build.
- Whether V11 carries that core forward, rebuilds it, or replaces part of it is a **decision for the
  kickoff**, not an assumption. Record the outcome in `decisions/`.
- The behavioural contract that any carried-forward core must not regress is in
  [context/core-reference.md](context/core-reference.md).

## Increments (build order)

*(TBD — numbered, each one independently verifiable, with its own success criterion.)*

## Deferred — do NOT build now

Inherited from the V10 deferred list; re-confirm each during kickoff rather than assuming it still
applies.

- Desktop app: package as an `.exe`, portable install, launchable without a terminal or VS Code.
- Remove the LM Studio dependency — serve the models some other way.
- A second swappable UI design (the Windows 11 look) once a first one settles.
- Possibly repackage the whole thing as a custom node / node template in ComfyUI.
- In-app cropping / display-zone selection (the user crops in a video editor beforehand).

## Open questions

- Thermometer physical range, for the range check. Still unsupplied — the range check stays **off**
  until real bounds exist, because placeholder bounds only generate false flags.
- Judge model choice. MiniCPM-V 4.5 works but shares a Qwen3 language backbone with the reader; see
  [context/lessons.md](context/lessons.md).
