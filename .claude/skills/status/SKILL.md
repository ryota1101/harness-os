---
name: status
description: Rewrite docs/STATUS.md, the project status board. Use after finishing or shipping a task, before ending a session, when priorities shift, or when the user asks "where are we", "what's the status", or the board looks stale.
---

docs/STATUS.md is the first thing every session sees — the SessionStart hook
injects its head into context. It must stay current, dense, and short.
Context is a budget: pointers over payloads.

## Procedure

1. Gather ground truth — do not write from memory:
   - `git log --oneline -10` and `git status --short`
   - `python3 scripts/issue.py brief`
   - Current `docs/STATUS.md`
   - What happened in this session (tasks completed, decisions, new blockers).
2. Rewrite `docs/STATUS.md` in exactly this shape:

   ```
   updated: YYYY-MM-DD

   ## Now
   (current focus, 1-3 items max — issue IDs where applicable)

   ## Next
   (queued work, short bullets, issue IDs)

   ## Recently done
   (last ~5 items, each prefixed YYYY-MM-DD, newest first)

   ## Risks / Blockers
   (real risks only; "none" is a valid entry)
   ```

3. Enforce the budget:
   - Whole file under 60 lines. If over, prune oldest "Recently done" entries
     first — history lives in git log and closed issues, not here.
   - "Now" never exceeds 3 items; if more compete, demote to "Next" and say so.
   - Densest, most decision-relevant lines go first; the hook injection may
     truncate the tail.
4. Cross-check: every "Now"/"Next" item that is real work should map to an
   issue ID. If one does not, suggest creating an issue via /issue rather than
   letting STATUS.md become a shadow tracker.
5. Use today's date for `updated:`.

## Failure behavior

- If `git` or `issue.py brief` fails, still update the board from what you
  know, but record the failure under "Risks / Blockers".
- Never append to the old file; always rewrite the whole board.

## Report

Show the final file content and its line count (`wc -l docs/STATUS.md`) as
evidence it is current and under budget.
