---
name: issue
description: Manage the project issue tracker via scripts/issue.py. Use when the user mentions issues, tasks, tickets, backlog, todos, "what should I work on", work dependencies, or wants to create, list, claim, update, or close a work item.
argument-hint: "[new|list|ready|show|claim|close ...]"
allowed-tools: Bash(python3 scripts/issue.py *)
---

Conversational wrapper over `scripts/issue.py`. This tracker is the ONLY task
list for this repo — never create ad-hoc markdown TODO lists. If you find one,
propose migrating its items into issues.

## CLI reference

| Command | Effect |
|---|---|
| `python3 scripts/issue.py new "Title" [-p P0..P3] [--labels a,b] [--depends 0001,0002] [--spec path]` | Create `docs/issues/NNNN-kebab-title.md` |
| `python3 scripts/issue.py list [--status S]` | List issues, optionally filtered by status |
| `python3 scripts/issue.py ready` | Open issues whose `depends` are all done |
| `python3 scripts/issue.py brief` | Compact queue summary |
| `python3 scripts/issue.py show ID` | Print one issue in full |
| `python3 scripts/issue.py claim ID` | Assign and move to in-progress |
| `python3 scripts/issue.py status ID VALUE` | Set status: open, in-progress, blocked, review, done |
| `python3 scripts/issue.py close ID` | Mark done |

Statuses: `open | in-progress | blocked | review | done`. Priorities: P0 (drop
everything) .. P3 (someday). Body sections: `## Goal`, `## Context`,
`## Acceptance Criteria`, `## Notes` (append-only progress log).

## Procedure

1. Parse `$ARGUMENTS` and the conversation into one or more subcommands above.
   If intent is ambiguous (e.g. "update issue 12"), ask which field changes
   rather than guessing.
2. **Creating an issue** — before running `new`, confirm you have:
   - A title naming the outcome, not the activity.
   - Acceptance criteria as `- [ ]` checkboxes, each objectively checkable
     (a command to run, a file that must exist, a behavior observable in a
     diff). Reject vague criteria ("works well", "is clean") and rewrite them
     with the user until checkable.
   - A deliberate priority (default P2; P0/P1 need a reason).
   - `--depends` when ordering matters — check `list` for related open issues.
   - `--spec docs/specs/<feature>/requirements.md` when a spec exists for this
     work (check `docs/specs/`).
   After `new` succeeds, edit the created file to fill Goal, Context, and the
   agreed Acceptance Criteria checkboxes.
3. **Picking work** — use `ready` (dependency-aware), never bare `list`, when
   the question is "what's next". Then `claim ID` before starting.
4. Run the command(s). Show the raw output to the user.
5. **Progress notes** — append findings to the issue's `## Notes` section;
   never rewrite earlier notes, never hand-edit frontmatter (use `status`/
   `claim`/`close` for that).

## Failure behavior

- CLI error (unknown ID, invalid status, dependency cycle): show stderr
  verbatim, propose the corrected command, do not retry blindly.
- Never work around the CLI by hand-editing frontmatter; if the CLI cannot
  express what is needed, tell the user and stop.

## Report

End with the exact command(s) run and their verbatim output — the issue file
path and resulting status line are the evidence, not a prose summary.
