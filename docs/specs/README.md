# Specs

## When a spec is required

L-tier tasks only — multi-file features. Ceremony scales with task size:

- S (one-sentence diff): just implement + /check. No spec.
- M (multi-step, single area): plan mode -> implement -> /check -> /review. No spec.
- L (multi-file feature): /spec -> /design -> issues -> /work per task -> /review -> /ship.

## Lifecycle

Each file carries `status` frontmatter: `draft -> approved -> implemented`.

- `draft`: being written or under discussion.
- `approved`: a human explicitly approved it. Only approved requirements feed
  /design; only approved designs feed implementation.
- `implemented`: the work shipped; the spec is now a record, not a plan.

/spec and /design each END in a human approval gate. The agent presents the
document and WAITS for explicit approval — silence is not approval. This is
two of the five human gates and is never automated away.

## Layout

One folder per feature, kebab-case:

```
docs/specs/<feature-kebab>/
  requirements.md   # WHAT and WHY: user stories, acceptance criteria, scope
  design.md         # HOW: architecture, data flow, errors, test strategy
  tasks.md          # WORK: ordered task list, maps 1:1 to issues via issue.py --spec
```

Templates live in `docs/specs/_template/`. Copy the folder to start a spec.

## Acceptance criteria use EARS notation

Write each criterion as `WHEN <condition> THE SYSTEM SHALL <behavior>`,
numbered R1, R2, ... so tasks and reviews can cite them. Each must be
objectively checkable — evidence, not claims.

Examples:

- R1: WHEN a user submits the form with an empty email field THE SYSTEM SHALL
  reject the submission and display "Email is required".
- R2: WHEN an API request exceeds 100 calls per minute from one token THE
  SYSTEM SHALL respond 429 with a Retry-After header.
