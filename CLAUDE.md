# CLAUDE.md — Project Constitution

AI-driven development harness; application code will live alongside it. This file governs every agent session. README.md is the human manual.

## Start here

Fresh-task read order (the SessionStart hook already injects a summary — read full files only when needed):

1. docs/STATUS.md — current focus and state.
2. `python3 scripts/issue.py ready` — unblocked work.
3. The issue's linked spec under docs/specs/.
4. docs/ARCHITECTURE.md + docs/codemap.json — invariants and layout.

## Task tiers

Ceremony scales with task size. Rule of thumb: if you can describe the diff in one sentence, it is S. Unsure what to do or which tier applies — run /go; it triages state and dispatches.

| Tier | Qualifies | Workflow |
|------|-----------|----------|
| S | One-sentence diff | Implement + /check |
| M | Multi-step, single area | Plan mode -> implement -> /check -> /review |
| L | Multi-file feature | /spec -> /design -> issues -> /work per task -> /review -> /ship |

## Commands

- `python3 scripts/issue.py` — issue tracking: new | list | ready | brief | show | claim | status | close.
- `python3 scripts/checks.py [--only GROUP]` — runs every enabled gate; THE verification command, shared verbatim with CI.
- `python3 scripts/codemap.py [--check]` — regenerate docs/codemap.json; --check exits 1 when stale.
- .claude/toolchain.json is the single source of truth for stack commands (format/lint/typecheck/test/build). Never hardcode tool invocations elsewhere.

## Non-negotiable rules

1. One task at a time. Finish or hand off before starting another.
2. Evidence, not claims. "Done" means showing test/check output, not asserting success.
3. Task tracking lives only in docs/issues via issue.py — no ad-hoc TODO lists or scratch plans.
4. Run `python3 scripts/checks.py` before declaring anything done.
5. NEVER weaken a gate to make it pass: no deleting or skipping tests, no loosening lint, no commenting out checks. Escalate instead.
6. Consult docs/adr/ before architectural changes; propose new decisions via /adr.
7. No out-of-scope edits during a task. Spot a problem elsewhere — file an issue.
8. Append progress to the issue's "## Notes" section as you work.
9. Update docs/STATUS.md when focus shifts (/status).
10. At human gates, WAIT for explicit approval — silence is not approval.
11. Blocked twice on the same error? Stop and ask the human.

## Human gates

These five gates are never automated away. Hooks add deterministic escalation for destructive actions.

| Gate | Skill | Human approves |
|------|-------|----------------|
| Spec approval | /spec | requirements.md is correct and complete |
| Design approval | /design | design.md + tasks.md before implementation |
| ADR acceptance | /adr | the architectural decision itself |
| Pre-merge review | /ship | the final diff, commit, and optional PR |
| Learnings curation | /learn | what enters docs/LEARNINGS.md |

## Where things live

| What | Where |
|------|-------|
| Issues | docs/issues/NNNN-kebab-title.md (via scripts/issue.py) |
| Specs | docs/specs/<feature-kebab>/{requirements,design,tasks}.md |
| ADRs | docs/adr/NNNN-kebab-title.md (template: docs/adr/template.md) |
| Status board | docs/STATUS.md (keep under 60 lines) |
| Learnings | docs/LEARNINGS.md (curated via /learn) |
| Architecture | docs/ARCHITECTURE.md (human-curated invariants) |
| Codemap | docs/codemap.json (generated; never hand-edit) |
| Session handoff | .claude/handoff/latest.md (gitignored) |
| Hooks + logs | .claude/hooks/, .claude/logs/hooks.jsonl |
| Toolchain manifest | .claude/toolchain.json |

## Hook-enforced boundaries

A Stop gate enforces rule 4: ending a turn after code edits — including files written via Bash (`>`, `tee`, `sed -i`, ...) — requires a passing full `python3 scripts/checks.py` run after the last edit (doc/meta edits exempt). Precisely: it blocks the first stop attempt and re-prompts; a deliberate second stop passes (loop-guard). It is a deterministic nudge, not a hard wall — ignoring it twice is a policy violation the logs will show, not something the hook physically prevents. Writes to .env*/secrets, lockfiles, .git internals, key material, and finalized ADRs are blocked (ADRs accept only a status-line edit for supersession; changing a decision means a superseding ADR). The same protection covers the common shell spellings — redirection (`>`/`>>`), `tee`, `sed -i`, `dd of=` onto a protected path, and reading secrets via `cat`/`head`/`source` etc. — so switching from the Edit tool to Bash does not bypass it. Destructive bash (rm -rf on root/home, curl|sh, force-push to main, etc.) is denied; risky-but-legitimate commands (force push, git reset --hard, git clean -f, DROP TABLE, destructive cloud-CLI operations — terraform destroy, aws/gcloud/az deletes, kubectl delete on cluster-level resources) are escalated to the human. Do not try to work around a block — it is policy, not a bug. Ask the human.

## Maintaining the harness

Improvements to skills, hooks, and this file flow through /learn (human-curated).
Gate behavior is logged to .claude/logs/hooks.jsonl — tune or delete gates with evidence, in agreement with the human.
