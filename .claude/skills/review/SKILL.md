---
name: review
description: Multi-agent diff review for correctness, security, and requirement gaps. Use after completing an M- or L-tier task, before /ship, or whenever changes need review before merging.
argument-hint: "[base-ref (default HEAD)]"
---

# Review

Review the current diff with parallel subagents. Scope: correctness, security,
and requirement gaps ONLY. No style comments (linters exist). No speculative
refactors.

## Procedure

1. Establish scope:
   - Base ref = $ARGUMENTS if given, else HEAD.
   - Run `git diff <base-ref> --stat` then `git diff <base-ref>`.
   - Empty diff: report "nothing to review" and stop.
2. Scale check. If the diff exceeds ~500 lines, or this is the pre-merge
   review of an L-tier feature, recommend the deep version instead: run the
   saved workflow `review-pipeline` (.claude/workflows/review-pipeline.js).
   Say so explicitly; do not silently downgrade to the light pass.
3. Select reviewers:
   - code-reviewer: always.
   - security-reviewer: only when the diff touches auth, input handling,
     SQL, network calls, secrets, or file permissions.
   - spec-auditor: only when the work is tied to a spec
     (docs/specs/<feature>/) or an issue (docs/issues/). Pass it the spec
     path and acceptance criteria location.
4. Launch all selected reviewers IN PARALLEL via the Agent tool, in a single
   message. Give each the exact base ref; give spec-auditor the spec path.
5. Collect findings from every reviewer.
6. Adversarial self-check: for each finding, open the cited file at the
   cited line and confirm the failure scenario holds in the actual code.
   Drop anything you cannot confirm. Merge duplicates across reviewers,
   keeping the highest severity.
7. Report (format below).

## Failure behavior

- A reviewer errors or returns nothing: note the gap in the report; never
  fabricate findings on its behalf.
- Bad base ref or not a git repo: report the exact git error and stop.

## Report

Deduplicated list ordered P0 -> P3. Each finding: severity, file:line, the
concrete failure scenario (the input or sequence that triggers it), and the
originating reviewer. Only findings confirmed against the code — evidence,
not claims. State which reviewers ran and which were skipped (and why).
End with one line: ship-blocking findings (P0/P1): yes/no.
