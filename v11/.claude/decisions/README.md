# Decisions

One file per decision that would otherwise get re-litigated. The point is the **reasoning**, not the
outcome — a future session that only knows "we chose X" will happily undo it.

Worth a file: architecture choices, model choices, anything where an obvious-looking alternative was
rejected for a non-obvious reason, anything the user pushed back on. Not worth a file: routine
implementation choices, anything already covered by a HARD RULE.

Name them `NNNN-short-slug.md`, numbered in order. Never edit a decision to reverse it — write a new
one that supersedes it, and add a line to the old one pointing forward. The trail of reversals is
the useful part.

## Template

```markdown
# NNNN — <the decision, as a statement>

Date: YYYY-MM-DD
Status: accepted | superseded by NNNN

## Context
What forced a choice. Constraints that were actually binding.

## Decision
What we are doing.

## Alternatives rejected
Each one, and the specific reason. This is the section that stops the decision being re-opened
six weeks from now.

## Consequences
What this costs, what it forecloses, what has to be true for it to keep making sense.
```

## Inherited decisions

These were made before V11 and still hold. They live in `../context/` rather than here, but they
are decisions and can be superseded by a file in this folder:

- **Greyscale over binarized filtering** — a cleaner image read *worse*. See `../context/lessons.md`.
- **A different model as judge, not the same model re-prompted** — a same-model judge shares the
  reader's blind spots and verifies nothing. See `../CLAUDE.md` HARD RULE 3.
- **Judge agreement as the only confidence source** — see HARD RULE 3.
- **`requests` over the `openai` SDK for the LM Studio adapter** — already installed, one POST
  needed. See `../context/core-reference.md`.
- **Range check off by default** — placeholder bounds would only manufacture false flags.
