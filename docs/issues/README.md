# Issue tracker

The single work queue for this repo. Issues are markdown files in this
directory, managed ONLY via `scripts/issue.py` — never create or rename
issue files by hand. Plain files mean every change is a reviewable diff.

## Files

`NNNN-kebab-title.md`, numbered sequentially from 0001.

## Frontmatter

Exactly these keys, in this order:

```
id:        0001 (zero-padded, matches filename)
title:     short imperative title
status:    open | in-progress | blocked | review | done
priority:  P0 | P1 | P2 | P3
labels:    [a, b]
depends:   [0001, 0002] (issue ids that must be done first)
spec:      path to docs/specs/<feature>/ if spec-driven, else empty
assignee:  who claimed it, else empty
created:   YYYY-MM-DD
closed:    YYYY-MM-DD when done, else empty
```

## Body sections

- `## Goal` — what done looks like, one or two sentences.
- `## Context` — why it matters; links to spec, ADRs, prior issues.
- `## Acceptance Criteria` — `- [ ]` checkboxes; each must be objectively
  checkable: a command to run, a behavior to observe. "Works correctly" is
  not a criterion.
- `## Notes` — append-only progress log: decisions, dead ends, evidence.
  Newest last. Never rewrite earlier entries.

## Discipline

- No ad-hoc TODO lists anywhere else — not in code comments, not in scratch
  files, not in STATUS.md. If it is work, it is an issue.
- Claim before working: `python3 scripts/issue.py claim NNNN` so parallel
  agents and humans never collide on the same issue.
- Append to `## Notes` while working, not after — the log is the handoff.
- Close only when every acceptance criterion is verifiably met:
  `python3 scripts/issue.py close NNNN`.

## Ready semantics

`python3 scripts/issue.py ready` lists issues that are `open` AND whose
`depends` ids are all `done`. This is the answer to "what can I work on
now?" — pick from it instead of scanning the directory.

## CLI reference

```
python3 scripts/issue.py new "Title" [-p P0..P3] [--labels a,b] [--depends 0001] [--spec path]
python3 scripts/issue.py list [--status S] | ready | brief
python3 scripts/issue.py show ID | claim ID | status ID VALUE | close ID
```

## ID collisions

Parallel agents or branches can mint the same NNNN. Mitigation: claim early
(the claim commit reserves the number), and on merge conflict the
later-merged issue renumbers — rename the file, update `id` and any
`depends` references pointing at it.
