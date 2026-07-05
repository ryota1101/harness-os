---
name: adr
description: Record an architecture decision as an ADR in docs/adr/ and carry it through human acceptance. Required for a new dependency, data schema, public API contract, security model, or cross-module pattern.
argument-hint: "[decision title]"
disable-model-invocation: true
---

# ADR

Record one decision in docs/adr/NNNN-kebab-title.md. Finalized ADRs are
immutable (hook-enforced); changing a decision means a superseding ADR.
ADR acceptance is a human gate — never automated away.

## When an ADR is required

New dependency, data schema, public API contract, security model, or
cross-module pattern. If the current work introduces one of these and no
ADR exists, raise it.

## Procedure

1. Scan docs/adr/ for the next NNNN and for related or conflicting ADRs.
   If an accepted ADR already covers this decision, say so — the path
   forward is supersession (below), not a duplicate.
2. Create docs/adr/NNNN-<kebab-title>.md from docs/adr/template.md with
   `status: proposed`. Title from $ARGUMENTS, or derive one from the
   decision under discussion.
3. Fill every section:
   - Context: the forces at play, in this project's terms.
   - Decision Drivers: what actually constrains the choice.
   - Considered Options: at least two, with honest trade-offs — including
     the downsides of the recommended option.
   - Decision Outcome: the chosen option and why it wins on the drivers.
   - Consequences: good and bad, both.
   - Confirmation: how compliance will be checked (a hook, a checks.py
     gate, a grep — deterministic where possible).
4. STOP — present the proposed ADR in full and WAIT for explicit approval.
   Silence is not approval.
   - Accepted: change `status: proposed` to `status: accepted`. The file
     is now immutable.
   - Rejected: change status to `rejected`; record the reason in the ADR.
   - Changes requested: revise while still proposed, present again.

## Superseding flow

1. Write the new ADR as above; reference the old one ("Supersedes
   ADR-NNNN") in Context.
2. After the new ADR is accepted, edit the old ADR's status line — and
   nothing else — to `superseded by ADR-NNNN`. The hook enforces that this
   is the only permitted edit to a finalized ADR.

## Failure behavior

- Numbering collision or unreadable docs/adr/: report the exact problem;
  do not guess a number.
- Hook denies an edit: that is the system working — explain why and use
  the supersession flow instead of fighting it.

## Report

Path of the ADR created, its final status, related ADRs found (including
any superseded), and the Confirmation mechanism. Quote the status line as
written — evidence, not claims.
