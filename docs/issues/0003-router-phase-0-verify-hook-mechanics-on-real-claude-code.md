---
id: 0003
title: Router Phase 0: verify hook mechanics on real Claude Code
status: done
priority: P2
labels: [harness, router]
depends: []
spec: docs/specs/model-effort-router/design.md
assignee:
created: 2026-07-04
closed: 2026-07-08
---

## Goal

Router Phase 0: verify hook mechanics on real Claude Code

## Context

The model/effort router design (docs/specs/model-effort-router/design.md, v0.2 §10 Phase 0)
rests on three hook behaviors that official docs do not fully specify. If any of them differs
in practice, Hook 1/2 design changes. Verify on a scratch project before building anything.

## Acceptance Criteria

- [x] (a) A PreToolUse hook matched on Task rewrites `tool_input.subagent_type` via
      `hookSpecificOutput.updatedInput`, and the renamed variant agent actually runs
      (verify via SubagentStart input or transcript). Record pass/fail + Claude Code version.
- [x] (b) A PostToolUse(Task) hook exiting 2 gets its stderr fed back to the main agent, and a
      "re-dispatch with the same prompt" instruction reliably triggers a second Task call.
- [x] (c) Two variant agent .md files differing only in `model:`/`effort:` frontmatter resolve
      to the expected model and effort (check resolvedModel/effort in hook input or cost log).
- [x] Findings memoized in the design doc (§10 table updated with observed behavior).

## Notes

(Append progress notes, decisions, and dead ends here while working. Newest last.)

### 2026-07-07 — Phase 0 verified on Claude Code v2.1.202 (all three PASS)

Method: scratch project (session scratchpad, outside repo) with logging hooks on
PreToolUse(Task)/PostToolUse(Task)/SubagentStart/SubagentStop plus three echo agents
(base=haiku, -high=sonnet+effort high, @max=sonnet+effort max); driven via headless
`claude -p --output-format json`, all hook stdin captured to JSONL.

- (a) PASS — hook emitted `updatedInput` renaming `echo-agent` -> `echo-agent-high`;
  SubagentStart stdin showed `agent_type: "echo-agent-high"` and the reply carried the
  variant's marker (`HIGH_PONG: ping`). modelUsage showed claude-sonnet-5 (variant model).
- (b) PASS with one precondition — Task launches ASYNC by default in v2.1
  (`tool_response.status: "async_launched"`, PostToolUse fires at launch with no result).
  After Hook 1 injected `run_in_background: false` via the same updatedInput, PostToolUse
  fired post-completion (`status: "completed"`, content/resolvedModel/usage present);
  exit 2 stderr instruction produced a second Task call with the identical prompt and the
  ORIGINAL subagent_type (log: 2 PreToolUse records, prompt byte-identical).
- (c) PASS — `resolvedModel: "claude-sonnet-5"` in tool_response; SubagentStop stdin
  `effort: {"level": "high"}` / `{"level": "max"}`. Caveat: haiku + `effort: max`
  silently resolved to no effort (unsupported level dropped, no error).
- Bonus: "@" in agent names works in practice though docs restrict `name:` to lowercase
  + hyphens (recorded as a forward-compat risk; generator will keep the separator
  configurable). Headless result JSON exposes per-model `modelUsage` (usable for Phase 1
  baseline).

Design doc updated to v0.3: §10 table marked done, findings + observed hook stdin
schemas memoized in new §10.1, §4 flow now includes the run_in_background injection.
Follow-up implementation issue filed for Hooks 1-3 + policy + variant generator.
