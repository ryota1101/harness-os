---
name: spec
description: Interview the human and write requirements.md for an L-tier feature, ending at the spec approval gate. Use when asked to spec out a feature, write requirements, or start spec-driven development.
argument-hint: "[feature-name or one-line description]"
disable-model-invocation: true
---

# /spec — requirements interview and approval gate

Input: $ARGUMENTS — feature name or one-line description.

## Procedure

1. Tier check first. If this is S-tier (diff describable in one sentence) or M-tier
   (multi-step, single area), say so and recommend skipping SDD: S -> implement + /check;
   M -> plan mode -> implement -> /check -> /review. Continue only for L-tier
   (multi-file feature) or if the human explicitly insists. Ceremony scales with task size.
2. Derive the kebab-case feature name from $ARGUMENTS. If
   docs/specs/<feature-kebab>/requirements.md already exists, report its status and ask
   whether to revise it or start over — do not silently overwrite.
3. Interview the human with AskUserQuestion. A few focused rounds, not an interrogation:
   - Goal: what problem, what outcome.
   - Users: who uses this and how.
   - Constraints: technical, performance, compatibility, deadline.
   - Out-of-scope: what this explicitly will not do.
   - Success criteria: how we will know it works — each must be objectively checkable.
   Stop interviewing once every section can be written without guessing. Park anything
   still unresolved as an open question instead of asking a fourth round.
4. Write docs/specs/<feature-kebab>/requirements.md from
   docs/specs/_template/requirements.md, frontmatter `status: draft`. Sections:
   - Overview
   - User stories
   - Acceptance criteria in EARS form: "WHEN <condition> THE SYSTEM SHALL <behavior>".
     Each criterion objectively checkable — if you cannot say how it would be verified,
     rewrite it.
   - Out-of-scope
   - Open questions
   - Verification plan: how each criterion will be checked (test, command, manual step).
5. STOP — human gate. Present a summary: goal, user stories, criteria count,
   out-of-scope list, open questions. Then WAIT for explicit approval — silence is not
   approval. Apply requested changes and re-present until approved or abandoned.
6. On explicit approval only: set frontmatter `status: approved` and suggest running
   `/design <feature-kebab>` next.

## Failure behavior

- Human declines or stops responding: leave `status: draft`, record blockers under
  Open questions, and stop. Never set approved on the human's behalf.
- A criterion has no verification path: it is not a criterion — move it to Open
  questions or rewrite it. The bottleneck is verification, not generation.

## Report

Path to requirements.md, current frontmatter status line (quoted as evidence),
criteria count, and open questions remaining.
