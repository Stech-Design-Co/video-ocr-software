# Plans

Approved implementation plans, one per increment. HARD RULE 1 says plan and get approval before
building; this is where the approved plan goes so the next session can see what was agreed rather
than reconstructing it.

Name them `NN-increment-slug.md`, matching the increment numbers in `../SPEC.md`.

A plan is worth writing down when it survived approval. Draft thinking does not belong here.

## What a plan holds

- **Goal** — what this increment delivers, in one or two sentences.
- **Success criterion** — the check that says it is done. Concrete enough to run: a command, a
  comparison, an observable behaviour. "Make it work" is not a criterion.
- **Steps** — each with its own verification, in the shape `step -> verify:`.
- **Out of scope** — what this increment deliberately does not touch.
- **Open questions** — anything that needs an answer before or during the build.

Mark a plan done at the top when its increment ships, and add the outcome to `../CHANGELOG.md`.
Leave the plan file in place: a completed plan is the record of what was actually agreed.

New plans go in `../../../.claude/project/plans/` (repo root).
