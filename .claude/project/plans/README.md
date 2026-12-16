# Plans

Implementation plans, one per increment. HARD RULE 1 says plan and get approval before
building; this is where the plan goes so the next session can see what was agreed rather
than reconstructing it. A plan not yet approved is marked **draft** at the top of its file.

Name them `NN-increment-slug.md`, matching the increments in the build plan.

Drafts are allowed here while they await approval; mark them "draft" at the top and remove the mark when approved.

## What a plan holds

- **Goal** — what this increment delivers, in one or two sentences.
- **Success criterion** — the check that says it is done. Concrete enough to run: a command, a
  comparison, an observable behaviour. "Make it work" is not a criterion.
- **Steps** — each with its own verification, in the shape `step -> verify:`.
- **Out of scope** — what this increment deliberately does not touch.
- **Open questions** — anything that needs an answer before or during the build.

Mark a plan done at the top when its increment ships, and add the outcome to `../../../docs/changelog.md`.
Leave the plan file in place: a completed plan is the record of what was actually agreed.
