---
id: 0001
title: Configure toolchain
status: open
priority: P1
labels: [harness]
depends: []
spec:
assignee:
created: 2026-06-12
closed:
---

## Goal

Enable real format/lint/typecheck/test entries in .claude/toolchain.json
once the project stack is chosen.

## Context

.claude/toolchain.json is the single source of truth for dev commands.
Every gate reads it: the PostToolUse format hook, scripts/checks.py
(/check), and CI. It ships with all entries enabled:false, so until this
issue is done every check passes vacuously — the harness enforces nothing
about code quality. Do this immediately after the first stack decision
(which itself likely warrants an ADR if it adds dependencies).

## Acceptance Criteria

- [ ] .claude/toolchain.json has at least one enabled:true entry per group
      relevant to the chosen stack (format, lint, typecheck, test).
- [ ] `python3 scripts/checks.py` executes at least one real gate (visible
      command output, not a vacuous pass) and exits 0 on a clean tree.
- [ ] Editing a source file triggers the formatter: make a trivial edit,
      then confirm the format action appears in .claude/logs/hooks.jsonl.

## Notes

(Append progress notes, decisions, and dead ends here while working. Newest last.)
