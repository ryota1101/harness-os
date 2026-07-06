---
id: 0009
title: pre_tool_guard: false positive on dangerous-looking strings inside inert text (heredoc/quotes)
status: done
priority: P3
labels: [harness]
depends: []
spec: 
assignee:
created: 2026-07-05
closed: 2026-07-06
---

## Goal

pre_tool_guard: false positive on dangerous-looking strings inside inert text (heredoc/quotes)

## Context

Observed live on 2026-07-05: a `git commit` whose heredoc message *described* the
newly guarded patterns (it contained the literal text "rm -rf ${HOME}") was
denied by BASH_DENY — the guard regexes scan the whole command string and cannot
tell executable position from inert text (heredoc bodies, quoted strings, commit
messages, echo arguments). Workaround was rewording the message.

Trade-off to weigh before fixing: stripping heredoc/quoted content before
matching reduces false positives but opens real holes (`bash <<EOF`, `sh -c "..."`
execute their "inert" text). A safe middle ground may be stripping only
single-quoted heredoc bodies that are not piped into a shell. Low urgency —
first observed FP in normal use; fix only with fixture evidence both ways.

## Acceptance Criteria

- [ ] `git commit -m "docs: never run rm -rf \${HOME}"` (dangerous string in message text) is allowed.
- [ ] `bash <<EOF\nrm -rf $HOME\nEOF` and `sh -c 'rm -rf $HOME'` are still denied.
- [ ] Fixture tests cover both directions.

## Notes

- 2026-07-06 — Implemented strip_inert_text(): (1) git -m/--message quoted args
  are blanked before scanning, EXCEPT double-quoted ones containing $( or `
  (command substitution executes — stays visible); (2) heredoc bodies are
  removed only when nothing feeds a heredoc/pipe into a shell — `bash <<EOF`
  and `cat <<EOF | sh` keep their bodies scannable. sh -c '...' args are never
  stripped. Bonus find while testing: `rm -rf $HOME` at the end of a $()
  substitution was never denied (missing `)` in the target lookahead) — fixed.
  Evidence: 8 fixture tests both directions (InertTextTest), all gates pass.
