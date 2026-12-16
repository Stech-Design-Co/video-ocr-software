# Sessions

Handoff bundles, so a fresh session can pick up mid-build without re-deriving everything.

One folder per handoff, with a short descriptive name, holding the summary and, if generated, the
transcript. Earlier handoffs are `claude-code-session-1-handoff/` (in this folder) and
`archive/v10-drafts/claude-code-v10-kickoff-handoff/`; both are still readable and carry a lot of V9
build detail.

## What a handoff is for, and what it is not

A handoff captures **live state**: what is half-built, what was just decided, what the next session
should do first. It goes stale the moment the work moves on.

Durable facts do not belong here — they belong in `.claude/project/`, which is maintained rather than
archived. If a handoff is teaching a future session something permanent, that thing is in the wrong
file. The V9 and V10 handoffs are load-bearing precisely because nothing else recorded that
material at the time; `.claude/project/` exists so v9.5.0 does not repeat that.

Before writing a handoff, check whether the fact belongs in `.claude/project/`, the outcome belongs in
`docs/changelog.md`, or the reasoning belongs in `.claude/project/decisions/`. What is left over is the handoff.
