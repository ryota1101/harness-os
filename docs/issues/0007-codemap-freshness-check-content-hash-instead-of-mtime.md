---
id: 0007
title: codemap freshness check: content hash instead of mtime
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

codemap freshness check: content hash instead of mtime

## Context

Found in the 2026-07-05 harness audit. `codemap.py --check` compares source file
mtimes against docs/codemap.json's mtime (codemap.py:152, with a 60s fudge
factor). git checkout/clone sets mtimes to checkout time, not commit time, so CI
and fresh clones get false STALE (or false fresh) verdicts — which is why the CI
step runs with continue-on-error. Hashing the tracked source contents (or the
codemap's own serialized content) would make the check deterministic and let CI
enforce it.

## Acceptance Criteria

- [ ] `--check` verdict is independent of file mtimes (verified by `touch`-ing a source file without changing content — must stay fresh — and by editing content — must go stale).
- [ ] CI can run `codemap.py --check` without continue-on-error.
- [ ] SessionStart freshness line uses the same mechanism.

## Notes

(Append progress notes, decisions, and dead ends here while working. Newest last.)
