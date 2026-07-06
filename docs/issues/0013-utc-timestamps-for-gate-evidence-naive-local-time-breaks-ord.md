---
id: 0013
title: UTC timestamps for gate evidence (naive local time breaks ordering across tz/DST)
status: done
priority: P2
labels: [harness]
depends: []
spec: 
assignee:
created: 2026-07-05
closed: 2026-07-06
---

## Goal

UTC timestamps for gate evidence (naive local time breaks ordering across tz/DST)

## Context

From the 2026-07-05 external review (point 8): gate evidence timestamps were
naive `datetime.now()` compared as strings — a DST rollback (or tz change)
could reverse ordering by up to an hour, letting a stale checks run satisfy
the Stop gate.

## Acceptance Criteria

- [x] All evidence writers (_lib.append_jsonl, checks.py write_state) emit
      aware UTC timestamps.
- [x] stop_gate orders by PARSED datetime, treating legacy naive records as
      local time — old and new formats stay comparable during transition.
- [x] Fixture tests cover mixed naive/UTC ordering both directions and an
      unparseable checks timestamp (blocks — no valid evidence).

## Notes

- 2026-07-06 — Done. parse_ts() in stop_gate normalizes naive → local → aware;
  last-edit selection and the checks comparison both use parsed datetimes.
  codemap generated_at switched to UTC too (display-only, consistency).
  Evidence: 3 new tests; all 4 gates pass; last-checks.json now records
  e.g. 2026-07-06T12:34:47.455791+00:00.
