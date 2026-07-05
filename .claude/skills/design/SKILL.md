---
name: design
description: Turn an approved requirements spec into design.md and tasks.md, flag ADR-worthy decisions, end at the design approval gate. Use after /spec approval when asked to design a feature or break it into tasks.
argument-hint: "[feature-name]"
disable-model-invocation: true
---

# /design — design and task breakdown, approval gate

Input: $ARGUMENTS — feature kebab-name; spec dir is docs/specs/<feature-kebab>/.

## Gate

1. docs/specs/<feature-kebab>/requirements.md must exist with frontmatter
   `status: approved`. Missing -> stop and suggest /spec. Status `draft` -> stop;
   the spec approval gate has not passed. Do not proceed on a verbal "it's fine".

## Procedure

2. Read the inputs: requirements.md, docs/ARCHITECTURE.md (invariants and boundaries),
   docs/codemap.json (what exists today), and any docs/adr/ entries touching this area.
   If `python3 scripts/codemap.py --check` reports stale, regenerate first (/codemap).
3. Write docs/specs/<feature-kebab>/design.md from docs/specs/_template/design.md,
   frontmatter `status: draft`. Sections:
   - Architecture: where this sits, which boundaries it touches.
   - Components: each with responsibility and interface.
   - Data flow.
   - Error handling: failure modes and behavior for each.
   - Test strategy: how each requirement gets a runnable check.
   - Alternatives considered: what was rejected and why.
4. ADR check: any decision that constrains future work (new dependency, storage or
   protocol choice, public interface, security posture) must not hide in design prose.
   Flag it, propose /adr, and recommend resolving it before approval.
5. Write docs/specs/<feature-kebab>/tasks.md: ordered `- [ ]` tasks. Each task lists:
   description, files touched, depends-on, acceptance criterion, verify command.
   Each task <= half a day; ordered so the repo stays green after every task.
6. Offer to materialize tasks as issues:
   `python3 scripts/issue.py new "Title" -p P1 --depends NNNN --spec docs/specs/<feature-kebab>`
   one per task, with depends mirroring task order.
7. STOP — human gate. Present: component list, key decisions, ADR flags raised, task
   count with rough sequence. Then WAIT for explicit approval — silence is not
   approval. Revise and re-present as requested.
8. On explicit approval only: set `status: approved` in design.md and tasks.md.
   Suggest /work to start the first task.

## Failure behavior

- Requirements ambiguous on a load-bearing point: stop and ask; do not invent intent.
- Human wants a flagged ADR decided first: pause, run /adr, resume after acceptance.
- A task cannot be given a verify command: split or rewrite it — unverifiable tasks
  do not go in tasks.md.

## Report

Paths to design.md and tasks.md, their status lines (quoted), task count, ADR flags
raised, and issue ids if materialized.
