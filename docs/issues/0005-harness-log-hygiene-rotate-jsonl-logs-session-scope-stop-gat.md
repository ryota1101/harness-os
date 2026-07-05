---
id: 0005
title: Harness log hygiene: rotate JSONL logs, session-scope stop-gate state
status: done
priority: P3
labels: [harness]
depends: []
spec: 
assignee:
created: 2026-07-05
closed: 2026-07-05
---

## Goal

Harness log hygiene: rotate JSONL logs, session-scope stop-gate state

## Context

Found in the 2026-07-05 harness audit. Two related hygiene problems:

1. `.claude/logs/{hooks,bash-audit,edits}.jsonl` are append-only with no size cap
   or rotation (`_lib.py append_jsonl`). On top of that, `stop_gate.py`
   `last_code_edit()` scans the whole of edits.jsonl on every Stop event, so cost
   grows linearly with project age.
2. `.claude/logs/last-checks.json` is global, not session-scoped: a passing checks
   run from a concurrent session satisfies the stop gate for a different session's
   edits. Low impact solo, wrong in principle. Note checks.py runs as a plain bash
   command and does not receive a session id — scoping needs a design decision
   (env var? cwd-keyed? per-session log dir?).

## Acceptance Criteria

- [ ] Log files are bounded (rotation, truncation, or per-session files) — demonstrated by exercising the mechanism, not just code review.
- [ ] `stop_gate.py` no longer scans unbounded history on every Stop (e.g. reads only the current session's records or a bounded tail).
- [ ] Stop-gate evidence cannot be satisfied by a checks run from a different session, or an ADR/issue note documents why global state is accepted.
- [ ] Existing hook tests still pass; new behavior is fixture-tested.

## Notes

- 2026-07-05 — Implemented rotation: append_jsonl rotates any log reaching
  log_cap_bytes() (default 5 MB, CLAUDE_LOG_MAX_BYTES override) to <name>.1,
  one generation kept. stop_gate reads current + rotated edits log — bounded
  two-file scan regardless of project age, and an edit rotated away mid-session
  still demands evidence.
- 2026-07-05 — Decision on last-checks.json: stays GLOBAL, by design rather than
  by accident. checks.py verifies the working tree, which contains every
  session's edits — a passing full run after this session's last edit is valid
  evidence regardless of which session executed it. Session-scoping would
  reject genuinely valid evidence and require plumbing a session id into a
  plain bash command. The session filter on edits.jsonl already handles the
  only session-specific question ("does this session owe evidence?").
  Rationale also in a comment at stop_gate.checks_state.
  Evidence: 3 new tests (rotation before append, no premature rotation,
  block on rotated-away edit); checks.py 44/44 pass.
