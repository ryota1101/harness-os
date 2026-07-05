---
name: go
description: Single entry point that triages repo state and dispatches to the right next action — resume interrupted work, continue an in-progress issue, pick the top ready issue, or route a new request into the right tier workflow. Use when asked "what's next", "何すればいい", "続きから", at the start of a session, or whenever it is unclear which skill applies.
argument-hint: "[issue-id | task description (optional)]"
allowed-tools: Bash(python3 scripts/issue.py *), Bash(git status *), Bash(git diff *)
---

# /go — triage state, dispatch, get out of the way

This skill makes ONE decision — what to do next — then hands off to the owning
skill. Never do the actual work inline here.

## 1. Gather state (cheap; run in parallel)

- `git status --porcelain` — uncommitted changes?
- `python3 scripts/issue.py list` — anything in_progress?
- `python3 scripts/issue.py ready` — the unblocked queue
- `.claude/handoff/latest.md` — exists and looks fresher than the current work?

## 2. Route — first match wins

| State | Action |
|---|---|
| `$ARGUMENTS` names an issue id | `/work <id>` |
| `$ARGUMENTS` describes new work | classify its tier (below), enter that workflow |
| fresh handoff exists | `/handoff boot`, continue its recorded next step |
| an issue is in_progress | resume it with `/work <id>` |
| uncommitted diff, nothing in_progress | inspect the diff: finished work → `/ship`; unclear → ask the human what it is |
| ready queue non-empty | pick the highest-priority issue, classify its tier, dispatch |
| everything empty | `/status` to refresh the board, then propose 1–3 concrete next issues to the human |

## 3. Tier dispatch (CLAUDE.md "Task tiers")

- **S** — one-sentence diff: implement directly, then `/check`.
- **M** — multi-step, single area: plan mode first; after approval implement → `/check` → `/review`.
- **L** — multi-file feature: `/spec` → `/design` → issues → `/work` per task.

Announce the chosen route and the reason in one line before dispatching. Every
CLAUDE.md rule still binds: one task at a time, human gates wait for explicit
approval, evidence before "done".
