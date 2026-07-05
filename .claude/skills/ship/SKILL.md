---
name: ship
description: Preflight checklist, commit, and optional PR — the pre-merge human gate. Use when asked to ship, commit, land, or open a PR for finished work.
argument-hint: "[commit-message-hint]"
disable-model-invocation: true
---

# /ship — preflight, commit, optional PR

## Preflight — in order, each with evidence

1. `python3 scripts/checks.py` exits 0. Paste the tail of the output.
2. /review has run on the final diff and every finding is resolved or explicitly
   accepted by the human. Cite the review outcome per finding. If /review has not
   run on this exact diff, run it now.
3. Issue states updated: each issue covered by this diff is `review` or `done`;
   `python3 scripts/issue.py list --status in-progress` shows nothing left claimed
   by this work.
4. docs/STATUS.md reflects this change — run /status if it is stale.
5. If code changed: regenerate the codemap, then `python3 scripts/codemap.py --check`
   exits 0.

If any item fails: fix it or report exactly which item failed and why — never ship
around a failing preflight item.

## Commit — human gate

6. Show the human: `git diff --stat` summary, the file list, and a proposed
   conventional-commit message (type(scope): subject; body says what and why),
   using $ARGUMENTS as the hint.
7. STOP — WAIT for explicit confirmation — silence is not approval. Adjust message
   or scope as requested and re-present.
8. If on the default branch with a remote, offer to create a branch first.
9. On confirmation: stage exactly the reviewed files, commit. Paste the commit hash.

## Optional PR

10. If a remote exists (`git remote -v`): offer `gh pr create` with a body linking
    the spec and issues and summarizing the preflight evidence. Create only on
    explicit yes.

## Hard rules

- Never force-push. Never amend or rewrite published history.
- Never commit secrets: scan the staged diff for keys, tokens, .env content before
  committing — hooks block the obvious paths, check anyway.
- Preflight order is fixed; do not reorder or skip items to save time.

## Report

Commit hash, files committed, PR URL if created, and the preflight evidence trail
(check output, review outcome, issue states, codemap check).
