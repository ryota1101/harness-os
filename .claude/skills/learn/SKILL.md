---
name: learn
description: Curate session learnings into docs/LEARNINGS.md with per-entry human approval. Use at the end of a session, after a correction or dead end worth keeping, or to record a specific insight.
argument-hint: "[insight (optional — otherwise mine this session)]"
disable-model-invocation: true
---

# Learn

Curate durable, concrete learnings into docs/LEARNINGS.md. Learnings
curation is a human gate — nothing lands without explicit approval.

## Procedure

1. Collect candidates:
   - $ARGUMENTS given: that insight is the candidate.
   - Otherwise mine this session: corrections received from the human,
     dead ends and why they were dead, discoveries about the codebase or
     toolchain, assumptions that proved wrong.
2. Filter hard. Reject vague learnings ("be careful with X", "remember to
   test") — keep only concrete, actionable ones: a specific behavior, a
   specific cause, a specific action next time.
3. Draft each surviving candidate as an entry:
   - Date (today), the learning (one or two sentences), why it matters,
     how to apply it next time.
4. Check docs/LEARNINGS.md for recurrence: if a similar entry already
   exists, mark the candidate "recurring" and prepare a promotion proposal
   — move it to CLAUDE.md (advisory, always in context) or, better, to a
   hook or check (deterministic beats advisory). A rule that must always
   hold belongs in hooks/scripts, not prose.
5. STOP — present all candidates (and any promotion proposals) and WAIT
   for the human to approve or reject each one individually. Silence is
   not approval.
6. Append approved entries to docs/LEARNINGS.md, newest last, matching the
   file's existing format. Do not edit or delete existing entries.
7. Approved promotions: apply the CLAUDE.md edit, or open an issue
   (`python3 scripts/issue.py new ...`) for the hook/check work — hook
   changes get their own review, not a drive-by edit.

## Failure behavior

- No candidates survive the filter: say so and stop; an empty session is
  a valid outcome, padding the file is not.
- docs/LEARNINGS.md missing: create it with a single `# Learnings` header
  before appending, and say you did.

## Report

Per candidate: approved/rejected, and for approved entries the exact text
appended. List any promotions proposed and their outcome (CLAUDE.md edit
made, or issue ID opened). Evidence, not claims — quote what was written.
