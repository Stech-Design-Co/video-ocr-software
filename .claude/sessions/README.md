# Sessions

Handoff bundles, so a fresh session can pick up mid-build without re-deriving everything.

One folder per handoff, named `NN-short-topic/`, holding the summary and, if generated, the
transcript. Earlier versions kept these at the project root (`v9/claude-code-session-1-handoff/`,
`v10-skipped/claude-code-v10-kickoff-handoff/`) — those are still there and still readable, and they
carry a lot of V9 build detail.

## What a handoff is for, and what it is not

A handoff captures **live state**: what is half-built, what was just decided, what the next session
should do first. It goes stale the moment the work moves on.

Durable facts do not belong here — they belong in `../context/`, which is maintained rather than
archived. If a handoff is teaching a future session something permanent, that thing is in the wrong
file. The V9 and V10 handoffs are load-bearing precisely because nothing else recorded that
material at the time; `../context/` exists so V11 does not repeat that.

Before writing a handoff, check whether the fact belongs in `../context/`, the outcome belongs in
`../CHANGELOG.md`, or the reasoning belongs in `../decisions/`. What is left over is the handoff.
