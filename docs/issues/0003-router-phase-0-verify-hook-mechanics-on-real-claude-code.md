---
id: 0003
title: Router Phase 0: verify hook mechanics on real Claude Code
status: open
priority: P2
labels: [harness, router]
depends: []
spec: docs/specs/model-effort-router/design.md
assignee:
created: 2026-07-04
closed:
---

## Goal

Router Phase 0: verify hook mechanics on real Claude Code

## Context

The model/effort router design (docs/specs/model-effort-router/design.md, v0.2 §10 Phase 0)
rests on three hook behaviors that official docs do not fully specify. If any of them differs
in practice, Hook 1/2 design changes. Verify on a scratch project before building anything.

## Acceptance Criteria

- [ ] (a) A PreToolUse hook matched on Task rewrites `tool_input.subagent_type` via
      `hookSpecificOutput.updatedInput`, and the renamed variant agent actually runs
      (verify via SubagentStart input or transcript). Record pass/fail + Claude Code version.
- [ ] (b) A PostToolUse(Task) hook exiting 2 gets its stderr fed back to the main agent, and a
      "re-dispatch with the same prompt" instruction reliably triggers a second Task call.
- [ ] (c) Two variant agent .md files differing only in `model:`/`effort:` frontmatter resolve
      to the expected model and effort (check resolvedModel/effort in hook input or cost log).
- [ ] Findings memoized in the design doc (§10 table updated with observed behavior).

## Notes

(Append progress notes, decisions, and dead ends here while working. Newest last.)
