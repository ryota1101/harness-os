---
id: 0015
title: issue.py: lock frontmatter transitions against concurrent agents (or stop advertising parallel use)
status: open
priority: P3
labels: [harness]
depends: []
spec: 
assignee:
created: 2026-07-05
closed:
---

## Goal

issue.py: lock frontmatter transitions against concurrent agents (or stop advertising parallel use)

## Context

From the 2026-07-05 external review (point 8): `set_frontmatter_field` is
read-modify-write with no locking, so two agents claiming the same issue
simultaneously can both "win". Deferred (not fixed inline) because solo/serial
use — the current reality — cannot hit it, and README now states the limit
honestly instead of overselling parallel use. Fix when parallel agents become
real: an O_EXCL lockfile next to the issue (or claim-via-rename) is enough;
no daemon, no sqlite.

## Acceptance Criteria

- [ ] Two concurrent `claim` calls on the same issue: exactly one succeeds,
      the loser exits non-zero with a clear message. Demonstrated by a test
      that races two subprocesses.
- [ ] Lock acquisition failure (stale lockfile) has a documented recovery path.

## Notes

(Append progress notes, decisions, and dead ends here while working. Newest last.)
