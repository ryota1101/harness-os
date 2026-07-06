---
id: 0011
title: Stop-gate blind spot: log Bash-written files to edits.jsonl, document nudge semantics honestly
status: done
priority: P1
labels: [harness]
depends: []
spec: 
assignee:
created: 2026-07-05
closed: 2026-07-06
---

## Goal

Stop-gate blind spot: log Bash-written files to edits.jsonl, document nudge semantics honestly

## Context

From the 2026-07-05 external review (point 3): edits.jsonl was written only by
PostToolUse(Edit|Write|...), so code written via Bash (`cat > app.py <<EOF`)
left the session looking edit-free and the Stop gate never fired. Also the
CLAUDE.md wording oversold the gate: the stop_hook_active loop guard means it
blocks once and a deliberate second stop passes — a nudge, not a wall.

## Acceptance Criteria

- [x] PostToolUse(Bash) logs write targets (redirect/tee/sed -i/dd) to
      edits.jsonl, repo-relative, marked via=bash; reuses pre_tool_guard's
      extraction so the two views cannot diverge.
- [x] A Bash-written code file triggers the Stop gate; writes outside the repo
      and unresolvable targets ($VAR, globs) do not. Fixture-tested.
- [x] CLAUDE.md describes the gate honestly (one-shot deterministic nudge).

## Notes

- 2026-07-06 — Done. post_edit.py dispatches on tool_name: Bash payloads go
  through bash_write_targets(strip_inert_text(cmd)) — same helpers the guard
  uses — resolved against the payload cwd, then relpath'd to the repo.
  Targets containing $ ` * ? are skipped (no concrete file to attribute).
  5 fixture tests incl. the stop-gate integration path. CLAUDE.md boundaries
  paragraph rewritten to state the block-once semantics explicitly.
