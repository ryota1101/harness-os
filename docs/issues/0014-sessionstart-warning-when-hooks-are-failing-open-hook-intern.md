---
id: 0014
title: SessionStart warning when hooks are failing open (hook_internal_error in recent logs)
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

SessionStart warning when hooks are failing open (hook_internal_error in recent logs)

## Context

From the 2026-07-05 external review (point 8): all hooks fail open, so a
pre_tool_guard that dies on a syntax error silently removes every protection —
the only trace is one hook_internal_error line in hooks.jsonl that nobody
reads. Cheap fix with real effect: surface it at session start.

## Acceptance Criteria

- [x] SessionStart context leads with a "Hook health" warning (count + latest
      record) when hook_internal_error appears in recent hook logs (current +
      rotated generation, bounded tail).
- [x] No warning section when logs are healthy. Fixture-tested both ways.

## Notes

- 2026-07-06 — Done: hook_health_warning() in session_context.py, first section
  of the injected context so it cannot be missed. Scans the last 400 lines of
  hooks.jsonl and hooks.jsonl.1. 2 fixture tests (first coverage for
  session_context.py). All 4 gates pass.
