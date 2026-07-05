---
id: 0006
title: issue.py lint: detect dangling deps, dependency cycles, duplicate ids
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

issue.py lint: detect dangling deps, dependency cycles, duplicate ids

## Context

Found in the 2026-07-05 harness audit. `ready_issues()` in scripts/issue.py treats
any dependency id that matches no issue as "not done", so an issue with a typo'd
or deleted dep (e.g. `depends: [9999]`) silently never appears in `ready` — no
warning anywhere. Dependency cycles likewise deadlock silently, and a duplicate
`id:` in frontmatter makes `find()` return whichever file sorts first.

## Acceptance Criteria

- [ ] `python3 scripts/issue.py lint` exists and exits non-zero on: a dep referencing no existing issue, a dependency cycle, a duplicate id.
- [ ] `ready`/`brief` warn (stderr) when an open issue is blocked only by unknown deps.
- [ ] Fixture test or demonstrated run covering each failure mode.

## Notes

(Append progress notes, decisions, and dead ends here while working. Newest last.)
