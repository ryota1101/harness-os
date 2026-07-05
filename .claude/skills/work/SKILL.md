---
name: work
description: Execute exactly one task with TDD — claim the issue, write the failing test first, implement minimally, run checks, update the issue with evidence. Use when asked to work the next task, pick up an issue, or continue an approved spec.
argument-hint: "[issue-id | feature-name]"
allowed-tools: Bash(python3 scripts/issue.py *), Bash(python3 scripts/checks.py *)
---

# /work — one task, test-first, evidence out

## Pick the task

1. $ARGUMENTS is an issue id -> `python3 scripts/issue.py show <id>`.
2. $ARGUMENTS names a spec -> next unchecked task in docs/specs/<feature-kebab>/tasks.md
   (the spec must be approved; stop otherwise).
3. No arguments -> top of `python3 scripts/issue.py ready`. Empty queue -> report
   "no ready tasks" and stop.
4. Claim it: `python3 scripts/issue.py claim <id>`.
5. Re-read the issue's acceptance criteria and the linked spec (frontmatter `spec:`)
   before touching code. If criteria are ambiguous, ask now, not after implementing.

## TDD loop

6. Write the failing test FIRST. Run it and show it fail — paste the output. A test
   that never failed proves nothing.
7. Implement the minimum that makes it pass. Run it; paste the passing output.
8. Refactor with tests green.
9. `python3 scripts/checks.py` — must exit 0. Paste the tail of the output.

## Close out

10. Append a dated entry to the issue's "## Notes" section (what changed, how it was
    verified) and tick the acceptance checkboxes that now pass.
11. `python3 scripts/issue.py status <id> review` — or `close <id>` only when the
    pasted check output trivially verifies every criterion.
12. ONE task per invocation. Stop here. Do not pick up the next ready task.

## Rules

- No out-of-scope edits. Unrelated bug or improvement spotted ->
  `python3 scripts/issue.py new "..."` and stay on task.
- Never weaken a gate to make it pass: no skipping or xfailing tests, no loosening
  lint rules, no editing .claude/toolchain.json to dodge a failure.
- Blocked twice on the same error: stop, `python3 scripts/issue.py status <id> blocked`,
  record the error in Notes, and ask the human. Do not thrash.

## Report

Issue id and new status, the fail-then-pass test output, and the checks.py result.
Evidence, not claims — if there is no command output, the task is not done.
