---
id: 0010
title: Real verification gates: enable ruff lint + codemap freshness in toolchain, strict CI for skipped tools
status: done
priority: P1
labels: [harness]
depends: []
spec: 
assignee:
created: 2026-07-05
closed: 2026-07-05
---

## Goal

Real verification gates: enable ruff lint + codemap freshness in toolchain, strict CI for skipped tools

## Context

From the 2026-07-05 external review (points 1, 2, 4): only one gate was enabled
(harness-tests); ruff/mypy were off even for the harness's own Python; CI ran
codemap.py --check OUTSIDE checks.py (breaking "one definition of passing");
and an enabled gate whose tool is missing reported SKIPPED but passed — a
silent green in CI when setup is broken.

## Acceptance Criteria

- [x] `python3 scripts/checks.py` runs ruff check, ruff format --check, codemap
      freshness, and the test suite — all enabled in toolchain.json.
- [x] CI runs exactly `python3 scripts/checks.py` (no separate codemap step) with
      CHECKS_STRICT=1, and installs ruff beforehand.
- [x] CHECKS_STRICT=1 turns a missing-tool SKIP into FAIL; state records skipped
      count. Fixture-tested (tests/test_checks.py).

## Notes

- 2026-07-05 — Done. ruff installed via brew (0.15.20); ruff check was already
  clean; one-time `ruff format .` pass (13 files) and the *.py format-on-edit
  hook enabled so style stays mechanical. codemap-fresh moved into the toolchain
  lint group — the Stop gate now also demands a fresh codemap after code edits.
  checks.py: run_entry returns pass/fail/skip, CHECKS_STRICT=1 fails skips,
  write_state records skipped; CLAUDE_CHECKS_ROOT override for fixture tests.
  Evidence: 4 gates pass, 48 tests (4 new in tests/test_checks.py).
- Residual accepted: with zero enabled gates checks.py still "passes vacuously"
  (ok=True, ran=0) and satisfies the Stop gate. Deliberate onboarding behavior —
  blocking every stop in an unconfigured repo would be hostile; the state now
  records ran=0 so a stricter gate could be added with evidence later.
- mypy stays disabled: typing the harness is real work with modest payoff for
  stdlib-only scripts; revisit if type bugs actually appear (evidence first).
