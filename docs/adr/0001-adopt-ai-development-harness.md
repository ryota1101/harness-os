---
status: accepted
date: 2026-06-12
decision-makers: [ryota]
---

# Adopt an AI-driven development harness

## Context and Problem Statement

AI coding agents generate code at high throughput, but without structure
they drift: they violate unstated invariants, claim success without
evidence, lose context across sessions, and quietly reverse earlier
decisions. Prose instructions (CLAUDE.md alone) are advisory — they decay,
get compacted away, and are unevenly obeyed. The bottleneck is verification,
not generation. How do we get agent throughput without losing correctness,
auditability, and human control?

## Decision Drivers

* Rules that must always hold need deterministic enforcement, not prose.
* Every task must end with a check the agent can run — evidence, not claims.
* Human judgment is scarce; concentrate it at explicit gates instead of
  diffusing it across every step.
* State (work queue, decisions, status) must live in the repo as plain
  diffable files, portable across agent vendors.
* Context is a budget: short files and pointers beat large payloads.

## Considered Options

* Prose-only guidance: a thorough CLAUDE.md and conventions, no enforcement.
* External tooling: hosted issue tracker, vendor agent platform, SaaS gates.
* In-repo deterministic harness: hooks + scripts + docs conventions,
  vendor-neutral, versioned with the code.

## Decision Outcome

Chosen option: "In-repo deterministic harness", because it is the only
option that makes the critical rules deterministic (hooks block, scripts
verify) while keeping all state portable and reviewable in git. Concretely:

* Deterministic hooks (`.claude/settings.json` + `.claude/hooks/`): deny
  dangerous writes and commands, escalate destructive actions to the human,
  auto-format via the toolchain manifest, inject session context.
* In-repo issue tracker (`scripts/issue.py`, `docs/issues/`) as the single
  work queue.
* Spec-driven development for L-tier work (`docs/specs/`), with ceremony
  scaling down for M and S tiers.
* ADRs (`docs/adr/`) for architecturally significant decisions; finalized
  ADRs immutable, superseded rather than edited.
* Generated `docs/codemap.json` plus human-curated `docs/ARCHITECTURE.md`.
* Five human gates, never automated: spec approval, design approval, ADR
  acceptance, pre-merge review (/ship), learnings curation (/learn).

Prose-only guidance fails the first driver: advisory rules decay and are
unevenly obeyed. External tooling fails portability: state leaves the repo,
gates depend on a vendor, and agents lose deterministic local affordances.

### Consequences

* Good, because every rule that matters is enforced or checkable: hooks
  block, `scripts/checks.py` verifies, logs in `.claude/logs/hooks.jsonl`
  provide evidence.
* Good, because all state is plain files in git — auditable, diffable, and
  portable across agent vendors.
* Good, because humans stay in control of judgment while agents execute.
* Bad, because ceremony adds overhead on small tasks — mitigated by the
  S/M/L tier rule (S-tier work is just implement + /check).
* Bad, because the harness itself must be maintained — mitigated by /learn
  curation and by reviewing gate-hit logs to tune rules with evidence.

### Confirmation

Hooks are fixture-tested. `scripts/checks.py` is the single verification
command, shared verbatim with CI, so local and CI gates cannot drift.
`.claude/logs/hooks.jsonl` is reviewed periodically to confirm gates fire
and to tune them with evidence.
