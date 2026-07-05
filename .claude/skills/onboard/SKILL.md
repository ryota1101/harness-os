---
name: onboard
description: Guided tour of this repo's AI development harness for a new human collaborator. Run when a person joins the project and wants to learn how the harness, gates, and tooling work.
disable-model-invocation: true
---

Audience is a NEW HUMAN, not an agent. Go section by section; pause after
each and ask if anything is unclear before moving on. Run every command live
in front of them — show real output, not descriptions of output.

## Procedure

1. **Prerequisites.** Verify and show versions:
   - `python3 --version` and `git --version` (required — if either is
     missing, stop the tour and help install first).
   - `gh --version` and `node --version` (optional; note if absent and what
     they unlock: PR flow via /ship, workflow scripts).
2. **The harness in their terms.** Explain briefly, pointing at README.md for
   depth instead of lecturing:
   - The five human gates — the places where THEY decide and agents may not
     proceed without them: spec approval (/spec), design approval (/design),
     ADR acceptance (/adr), pre-merge review (/ship), learnings curation
     (/learn). Everything else, agents execute.
   - Task tiers: S = one-sentence diff, just implement + /check. M = plan
     mode, implement, /check, /review. L = full /spec -> /design -> issues ->
     /work -> /review -> /ship. Ceremony scales with task size.
   - Where things live: issues in `docs/issues/` (via `scripts/issue.py` —
     the only task list), specs in `docs/specs/`, ADRs in `docs/adr/`, the
     status board `docs/STATUS.md`, invariants in `docs/ARCHITECTURE.md`,
     generated map `docs/codemap.json`, curated lessons `docs/LEARNINGS.md`.
   - Hooks enforce the rules deterministically (protected files, dangerous
     commands escalate to a human) — rules live in code, not prose.
3. **Smoke-test the machinery live.** Run each, show output, explain one line:
   - `python3 scripts/issue.py brief` — the work queue.
   - `python3 scripts/checks.py` — THE verification command; same as CI.
     (At template stage all gates may be disabled — explain that toolchain.json
     enables them once a stack is chosen.)
   - `python3 scripts/codemap.py --check` — codemap freshness.
   - `ls -la .claude/logs/ && tail -3 .claude/logs/hooks.jsonl` — the commands
     above triggered hooks; this log is how the gates get tuned with evidence.
   If any of these fail unexpectedly, treat it as a real finding: file an
   issue for it with the new joiner watching — that IS the workflow.
4. **Their two personal files** (both gitignored, never committed):
   - `CLAUDE.local.md` — personal instructions to Claude for this repo
     (their preferences, local quirks).
   - `.claude/settings.local.json` — personal permission/settings overrides.
5. **First task.** Run `python3 scripts/issue.py ready`, walk through what is
   unblocked, and let them pick one. Then point them at the loop:
   `claim` it, work it (or /work it), `python3 scripts/checks.py`, /ship.

## Failure behavior

- Required prerequisite missing: stop at step 1, resolve, resume.
- Smoke test fails: do not hand-wave past it — show the error, file an issue,
  continue the tour.

## Report

End by listing what was verified (versions, the four smoke-test outputs) and
the issue ID the new joiner picked — evidence the tour left them unblocked.
