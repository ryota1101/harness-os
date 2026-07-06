---
id: 0012
title: Parity test: settings.json Read denies must stay in sync with PROTECTED_READ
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

Parity test: settings.json Read denies must stay in sync with PROTECTED_READ

## Context

From the 2026-07-05 external review (point 5): secret-read protection is defined
twice — permissions.deny Read(...) in settings.json and PROTECTED_READ regexes
in pre_tool_guard.py — with only a comment promising they stay in sync. One-way
updates would drift silently.

## Acceptance Criteria

- [x] A test parses settings.json's Read deny rules and asserts the bash guard
      denies `cat <sample>` for concrete sample paths of every rule.
- [x] Adding a deny rule without extending the test fails it (missing-sample
      check); removing a rule flags stale samples.

## Notes

- 2026-07-06 — Done: tests/test_guard_parity.py, 3 tests. All current rules
  covered on first run (no drift existed yet). Known residual, unchanged:
  readers not in the BASH_READER list (e.g. grep, awk) can still read
  secrets — documented oops-net scope, not a parity problem.
