---
id: 0002
title: Write architecture doc
status: open
priority: P2
labels: [harness, docs]
depends: []
spec:
assignee:
created: 2026-06-12
closed:
---

## Goal

Fill docs/ARCHITECTURE.md once the first real module exists.

## Context

docs/ARCHITECTURE.md is the human-curated half of the architecture picture:
invariants and boundaries that must hold, complementing the generated
docs/codemap.json (file inventory and symbols). The spec-auditor subagent
and /design read it to judge whether changes respect boundaries; until it
has real content they operate without that grounding. Premature to write at
template stage — do it when the first module lands.

## Acceptance Criteria

- [ ] Bird's-eye view section written: what the system is, its main parts,
      how data flows between them.
- [ ] Module/codemap section names the actual modules present in a freshly
      regenerated docs/codemap.json (`python3 scripts/codemap.py` first;
      `--check` passes).
- [ ] At least one invariant or boundary stated as a testable rule
      (e.g. "X never imports Y"), not a platitude.
- [ ] A /design run and a spec-auditor run each reference ARCHITECTURE.md
      successfully (cite it in their output) on a real task.

## Notes

(Append progress notes, decisions, and dead ends here while working. Newest last.)
