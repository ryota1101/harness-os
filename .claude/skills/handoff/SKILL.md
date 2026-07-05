---
name: handoff
description: Write or boot the session handoff at .claude/handoff/latest.md. Use "write" before ending a session, before compaction, or when stopping mid-task; use "boot" when resuming a session, continuing where a previous session left off, or asked "pick up where we left off".
argument-hint: "[write|boot]"
---

Mode comes from `$ARGUMENTS`: `write` or `boot`. If absent, infer: ending or
pausing work means write; starting or resuming means boot. State which mode
you chose.

## write

1. Capture git ground truth: `git branch --show-current`,
   `git rev-parse HEAD`, `git status --short`.
2. Write `.claude/handoff/latest.md` (gitignored — may contain in-flight
   detail that never lands in history) with exactly these sections:

   ```
   # Handoff
   timestamp: <ISO 8601, local time>
   branch: <branch>
   head: <full sha>

   ## Goal
   ## State of work
   (done / in-flight / untouched — per task or file)
   ## Tried and failed
   (each failed approach AND why it failed — save the next session the retry)
   ## Decisions made
   (with one-line rationale; anything ADR-worthy: say so)
   ## Next steps
   (exact, ordered, runnable — commands and file paths, not vibes)
   ## Warnings
   (uncommitted changes, flaky tests, half-applied migrations, sharp edges)
   ```

3. Be specific: "fix the parser" is useless; "make `parse_row` handle quoted
   commas — failing test: `python3 scripts/checks.py --only test`" survives a
   context wipe.
4. Failure behavior: if `.claude/handoff/` does not exist, create it. If git
   commands fail, write the handoff anyway and note the gap under Warnings.

## boot

1. Read `.claude/handoff/latest.md`. If missing or empty: say so, fall back to
   the SessionStart context and `docs/STATUS.md`, and stop — do not invent a
   prior state.
2. Verify the recorded branch and HEAD against actual
   `git branch --show-current` and `git rev-parse HEAD`.
   - Match: proceed.
   - Divergence: flag the handoff as STALE, report both recorded and actual
     values, and trust git over the doc. Inspect `git log` between the two
     SHAs to learn what happened since; treat handoff "Next steps" as
     suggestions to re-validate, not instructions.
3. Summarize for the user: goal, where work stands, what NOT to retry (from
   "Tried and failed"), and the first next step.
4. Continue with that next step only after the summary — if the handoff and
   reality conflict on what to do, ask the user.

## Report

write: show the file path and the `## Next steps` section verbatim as proof
the handoff is actionable. boot: show recorded vs actual branch/sha and the
verdict (current or stale) before any summary.
