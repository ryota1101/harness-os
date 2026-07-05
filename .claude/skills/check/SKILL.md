---
name: check
description: Run all enabled verification gates (format, lint, typecheck, test, build) via scripts/checks.py and fix failures. Use after any code change, before /review or /ship, or when asked whether the code passes.
argument-hint: "[group (optional, e.g. test)]"
allowed-tools: "Bash(python3 scripts/checks.py *)"
---

# Check

THE verification command. scripts/checks.py runs every gate enabled in
.claude/toolchain.json and is shared verbatim with CI — they cannot drift.
The bottleneck is verification, not generation: every task ends here.

## Procedure

1. Run the gates:
   - No arguments: `python3 scripts/checks.py`
   - $ARGUMENTS names a group: `python3 scripts/checks.py --only $ARGUMENTS`
2. If checks.py reports that no gates are enabled in .claude/toolchain.json:
   do NOT claim success. Point at issue 0001 (toolchain setup) and stop —
   "no gates ran" is not "all gates passed".
3. All gates pass: report and stop (format below).
4. A gate fails: read the failing output, diagnose the root cause, fix the
   code, re-run the same command.
5. Repeat at most 3 fix cycles. Still failing after 3: STOP and report
   honestly — which gates fail, the exact error output, what you tried,
   and your best hypothesis why.

## Hard rule

Never make a gate pass by weakening it — no deleting/skipping tests, no
loosening lint rules, no lowering coverage; if a gate seems wrong, say so
and let the human decide.

This includes: no `skip`/`xfail`/`@Disabled` markers, no widening lint
ignores, no editing .claude/toolchain.json to disable a failing gate, no
deleting assertions to "fix" a test.

## Failure behavior

- scripts/checks.py itself crashes (not a gate failure): report the
  traceback verbatim; do not work around the harness.
- A fix would change behavior beyond the failing gate's scope: stop and
  ask before applying it.

## Report

Evidence, not claims: the exact command run, pass/fail per gate copied
from the output, fix cycles used (N of 3), and what each fix changed.
On partial failure, end with what still fails and why, plus any gate you
believe is wrong — flagged for the human, not silenced.
